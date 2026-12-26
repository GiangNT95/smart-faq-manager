"""Claude provider (LLM_PROVIDER=claude), using the official Anthropic SDK.

- Prompt caching: the shared prefix (instructions + FAQ ordered by id) is the system
  prompt with a cache breakpoint; the question comes after it, in the user turn.
- Structured outputs: the response is constrained to DRAFT_SCHEMA, so it is valid
  JSON. parse_draft still checks the cited ids against the database.
- Retries: the SDK retries timeouts, 429 and 5xx (max_retries, backoff, retry-after).
  Whatever still fails becomes an LLMError, and the question waits without a draft.
- Refusals: with llm_refusal_fallback, the API re-runs a declined request on a
  fallback model in the same call. A refusal that remains is an LLMError.
"""

import time
from collections.abc import Sequence
from typing import Any

import anthropic

from app.llm.base import (
    DraftResponse,
    KbEntryForPrompt,
    LLMCallInfo,
    LLMError,
    LLMInvalidOutputError,
)
from app.llm.prompt import build_prompt

MAX_TOKENS = 16000
REFUSAL_FALLBACK_BETA = "server-side-fallback-2026-07-01"

DRAFT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "draft": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "cited_entry_ids": {"type": "array", "items": {"type": "integer"}},
        "reason": {"type": "string"},
        "topic": {"type": "string"},
    },
    "required": ["draft", "cited_entry_ids", "reason", "topic"],
    "additionalProperties": False,
}


class ClaudeProvider:
    def __init__(
        self,
        *,
        model: str,
        effort: str,
        timeout_seconds: float,
        max_retries: int,
        refusal_fallback: bool,
        api_key: str | None = None,
        client: anthropic.Anthropic | None = None,
    ) -> None:
        self.model = model
        self.name = model
        self.effort = effort
        self.refusal_fallback = refusal_fallback
        # Without api_key the SDK resolves ANTHROPIC_API_KEY or an `ant auth login` profile.
        self._client = client or anthropic.Anthropic(
            api_key=api_key or None, timeout=timeout_seconds, max_retries=max_retries
        )

    def draft_answer(
        self,
        question: str,
        entries: Sequence[KbEntryForPrompt],
        existing_topics: Sequence[str],
    ) -> DraftResponse:
        prompt = build_prompt(question, entries, existing_topics)
        request: dict[str, Any] = {
            "model": self.model,
            "max_tokens": MAX_TOKENS,
            "system": [
                {
                    "type": "text",
                    "text": prompt.shared_prefix,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            "messages": [{"role": "user", "content": prompt.variable_part}],
            "output_config": {
                "effort": self.effort,
                "format": {"type": "json_schema", "schema": DRAFT_SCHEMA},
            },
        }
        if self.refusal_fallback:
            request["betas"] = [REFUSAL_FALLBACK_BETA]
            request["fallbacks"] = "default"

        start = time.perf_counter()
        try:
            response = self._client.beta.messages.create(**request)
        except anthropic.APIStatusError as exc:
            detail = f"{exc.status_code} ({exc.type}): {exc.message}"
            raise LLMError(f"Claude API error {detail}") from exc
        except anthropic.APIConnectionError as exc:  # includes APITimeoutError
            raise LLMError(f"Claude API unreachable: {exc}") from exc
        latency_ms = round((time.perf_counter() - start) * 1000)

        if response.stop_reason == "refusal":
            category = response.stop_details.category if response.stop_details else None
            raise LLMError(f"Claude declined the request (category: {category})")
        if response.stop_reason == "max_tokens":
            raise LLMInvalidOutputError("Output cut off at max_tokens")

        text = next((block.text for block in response.content if block.type == "text"), None)
        if text is None:
            raise LLMInvalidOutputError("Response has no text block")

        usage = response.usage
        cached = usage.cache_read_input_tokens or 0
        written = usage.cache_creation_input_tokens or 0
        return DraftResponse(
            raw_text=text,
            info=LLMCallInfo(
                model=response.model,  # the fallback model, if one answered
                latency_ms=latency_ms,
                input_tokens=usage.input_tokens + cached + written,
                cached_tokens=cached,
            ),
        )
