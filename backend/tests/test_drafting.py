"""services.drafting.generate_suggestion against a SQLite database and fake LLM providers."""

import logging
from datetime import UTC, datetime

import pytest

from app.llm.base import LLMError
from app.models import KbEntry, Question
from app.services.drafting import generate_suggestion
from tests.fakes import FakeLLM, reply


@pytest.fixture
def question(db) -> Question:
    db.add_all(
        [
            KbEntry(id=2, question="Where is the annual report?", answer="On the investor site."),
            KbEntry(id=1, question="When are dividends paid?", answer="Once a year."),
        ]
    )
    q = Question(user_id="u1", text="When do I get my dividend?", status="pending_review")
    db.add(q)
    db.flush()
    return q


def test_draft_is_saved_with_citations_metrics_and_topic(db, question):
    llm = FakeLLM(
        reply(draft="Once a year.", cited_entry_ids=[1], reason="entry 1", topic="Dividends")
    )
    s = generate_suggestion(db, question, llm)

    assert s.id is not None
    assert (s.draft, s.cited_entry_ids, s.reason, s.error) == ("Once a year.", [1], "entry 1", None)
    assert (s.model, s.latency_ms) == ("fake-model-1", 120)
    assert (s.input_tokens, s.cached_tokens) == (900, 800)
    assert question.topic == "dividends"


def test_entries_sent_in_id_order_without_archived_ones(db, question):
    db.add(KbEntry(id=3, question="Old", answer="Gone", archived_at=datetime.now(UTC)))
    db.flush()
    llm = FakeLLM(reply())
    generate_suggestion(db, question, llm)

    call = llm.calls[0]
    assert [e.id for e in call["entries"]] == [1, 2]
    assert call["question"] == "When do I get my dividend?"


def test_existing_topics_are_passed_to_the_model(db, question):
    db.add(Question(user_id="u2", text="other", status="answered", topic="reports"))
    db.flush()
    llm = FakeLLM(reply())
    generate_suggestion(db, question, llm)
    assert llm.calls[0]["topics"] == ["reports"]


def test_no_draft_when_faq_does_not_cover_question(db, question):
    s = generate_suggestion(db, question, FakeLLM(reply(reason="not covered")))
    assert s.draft is None
    assert s.error is None
    assert s.reason == "not covered"


def test_draft_citing_unknown_entry_is_discarded(db, question):
    s = generate_suggestion(db, question, FakeLLM(reply(draft="Made up.", cited_entry_ids=[99])))
    assert s.draft is None
    assert "99" in s.reason


def test_invalid_output_keeps_metrics_and_records_error(db, question):
    s = generate_suggestion(db, question, FakeLLM("not json"))
    assert s.draft is None
    assert "JSON" in s.error
    assert s.latency_ms == 120


def test_llm_error_is_saved_not_raised(db, question):
    s = generate_suggestion(db, question, FakeLLM(error=LLMError("Claude API unreachable")))
    assert s.id is not None
    assert s.draft is None
    assert s.error == "Claude API unreachable"
    assert s.latency_ms is None


def test_unexpected_provider_bug_is_saved_not_raised(db, question):
    s = generate_suggestion(db, question, FakeLLM(error=KeyError("boom")))
    assert s.error == "Unexpected error: KeyError"


def test_empty_faq_skips_the_llm_call(db):
    q = Question(user_id="u1", text="Anything?", status="pending_review")
    db.add(q)
    db.flush()
    llm = FakeLLM(reply())
    s = generate_suggestion(db, q, llm)

    assert llm.calls == []
    assert s.draft is None
    assert s.reason == "The FAQ is empty"


def test_one_log_line_per_call(db, question, caplog):
    caplog.set_level(logging.INFO, logger="app.services.drafting")
    generate_suggestion(db, question, FakeLLM(error=LLMError("down")))

    records = [r for r in caplog.records if r.getMessage() == "llm_call"]
    assert len(records) == 1
    assert records[0].levelno == logging.WARNING
    assert records[0].fields["outcome"] == "error"
    assert records[0].fields["question_id"] == question.id
