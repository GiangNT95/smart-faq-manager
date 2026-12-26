"""services.reviews.review_question / get_detail, and the review route."""

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.auth import CurrentUser
from app.core.errors import ConflictError, NotFoundError
from app.db.session import get_db
from app.main import app
from app.models import KbEntry, Question, Review, Suggestion
from app.schemas.admin import ReviewCreate
from app.services.questions import get_my_question, submit_question
from app.services.reviews import get_detail, review_question
from tests.fakes import FakeLLM, reply

ADMIN = CurrentUser(id="admin-1", role="admin")
USER = CurrentUser(id="u1", role="user")


def add_question(db, draft: str | None = "Once a year.", cited=(1,)) -> Question:
    q = Question(user_id="u1", text="When do I get my dividend?", status="pending_review")
    db.add(q)
    db.flush()
    db.add(Suggestion(question_id=q.id, draft=draft, cited_entry_ids=list(cited) if draft else []))
    db.commit()
    return q


@pytest.fixture(autouse=True)
def faq(db):
    db.add(KbEntry(id=1, question="When are dividends paid?", answer="Once a year."))
    db.commit()


def review(db, question, **body):
    return review_question(db, ADMIN, question.id, ReviewCreate(**body))


def test_approve_uses_the_draft(db):
    q = add_question(db)
    detail = review(db, q, action="approve")

    assert detail.status == "answered"
    assert detail.latest_review.action == "approve"
    assert detail.latest_review.final_answer == "Once a year."
    assert detail.latest_review.admin_id == "admin-1"
    assert get_my_question(db, USER, q.id).answer == "Once a year."


def test_edit_replaces_the_draft(db):
    q = add_question(db)
    detail = review(db, q, action="edit", final_answer="  Once a year, in June.  ")
    assert detail.latest_review.final_answer == "Once a year, in June."


def test_write_works_without_a_draft(db):
    q = add_question(db, draft=None)
    detail = review(db, q, action="write", final_answer="Please contact investor relations.")
    assert (detail.status, detail.has_draft) == ("answered", False)


@pytest.mark.parametrize("action", ["approve", "edit"])
def test_approve_or_edit_without_a_draft_is_a_conflict(db, action):
    q = add_question(db, draft=None)
    body = {"action": action, "final_answer": "x"} if action == "edit" else {"action": action}
    with pytest.raises(ConflictError, match="no draft"):
        review(db, q, **body)
    assert db.get(Question, q.id).status == "pending_review"


def test_reject_keeps_the_reason_for_the_user(db):
    q = add_question(db)
    detail = review(db, q, action="reject", reason=" Not about shareholders ")

    assert detail.status == "rejected"
    assert detail.latest_review.final_answer is None
    out = get_my_question(db, USER, q.id)
    assert (out.answer, out.rejection_reason) == (None, "Not about shareholders")


def test_a_question_can_be_reviewed_only_once(db):
    q = add_question(db)
    review(db, q, action="approve")
    with pytest.raises(ConflictError, match="already answered"):
        review(db, q, action="reject", reason="changed my mind")
    assert len(db.scalars(select(Review)).all()) == 1


def test_missing_question_is_not_found(db):
    with pytest.raises(NotFoundError):
        review_question(db, ADMIN, 9999, ReviewCreate(action="approve"))


def test_add_to_faq_feeds_the_next_llm_call(db):
    q = add_question(db, draft=None)
    answer = "Dividends arrive by bank transfer."
    review(db, q, action="write", final_answer=answer, add_to_faq=True)

    entry = db.scalars(select(KbEntry).where(KbEntry.created_from_question_id == q.id)).one()
    assert (entry.question, entry.answer) == (q.text, answer)

    llm = FakeLLM(reply())
    submit_question(db, USER, "How are dividends sent to me?", llm)
    assert entry.id in [e.id for e in llm.calls[0]["entries"]]


def test_detail_shows_cited_entries_even_when_archived(db):
    q = add_question(db)
    db.get(KbEntry, 1).archived_at = datetime.now(UTC)
    db.commit()

    detail = get_detail(db, q.id)
    assert [e.id for e in detail.cited_entries] == [1]
    assert detail.suggestion.draft == "Once a year."
    assert detail.latest_review is None


def test_review_route(db):
    q = add_question(db)
    app.dependency_overrides[get_db] = lambda: db
    try:
        client = TestClient(app)
        url = f"/admin/questions/{q.id}/review"
        admin = {"X-User-Id": "admin-1", "X-Role": "admin"}
        as_user = client.post(url, json={"action": "approve"}, headers={"X-User-Id": "u1"})
        invalid = client.post(url, json={"action": "reject"}, headers=admin)
        ok = client.post(url, json={"action": "approve"}, headers=admin)
        again = client.post(url, json={"action": "approve"}, headers=admin)
    finally:
        app.dependency_overrides.clear()

    assert as_user.status_code == 403
    assert invalid.status_code == 422  # reject without a reason
    assert ok.status_code == 200
    assert ok.json()["latest_review"]["action"] == "approve"
    assert again.status_code == 409
