"""Creating a suggestion for a question: the core AI step (design doc section 3)."""

import logging

from sqlalchemy.orm import Session

from app.llm.base import KbEntryForPrompt, LLMError, LLMInvalidOutputError, LLMProvider
from app.llm.parsing import parse_draft
from app.models import Question, Suggestion
from app.repositories import kb as kb_repo
from app.repositories import questions as question_repo

logger = logging.getLogger(__name__)


def generate_suggestion(db: Session, question: Question, llm: LLMProvider) -> Suggestion:
    """Asks the LLM for a draft and saves the outcome as a Suggestion.

    Never raises for LLM problems: whatever happens, a Suggestion is saved (with
    draft=None and error set on failure), so the question stays in the admin queue
    (design doc section 4, Reliability). The question must already be flushed or
    committed; the caller commits this function's changes.

    Commits once before the LLM call, to give the database connection back to the
    pool: otherwise a few slow calls would use up the pool and block every request.
    """
    entries = [
        KbEntryForPrompt(id=e.id, question=e.question, answer=e.answer)
        for e in kb_repo.list_active(db)
    ]
    suggestion = Suggestion(question_id=question.id, model=llm.name, cited_entry_ids=[])

    if not entries:
        # Nothing to ground a draft on, so don't pay for a call.
        suggestion.reason = "The FAQ is empty"
        return _save(db, question, suggestion, outcome="no_draft")

    topics = question_repo.list_topics(db)
    db.commit()
    try:
        response = llm.draft_answer(question.text, entries, topics)
    except LLMError as exc:
        suggestion.error = str(exc)
        return _save(db, question, suggestion, outcome="error")
    except Exception as exc:
        # A bug in a provider must not lose the question; the stack trace is logged.
        logger.exception(
            "llm_call_unexpected_error", extra={"fields": {"question_id": question.id}}
        )
        suggestion.error = f"Unexpected error: {type(exc).__name__}"
        return _save(db, question, suggestion, outcome="error")

    info = response.info
    suggestion.model = info.model
    suggestion.latency_ms = info.latency_ms
    suggestion.input_tokens = info.input_tokens
    suggestion.cached_tokens = info.cached_tokens

    try:
        result = parse_draft(response.raw_text, {e.id for e in entries})
    except LLMInvalidOutputError as exc:
        suggestion.error = str(exc)
        return _save(db, question, suggestion, outcome="invalid_output")

    suggestion.draft = result.draft
    suggestion.cited_entry_ids = result.cited_entry_ids
    suggestion.reason = result.reason or None
    if result.topic:
        question.topic = result.topic
    return _save(db, question, suggestion, outcome="draft" if result.draft else "no_draft")


def _save(db: Session, question: Question, suggestion: Suggestion, *, outcome: str) -> Suggestion:
    db.add(suggestion)
    db.flush()
    level = logging.WARNING if suggestion.error else logging.INFO
    logger.log(
        level,
        "llm_call",
        extra={
            "fields": {
                "question_id": question.id,
                "suggestion_id": suggestion.id,
                "outcome": outcome,
                "model": suggestion.model,
                "latency_ms": suggestion.latency_ms,
                "input_tokens": suggestion.input_tokens,
                "cached_tokens": suggestion.cached_tokens,
                "cited_entry_ids": suggestion.cited_entry_ids,
                "error": suggestion.error,
            }
        },
    )
    return suggestion
