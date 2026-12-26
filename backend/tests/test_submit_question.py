"""services.questions.submit_question, and POST /questions end to end."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.db.session import get_db
from app.llm.base import LLMError
from app.llm.factory import get_llm_provider
from app.main import app
from app.models import KbEntry, Question, Suggestion
from app.services import questions as questions_service
from app.services.questions import submit_question
from tests.fakes import FakeLLM, reply

USER = CurrentUser(id="u1", role="user")


@pytest.fixture
def faq(db):
    db.add(KbEntry(id=1, question="When are dividends paid?", answer="Once a year."))
    db.commit()


def count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


def test_question_is_saved_with_a_suggestion(db, faq):
    llm = FakeLLM(reply(draft="Once a year.", cited_entry_ids=[1], topic="dividends"))
    out = submit_question(db, USER, "When do I get my dividend?", llm)

    question = db.get(Question, out.id)
    assert (question.user_id, question.status) == ("u1", "pending_review")
    assert question.topic == "dividends"
    assert [s.draft for s in question.suggestions] == ["Once a year."]


def test_user_sees_pending_status_never_the_draft(db, faq):
    llm = FakeLLM(reply(draft="Once a year.", cited_entry_ids=[1]))
    out = submit_question(db, USER, "When do I get my dividend?", llm)

    assert out.status == "pending_review"
    assert out.answer is None
    assert out.created_at is not None
    assert "Once a year." not in out.model_dump_json()


def test_question_is_committed_before_the_llm_call(db, faq, sqlite_engine):
    seen_by_other_session: list[int] = []

    def check():
        with Session(sqlite_engine) as other:
            seen_by_other_session.append(count(other, Question))

    submit_question(db, USER, "When do I get my dividend?", FakeLLM(reply(), on_call=check))
    assert seen_by_other_session == [1]


def test_llm_failure_still_returns_the_question(db, faq):
    out = submit_question(db, USER, "When do I get my dividend?", FakeLLM(error=LLMError("down")))

    assert out.status == "pending_review"
    suggestion = db.scalars(select(Suggestion)).one()
    assert (suggestion.draft, suggestion.error) == (None, "down")


def test_database_error_while_saving_suggestion_keeps_the_question(db, faq, monkeypatch):
    def broken(*args, **kwargs):
        raise OperationalError("INSERT INTO suggestions", {}, Exception("disk full"))

    monkeypatch.setattr(questions_service, "generate_suggestion", broken)
    out = submit_question(db, USER, "When do I get my dividend?", FakeLLM(reply()))

    assert out.status == "pending_review"
    assert count(db, Question) == 1
    assert count(db, Suggestion) == 0


def test_post_questions_end_to_end(db, faq):
    llm = FakeLLM(reply(draft="Once a year.", cited_entry_ids=[1]))
    app.dependency_overrides[get_db] = lambda: db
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
