"""Admin review flow."""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.core.errors import ConflictError, NotFoundError
from app.llm.base import LLMProvider
from app.models import KbEntry, Question, QuestionStatus, Review, ReviewAction
from app.repositories import questions as question_repo
from app.repositories import stats as stats_repo
from app.schemas.admin import (
    AdminQuestionDetail,
    AdminQuestionSummary,
    ReviewCreate,
    ReviewOut,
    StatsOut,
    SuggestionOut,
)
from app.schemas.kb import KbEntryOut
from app.services.drafting import generate_suggestion

logger = logging.getLogger(__name__)


def list_questions(
    db: Session, status: str | None, topic: str | None
) -> list[AdminQuestionSummary]:
    return [
        AdminQuestionSummary(
            id=q.id,
            user_id=q.user_id,
            text=q.text,
            status=q.status,
            topic=q.topic,
            has_draft=_has_draft(q),
            created_at=q.created_at,
        )
        for q in question_repo.list_for_admin(db, status, topic)
    ]


def _has_draft(question: Question) -> bool:
    return bool(question.suggestions and question.suggestions[-1].draft)


def get_detail(db: Session, question_id: int) -> AdminQuestionDetail:
    question = db.get(Question, question_id)
    if question is None:
        raise NotFoundError("Question not found")
    return to_detail(db, question)


def review_question(
    db: Session, admin: CurrentUser, question_id: int, body: ReviewCreate
) -> AdminQuestionDetail:
    """Records the admin's decision and closes the question.

    ReviewCreate has already checked the fields each action needs. This checks the
    question's state: it must be pending, and approve / edit need a draft.
    """
    # Row lock (Postgres): two admins reviewing the same question at once are
    # serialised, and the second one gets a 409 instead of a second review.
    question = db.scalars(
        select(Question).where(Question.id == question_id).with_for_update()
    ).one_or_none()
    if question is None:
        raise NotFoundError("Question not found")
    if question.status != QuestionStatus.PENDING_REVIEW:
        raise ConflictError(f"Question is already {question.status}")

    suggestion = question.suggestions[-1] if question.suggestions else None
    draft = suggestion.draft if suggestion else None
    action = ReviewAction(body.action)

    if action in (ReviewAction.APPROVE, ReviewAction.EDIT) and draft is None:
        raise ConflictError(f"There is no draft to {action}; use 'write' instead")
    if action in (ReviewAction.APPROVE, ReviewAction.EDIT) and body.suggestion_id != suggestion.id:
        raise ConflictError("The draft has changed since you opened this question")

    if action == ReviewAction.APPROVE:
        final_answer = draft
    elif action == ReviewAction.REJECT:
        final_answer = None
    else:  # edit / write
        final_answer = body.final_answer.strip()

    db.add(
        Review(
            question_id=question.id,
            admin_id=admin.id,
            action=action,
            final_answer=final_answer,
            reason=body.reason.strip() if body.reason else None,
            had_draft=draft is not None,
        )
    )
    question.status = (
        QuestionStatus.REJECTED if action == ReviewAction.REJECT else QuestionStatus.ANSWERED
    )

    entry = None
    if body.add_to_faq:  # ReviewCreate forbids it for reject
        entry = KbEntry(
            question=body.faq_question.strip(),
            answer=final_answer,
            created_from_question_id=question.id,
        )
        db.add(entry)

    db.commit()
    db.refresh(question)
    logger.info(
        "question_reviewed",
        extra={
            "fields": {
                "question_id": question.id,
                "admin_id": admin.id,
                "action": action,
                "had_draft": draft is not None,
                "kb_entry_id": entry.id if entry else None,
            }
        },
    )
    return to_detail(db, question)


def to_detail(db: Session, question: Question) -> AdminQuestionDetail:
    suggestion = question.suggestions[-1] if question.suggestions else None
    review = question.reviews[-1] if question.reviews else None

    cited: list[KbEntryOut] = []
    if suggestion and suggestion.cited_entry_ids:
        ids = suggestion.cited_entry_ids
        # Archived entries included, so old citations still show.
        by_id = {e.id: e for e in db.scalars(select(KbEntry).where(KbEntry.id.in_(ids)))}
        cited = [KbEntryOut.model_validate(by_id[i]) for i in ids if i in by_id]

    return AdminQuestionDetail(
        id=question.id,
        user_id=question.user_id,
        text=question.text,
        status=question.status,
        topic=question.topic,
        has_draft=_has_draft(question),
        created_at=question.created_at,
        suggestion=SuggestionOut.model_validate(suggestion) if suggestion else None,
        cited_entries=cited,
        latest_review=ReviewOut.model_validate(review) if review else None,
    )


def regenerate(db: Session, question_id: int, llm: LLMProvider) -> AdminQuestionDetail:
    """Asks the LLM again, e.g. after an outage or a FAQ update. The new suggestion
    becomes the latest one; earlier ones are kept for history.

    No row lock: holding one during an LLM call would block reviewers for seconds.
    If someone reviews the question meanwhile, the extra suggestion is harmless.
    """
    question = db.get(Question, question_id)
    if question is None:
        raise NotFoundError("Question not found")
    if question.status != QuestionStatus.PENDING_REVIEW:
        raise ConflictError(f"Question is already {question.status}")

    generate_suggestion(db, question, llm)
    db.commit()
    db.refresh(question)
    return to_detail(db, question)


def get_stats(db: Session) -> StatsOut:
    approved, reviewed_with_draft = stats_repo.approval_counts(db)
    since = datetime.now(UTC) - timedelta(hours=24)
    return StatsOut(
        queue_size=stats_repo.count_pending(db),
        approved_without_edits_share=(
            approved / reviewed_with_draft if reviewed_with_draft else None
        ),
        llm_errors_last_24h=stats_repo.count_llm_errors_since(db, since),
    )
