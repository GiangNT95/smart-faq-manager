"""Test doubles shared by the service and API tests."""

import json
from collections.abc import Callable

from app.llm.base import DraftResponse, LLMCallInfo


def reply(**fields) -> str:
    """Model output in the shape of DRAFT_SCHEMA; override the fields you need."""
    return json.dumps({"draft": None, "cited_entry_ids": [], "reason": "", "topic": "", **fields})


class FakeLLM:
    name = "fake-model"

    def __init__(
        self,
        raw_text: str = "",
        error: Exception | None = None,
        on_call: Callable[[], None] | None = None,
    ):
        self.raw_text = raw_text
        self.error = error
        self.on_call = on_call  # runs inside the call, e.g. to inspect the database
        self.calls: list[dict] = []

    def draft_answer(self, question, entries, existing_topics):
        self.calls.append(
            {"question": question, "entries": list(entries), "topics": list(existing_topics)}
        )
        if self.on_call:
            self.on_call()
        if self.error:
            raise self.error
        return DraftResponse(
            raw_text=self.raw_text,
            info=LLMCallInfo(
                model="fake-model-1", latency_ms=120, input_tokens=900, cached_tokens=800
            ),
        )
