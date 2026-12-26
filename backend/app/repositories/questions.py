from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models import Question, QuestionStatus


def get(db: Session, question_id: int) -> Question | None:
    return db.get(Question, question_id)


def get_for_user(db: Session, question_id: int, user_id: str) -> Question | None:
    """Users can read only their own questions (design doc section 4, Security)."""
    question = db.get(Question, question_id)
    if question is None or question.user_id != user_id:
        return None
    return question


def list_for_user(db: Session, user_id: str) -> list[Question]:
    """Newest first. Reviews are loaded in one extra query, not one per question."""
    stmt = (
        select(Question)
        .where(Question.user_id == user_id)
        .options(selectinload(Question.reviews))
        .order_by(Question.created_at.desc(), Question.id.desc())
    )
    return list(db.scalars(stmt))


def list_for_admin(db: Session, status: str | None, topic: str | None) -> list[Question]:
    """The pending queue is oldest first (first come, first served); history is
    newest first. Suggestions are loaded in one extra query, for has_draft."""
    stmt = select(Question).options(selectinload(Question.suggestions))
    if status:
        stmt = stmt.where(Question.status == status)
    if topic:
        stmt = stmt.where(Question.topic == topic)
    if status == QuestionStatus.PENDING_REVIEW:
        stmt = stmt.order_by(Question.created_at, Question.id)
    else:
        stmt = stmt.order_by(Question.created_at.desc(), Question.id.desc())
    return list(db.scalars(stmt))


def list_topics(db: Session) -> list[str]:
    stmt = select(Question.topic).where(Question.topic.is_not(None)).distinct()
    return sorted(t for t in db.scalars(stmt) if t)
