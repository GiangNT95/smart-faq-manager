"""The LLM interface. Services depend on LLMProvider, never on a vendor SDK."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class KbEntryForPrompt:
    id: int
    question: str
    answer: str


@dataclass(frozen=True)
class LLMCallInfo:
    model: str
    latency_ms: int
    input_tokens: int | None = None
    cached_tokens: int | None = None


@dataclass(frozen=True)
class DraftResponse:
    """Raw model output plus call metrics. The service parses raw_text with
    app.llm.parsing.parse_draft, so every provider goes through the same checks."""

    raw_text: str
    info: LLMCallInfo


@dataclass(frozen=True)
class DraftResult:
    draft: str | None
    cited_entry_ids: list[int] = field(default_factory=list)
    reason: str = ""
    topic: str | None = None


class LLMError(Exception):
    """The call failed. Providers retry transient errors themselves (the Anthropic
    SDK does), so callers never retry: they save the error and move on."""


class LLMInvalidOutputError(LLMError):
    """The model answered, but not with the JSON we asked for."""


class LLMProvider(Protocol):
    name: str

    def draft_answer(
        self,
        question: str,
        entries: Sequence[KbEntryForPrompt],
        existing_topics: Sequence[str],
    ) -> DraftResponse: ...
