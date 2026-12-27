from fastapi import APIRouter, BackgroundTasks, status

from app.api.deps import LLMDep
from app.core.auth import UserDep
from app.db.session import DbDep, SessionFactoryDep
from app.schemas.questions import QuestionCreate, QuestionOut
from app.services import questions as service

router = APIRouter(prefix="/questions", tags=["questions"])


@router.post("", response_model=QuestionOut, status_code=status.HTTP_201_CREATED)
def submit_question(
    body: QuestionCreate,
    user: UserDep,
    db: DbDep,
    session_factory: SessionFactoryDep,
    llm: LLMDep,
    background: BackgroundTasks,
):
    question = service.submit_question(db, user, body.text)
    # Runs after the response is sent, so the user does not wait for the LLM.
    background.add_task(service.draft_in_background, session_factory, question.id, llm)
    return question


@router.get("", response_model=list[QuestionOut])
def list_my_questions(user: UserDep, db: DbDep):
    return service.list_my_questions(db, user)


@router.get("/{question_id}", response_model=QuestionOut)
def get_my_question(question_id: int, user: UserDep, db: DbDep):
    return service.get_my_question(db, user, question_id)
