"""Validation of model output (design doc section 3, LLM call).

A draft that cites unknown entries, or cites nothing, is discarded: the question
then reaches the admin without a draft instead of with an ungrounded one.
"""

import json
from collections.abc import Collection

from app.llm.base import DraftResult, LLMInvalidOutputError

TOPIC_MAX_LENGTH = 64


def _strip_code_fence(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3]
    return text.strip()


def parse_draft(raw_text: str, valid_entry_ids: Collection[int]) -> DraftResult:
    try:
        data = json.loads(_strip_code_fence(raw_text))
    except json.JSONDecodeError as exc:
        raise LLMInvalidOutputError("Output is not valid JSON") from exc
    if not isinstance(data, dict):
        raise LLMInvalidOutputError("Output is not a JSON object")

    draft = data.get("draft")
    if draft is not None and not isinstance(draft, str):
        raise LLMInvalidOutputError("'draft' must be a string or null")
    if isinstance(draft, str) and not draft.strip():
        draft = None

    cited = data.get("cited_entry_ids") or []
    if not isinstance(cited, list) or not all(
        isinstance(i, int) and not isinstance(i, bool) for i in cited
    ):
        raise LLMInvalidOutputError("'cited_entry_ids' must be a list of integers")
    cited = list(dict.fromkeys(cited))  # dedupe, keep order

    reason = data.get("reason")
    reason = reason.strip() if isinstance(reason, str) else ""

    raw_topic = data.get("topic")
    topic = None
    if isinstance(raw_topic, str):
        topic = raw_topic.strip().lower()[:TOPIC_MAX_LENGTH] or None

    unknown = [i for i in cited if i not in valid_entry_ids]
    if unknown:
        return DraftResult(
            draft=None,
            cited_entry_ids=[],
            reason=f"Draft discarded: it cited unknown entries {unknown}",
            topic=topic,
        )
    if draft is not None and not cited:
        return DraftResult(
            draft=None,
            cited_entry_ids=[],
            reason="Draft discarded: it cited no FAQ entries",
            topic=topic,
        )
    return DraftResult(draft=draft, cited_entry_ids=cited, reason=reason, topic=topic)
