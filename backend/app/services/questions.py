"""User-facing question flow."""

import logging

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.core.errors import NotFoundError
from app.llm.base import LLMProvider
from app.models import Question, QuestionStatus
from app.repositories import questions as question_repo
from app.schemas.questions import QuestionOut
from app.services.drafting import generate_suggestion

logger = logging.getLogger(__name__)


def submit_question(db: Session, user: CurrentUser, text: str, llm: LLMProvider) -> QuestionOut:
    """Saves the question, then asks the LLM for a draft for the admin.

    The question is committed before the LLM call, so neither a slow or failing call
    nor an error while saving the suggestion can lose it: at worst it waits in the
    queue without a draft and an admin regenerates one (design doc section 4).
    """
    question = Question(user_id=user.id, text=text, status=QuestionStatus.PENDING_REVIEW)
    db.add(question)
    db.commit()
    db.refresh(question)
    logger.info(
        "question_submitted",
        extra={"fields": {"question_id": question.id, "user_id": user.id}},
    )

    try:
        generate_suggestion(db, question, llm)
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("suggestion_save_failed", extra={"fields": {"question_id": question.id}})
        db.refresh(question)

    return to_question_out(question)


def to_question_out(question: Question) -> QuestionOut:
    """What the user may see: never the draft, only the reviewed outcome."""
    review = question.reviews[-1] if question.reviews else None
    answered = question.status == QuestionStatus.ANSWERED
    rejected = question.status == QuestionStatus.REJECTED
    return QuestionOut(
        id=question.id,
        text=question.text,
        status=question.status,
        answer=review.final_answer if review and answered else None,
        rejection_reason=review.reason if review and rejected else None,
        created_at=question.created_at,
    )


def list_my_questions(db: Session, user: CurrentUser) -> list[QuestionOut]:
    """The user's own questions, newest first."""
    return [to_question_out(q) for q in question_repo.list_for_user(db, user.id)]


def get_my_question(db: Session, user: CurrentUser, question_id: int) -> QuestionOut:
    """404 both when the question does not exist and when it belongs to someone else."""
    question = question_repo.get_for_user(db, question_id, user.id)
    if question is None:
        raise NotFoundError("Question not found")
    return to_question_out(question)
