"""services.reviews.list_questions / regenerate / get_stats, and their routes."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.core.errors import ConflictError, NotFoundError
from app.db.session import get_db
from app.llm.base import LLMError
from app.llm.factory import get_llm_provider
from app.main import app
from app.models import KbEntry, Question, Review, Suggestion
from app.services.reviews import get_stats, list_questions, regenerate
from tests.fakes import FakeLLM, reply

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


def add_question(db, text, *, status="pending_review", topic=None, draft=None, minutes=0):
    q = Question(
        user_id="u1",
        text=text,
        status=status,
        topic=topic,
        created_at=T0 + timedelta(minutes=minutes),
    )
    db.add(q)
    db.flush()
    db.add(Suggestion(question_id=q.id, draft=draft, cited_entry_ids=[1] if draft else []))
    db.commit()
    return q


@pytest.fixture(autouse=True)
def faq(db):
    db.add(KbEntry(id=1, question="When are dividends paid?", answer="Once a year."))
    db.commit()


# list_questions


def test_pending_queue_is_oldest_first_with_has_draft(db):
    add_question(db, "second", draft="d", minutes=2)
    add_question(db, "first", minutes=1)
    add_question(db, "done", status="answered", minutes=0)

    queue = list_questions(db, "pending_review", None)
    assert [(q.text, q.has_draft) for q in queue] == [("first", False), ("second", True)]


def test_history_is_newest_first(db):
    add_question(db, "older", status="answered", minutes=1)
    add_question(db, "newer", status="rejected", minutes=2)
    assert [q.text for q in list_questions(db, None, None)] == ["newer", "older"]


def test_filter_by_topic(db):
    add_question(db, "a", topic="dividends")
    add_question(db, "b", topic="reports")
    assert [q.text for q in list_questions(db, "pending_review", "reports")] == ["b"]


def test_has_draft_follows_the_latest_suggestion(db):
    q = add_question(db, "q", draft="old draft")
    db.add(Suggestion(question_id=q.id, draft=None, error="down", cited_entry_ids=[]))
    db.commit()
    assert list_questions(db, "pending_review", None)[0].has_draft is False


def test_queue_uses_a_fixed_number_of_queries(db, sqlite_engine):
    for i in range(5):
        add_question(db, f"q{i}", draft="d")
    db.expire_all()
    statements: list[str] = []
    listener = lambda *args: statements.append(args[2])  # noqa: E731
    event.listen(sqlite_engine, "before_cursor_execute", listener)
    try:
        list_questions(db, "pending_review", None)
    finally:
        event.remove(sqlite_engine, "before_cursor_execute", listener)
    assert len(statements) == 2  # questions + their suggestions


# regenerate


def test_regenerate_adds_a_new_latest_suggestion(db):
    q = add_question(db, "When do I get my dividend?")
    llm = FakeLLM(reply(draft="Once a year.", cited_entry_ids=[1]))
    detail = regenerate(db, q.id, llm)

    assert detail.has_draft is True
    assert detail.suggestion.draft == "Once a year."
    assert [e.id for e in detail.cited_entries] == [1]
    assert len(db.get(Question, q.id).suggestions) == 2


def test_regenerate_saves_a_failed_attempt_without_raising(db):
    q = add_question(db, "q")
    detail = regenerate(db, q.id, FakeLLM(error=LLMError("still down")))
    assert (detail.has_draft, detail.suggestion.error) == (False, "still down")


def test_regenerate_only_pending_questions(db):
    q = add_question(db, "q", status="answered")
    llm = FakeLLM(reply())
    with pytest.raises(ConflictError):
        regenerate(db, q.id, llm)
    assert llm.calls == []


def test_regenerate_missing_question(db):
    with pytest.raises(NotFoundError):
        regenerate(db, 9999, FakeLLM(reply()))


# get_stats


def add_review(db, action, *, had_draft):
    q = add_question(db, action, status="rejected" if action == "reject" else "answered")
    db.add(Review(question_id=q.id, admin_id="a1", action=action, had_draft=had_draft))
    db.commit()


def test_stats(db):
    add_question(db, "waiting 1")
    add_question(db, "waiting 2")
    add_review(db, "approve", had_draft=True)
    add_review(db, "approve", had_draft=True)
    add_review(db, "edit", had_draft=True)
    add_review(db, "write", had_draft=True)  # draft discarded: not approved
    add_review(db, "write", had_draft=False)  # no draft: not counted
    add_review(db, "reject", had_draft=True)  # off-topic: not counted

    now = datetime.now(UTC)
    q = add_question(db, "errors")
    db.add_all(
        [
            Suggestion(question_id=q.id, error="recent", cited_entry_ids=[], created_at=now),
            Suggestion(
                question_id=q.id,
                error="old",
                cited_entry_ids=[],
                created_at=now - timedelta(hours=25),
            ),
        ]
    )
    db.commit()

    stats = get_stats(db)
    assert stats.queue_size == 3
    assert stats.approved_without_edits_share == pytest.approx(2 / 4)
    assert stats.llm_errors_last_24h == 1


def test_stats_share_is_none_without_reviews(db):
    assert get_stats(db).approved_without_edits_share is None


# routes


def test_admin_routes(db):
    add_question(db, "a", topic="dividends")
    target = add_question(db, "b", topic="reports")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_llm_provider] = lambda: FakeLLM(
        reply(draft="Once a year.", cited_entry_ids=[1])
    )
    admin = {"X-User-Id": "admin-1", "X-Role": "admin"}
    try:
        client = TestClient(app)
        queue = client.get("/admin/questions?topic=reports", headers=admin)
        regenerated = client.post(f"/admin/questions/{target.id}/regenerate", headers=admin)
        stats = client.get("/admin/stats", headers=admin)
        as_user = client.get("/admin/stats", headers={"X-User-Id": "u1"})
    finally:
        app.dependency_overrides.clear()

    assert [q["text"] for q in queue.json()] == ["b"]
    assert regenerated.json()["has_draft"] is True
    assert stats.json()["queue_size"] == 2
    assert as_user.status_code == 403
