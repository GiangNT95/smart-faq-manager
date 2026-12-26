from fastapi import APIRouter
from fastapi import status as http_status

from app.api.deps import LLMDep
from app.core.auth import AdminDep
from app.db.session import DbDep
from app.models import QuestionStatus
from app.schemas.admin import (
    AdminQuestionDetail,
    AdminQuestionSummary,
    ReviewCreate,
    StatsOut,
)
from app.schemas.kb import KbEntryIn, KbEntryOut
from app.services import kb as kb_service
from app.services import reviews as review_service

# Every route here requires the admin role.
router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/questions", response_model=list[AdminQuestionSummary])
def list_questions(
    _: AdminDep,
    db: DbDep,
    status: QuestionStatus | None = QuestionStatus.PENDING_REVIEW,
    topic: str | None = None,
):
    return review_service.list_questions(db, status, topic)


@router.get("/questions/{question_id}", response_model=AdminQuestionDetail)
def get_question(question_id: int, _: AdminDep, db: DbDep):
    return review_service.get_detail(db, question_id)


@router.post("/questions/{question_id}/review", response_model=AdminQuestionDetail)
def review_question(question_id: int, body: ReviewCreate, admin: AdminDep, db: DbDep):
    return review_service.review_question(db, admin, question_id, body)


@router.post("/questions/{question_id}/regenerate", response_model=AdminQuestionDetail)
def regenerate(question_id: int, _: AdminDep, db: DbDep, llm: LLMDep):
    return review_service.regenerate(db, question_id, llm)


@router.get("/kb", response_model=list[KbEntryOut])
def list_kb(_: AdminDep, db: DbDep):
    return kb_service.list_entries(db)


@router.post("/kb", response_model=KbEntryOut, status_code=http_status.HTTP_201_CREATED)
def create_kb(body: KbEntryIn, admin: AdminDep, db: DbDep):
    return kb_service.create_entry(db, admin, body)


@router.put("/kb/{entry_id}", response_model=KbEntryOut)
def update_kb(entry_id: int, body: KbEntryIn, admin: AdminDep, db: DbDep):
    return kb_service.update_entry(db, admin, entry_id, body)


@router.delete("/kb/{entry_id}", status_code=http_status.HTTP_204_NO_CONTENT)
def archive_kb(entry_id: int, admin: AdminDep, db: DbDep):
    kb_service.archive_entry(db, admin, entry_id)


@router.get("/stats", response_model=StatsOut)
def stats(_: AdminDep, db: DbDep):
    return review_service.get_stats(db)
