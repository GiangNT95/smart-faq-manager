"""Submitting a question, drafting in the background, and POST /questions end to end."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.auth import CurrentUser
from app.db.session import get_db, get_session_factory
from app.llm.base import LLMError
from app.llm.factory import get_llm_provider
from app.main import app
from app.models import KbEntry, Question, Suggestion
from app.services import questions as questions_service
from app.services.questions import draft_in_background, submit_question
from tests.fakes import FakeLLM, reply

USER = CurrentUser(id="u1", role="user")


@pytest.fixture
def faq(db):
    db.add(KbEntry(id=1, question="When are dividends paid?", answer="Once a year."))
    db.commit()


@pytest.fixture
def session_factory(sqlite_engine):
    return sessionmaker(bind=sqlite_engine, expire_on_commit=False)


def count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


def test_submit_saves_a_pending_question_without_a_suggestion(db, faq):
    out = submit_question(db, USER, "When do I get my dividend?")

    assert out.status == "pending_review"
    assert out.answer is None
    assert out.created_at is not None
    assert db.get(Question, out.id).user_id == "u1"
    assert count(db, Suggestion) == 0


def test_submit_does_not_keep_a_database_connection(db, faq):
    """The request's session stays open until its background task ends."""
    submit_question(db, USER, "When do I get my dividend?")
    assert not db.in_transaction()


def test_background_draft_is_saved(db, faq, session_factory):
    llm = FakeLLM(reply(draft="Once a year.", cited_entry_ids=[1], topic="dividends"))
    out = submit_question(db, USER, "When do I get my dividend?")
    draft_in_background(session_factory, out.id, llm)

    with session_factory() as other:
        question = other.get(Question, out.id)
        assert (question.status, question.topic) == ("pending_review", "dividends")
        assert [s.draft for s in question.suggestions] == ["Once a year."]


def test_no_database_connection_is_held_during_the_llm_call(
    db, faq, session_factory, sqlite_engine
):
    in_use: list[int] = []
    llm = FakeLLM(reply(), on_call=lambda: in_use.append(sqlite_engine.pool.checkedout()))
    out = submit_question(db, USER, "When do I get my dividend?")
    draft_in_background(session_factory, out.id, llm)
    assert in_use == [0]


def test_background_llm_failure_is_recorded(db, faq, session_factory):
    out = submit_question(db, USER, "When do I get my dividend?")
    draft_in_background(session_factory, out.id, FakeLLM(error=LLMError("down")))

    suggestion = db.scalars(select(Suggestion)).one()
    assert (suggestion.draft, suggestion.error) == (None, "down")


def test_no_llm_call_when_already_reviewed(db, faq, session_factory):
    out = submit_question(db, USER, "When do I get my dividend?")
    db.get(Question, out.id).status = "answered"
    db.commit()

    llm = FakeLLM(reply())
    draft_in_background(session_factory, out.id, llm)
    assert llm.calls == []


def test_database_error_while_saving_suggestion_keeps_the_question(
    db, faq, session_factory, monkeypatch
):
    def broken(*args, **kwargs):
        raise OperationalError("INSERT INTO suggestions", {}, Exception("disk full"))

    monkeypatch.setattr(questions_service, "generate_suggestion", broken)
    out = submit_question(db, USER, "When do I get my dividend?")
    draft_in_background(session_factory, out.id, FakeLLM(reply()))  # logs, does not raise

    assert count(db, Question) == 1
    assert count(db, Suggestion) == 0


def test_post_questions_end_to_end(db, faq, session_factory):
    llm = FakeLLM(reply(draft="Once a year.", cited_entry_ids=[1]))
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_llm_provider] = lambda: llm
    try:
        response = TestClient(app).post(
            "/questions",
            json={"text": "  When do I get my dividend?  "},
            headers={"X-User-Id": "u1", "X-Role": "user"},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "pending_review"
    assert body["text"] == "When do I get my dividend?"
    assert body["answer"] is None
    assert "draft" not in body
    assert llm.calls[0]["question"] == "When do I get my dividend?"
    # TestClient returns once background tasks are done.
    assert db.scalars(select(Suggestion)).one().draft == "Once a year."
