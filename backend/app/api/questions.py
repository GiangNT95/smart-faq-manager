from fastapi import APIRouter, status

from app.api.deps import LLMDep
from app.core.auth import UserDep
from app.db.session import DbDep
from app.schemas.questions import QuestionCreate, QuestionOut
from app.services import questions as service

router = APIRouter(prefix="/questions", tags=["questions"])


@router.post("", response_model=QuestionOut, status_code=status.HTTP_201_CREATED)
def submit_question(body: QuestionCreate, user: UserDep, db: DbDep, llm: LLMDep):
    return service.submit_question(db, user, body.text, llm)


@router.get("", response_model=list[QuestionOut])
def list_my_questions(user: UserDep, db: DbDep):
    return service.list_my_questions(db, user)


@router.get("/{question_id}", response_model=QuestionOut)
def get_my_question(question_id: int, user: UserDep, db: DbDep):
    return service.get_my_question(db, user, question_id)
