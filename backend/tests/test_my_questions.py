"""services.questions.list_my_questions / get_my_question, and their routes."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.core.auth import CurrentUser
from app.core.errors import NotFoundError
from app.db.session import get_db
from app.main import app
from app.models import Question, Review, Suggestion
from app.services.questions import get_my_question, list_my_questions

ALICE = CurrentUser(id="alice", role="user")
BOB = CurrentUser(id="bob", role="user")


@pytest.fixture
def questions(db) -> dict[str, Question]:
    pending = Question(user_id="alice", text="Pending?", status="pending_review")
    answered = Question(user_id="alice", text="Answered?", status="answered")
    rejected = Question(user_id="alice", text="Rejected?", status="rejected")
    bobs = Question(user_id="bob", text="Bob's?", status="pending_review")
    db.add_all([pending, answered, rejected, bobs])
    db.flush()
    db.add_all(
        [
            Suggestion(question_id=pending.id, draft="SECRET DRAFT", cited_entry_ids=[1]),
            Review(question_id=answered.id, admin_id="a1", action="write", final_answer="Old."),
            Review(question_id=answered.id, admin_id="a1", action="edit", final_answer="New."),
            Review(question_id=rejected.id, admin_id="a1", action="reject", reason="Off topic"),
        ]
    )
    db.commit()
    return {"pending": pending, "answered": answered, "rejected": rejected, "bobs": bobs}


def test_lists_only_own_questions_newest_first(db, questions):
    out = list_my_questions(db, ALICE)
    assert [q.text for q in out] == ["Rejected?", "Answered?", "Pending?"]


def test_answer_comes_from_the_latest_review(db, questions):
    out = {q.text: q for q in list_my_questions(db, ALICE)}
    assert out["Answered?"].answer == "New."
    assert out["Rejected?"].answer is None
    assert out["Rejected?"].rejection_reason == "Off topic"


def test_pending_question_never_shows_the_draft(db, questions):
    out = get_my_question(db, ALICE, questions["pending"].id)
    assert (out.status, out.answer, out.rejection_reason) == ("pending_review", None, None)
    assert "SECRET DRAFT" not in out.model_dump_json()


def test_list_uses_a_fixed_number_of_queries(db, questions, sqlite_engine):
    db.expire_all()
    statements: list[str] = []
    listener = lambda *args: statements.append(args[2])  # noqa: E731
    event.listen(sqlite_engine, "before_cursor_execute", listener)
    try:
        list_my_questions(db, ALICE)
    finally:
        event.remove(sqlite_engine, "before_cursor_execute", listener)
    assert len(statements) == 2  # questions + their reviews, not one per question


def test_get_own_question(db, questions):
    assert get_my_question(db, ALICE, questions["answered"].id).answer == "New."


@pytest.mark.parametrize("question_id_of", ["bobs", None])
def test_someone_elses_or_missing_question_is_not_found(db, questions, question_id_of):
    question_id = questions[question_id_of].id if question_id_of else 9999
    with pytest.raises(NotFoundError):
        get_my_question(db, ALICE, question_id)


def test_routes(db, questions):
    app.dependency_overrides[get_db] = lambda: db
    try:
        client = TestClient(app)
        alice = {"X-User-Id": "alice", "X-Role": "user"}
        listed = client.get("/questions", headers=alice)
        own = client.get(f"/questions/{questions['answered'].id}", headers=alice)
        others = client.get(f"/questions/{questions['bobs'].id}", headers=alice)
    finally:
        app.dependency_overrides.clear()

    assert listed.status_code == 200
    assert len(listed.json()) == 3
    assert own.json()["answer"] == "New."
    assert others.status_code == 404
    assert others.json() == {"detail": "Question not found"}
