"""Aggregate queries behind GET /admin/stats."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Question, QuestionStatus, Review, ReviewAction, Suggestion


def count_pending(db: Session) -> int:
    stmt = select(func.count()).where(Question.status == QuestionStatus.PENDING_REVIEW)
    return db.scalar(stmt)


def approval_counts(db: Session) -> tuple[int, int]:
    """(approved as is, reviewed with a draft), rejects excluded."""
    approved = func.count().filter(Review.action == ReviewAction.APPROVE)
    stmt = select(approved, func.count()).where(
        Review.had_draft.is_(True), Review.action != ReviewAction.REJECT
    )
    approved_count, total = db.execute(stmt).one()
    return approved_count, total


def count_llm_errors_since(db: Session, since: datetime) -> int:
    stmt = select(func.count()).where(Suggestion.error.is_not(None), Suggestion.created_at >= since)
    return db.scalar(stmt)
