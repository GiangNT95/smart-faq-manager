"""Mock provider: runs the app without an API key (LLM_PROVIDER=mock).

It picks the FAQ entry sharing the most keywords with the question and returns
its answer as the draft. Good enough for demos and tests, not for real use.
"""

import json
import re
import time
from collections.abc import Sequence

from app.llm.base import DraftResponse, KbEntryForPrompt, LLMCallInfo

# \w is Unicode-aware, so accented words (e.g. Vietnamese) are not split apart.
_WORD = re.compile(r"\w+")
_STOP_WORDS = {
    "the", "and", "are", "how", "what", "when", "where", "which", "who", "why",
    "can", "does", "did", "for", "you", "your", "with", "from", "this", "that",
    "have", "has", "will", "would", "should", "about", "into", "there", "their",
}  # fmt: skip


def _keywords(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if len(w) > 2 and w not in _STOP_WORDS}


class MockLLMProvider:
    name = "mock"

    def __init__(self, min_shared_keywords: int = 2) -> None:
        self.min_shared_keywords = min_shared_keywords

    def draft_answer(
        self,
        question: str,
        entries: Sequence[KbEntryForPrompt],
        existing_topics: Sequence[str],
    ) -> DraftResponse:
        start = time.perf_counter()
        question_words = _keywords(question)

        best, best_score = None, 0
        for entry in sorted(entries, key=lambda e: e.id):
            score = len(question_words & _keywords(entry.question))
            if score > best_score:
                best, best_score = entry, score

        if best is not None and best_score >= self.min_shared_keywords:
            payload = {
                "draft": best.answer,
                "cited_entry_ids": [best.id],
                "reason": f"Mock: {best_score} keywords shared with entry {best.id}",
            }
        else:
            payload = {
                "draft": None,
                "cited_entry_ids": [],
                "reason": "Mock: no entry shares enough keywords",
            }
        payload["topic"] = next((t for t in existing_topics if t in question_words), "general")

        return DraftResponse(
            raw_text=json.dumps(payload),
            info=LLMCallInfo(
                model="mock",
                latency_ms=round((time.perf_counter() - start) * 1000),
                input_tokens=0,
                cached_tokens=0,
            ),
        )
