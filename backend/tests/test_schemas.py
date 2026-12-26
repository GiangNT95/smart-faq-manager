import pytest
from pydantic import ValidationError

from app.schemas.admin import ReviewCreate
from app.schemas.questions import QUESTION_MAX_LENGTH, QuestionCreate


def test_question_is_trimmed():
    assert QuestionCreate(text="  hello  ").text == "hello"


@pytest.mark.parametrize("text", ["", "   ", "x" * (QUESTION_MAX_LENGTH + 1)])
def test_invalid_question_is_rejected(text):
    with pytest.raises(ValidationError):
        QuestionCreate(text=text)


@pytest.mark.parametrize(
    "body",
    [
        {"action": "approve"},
        {"action": "edit", "final_answer": "Better answer"},
        {"action": "write", "final_answer": "New answer", "add_to_faq": True},
        {"action": "reject", "reason": "Out of scope"},
    ],
)
def test_valid_reviews(body):
    ReviewCreate(**body)


@pytest.mark.parametrize(
    "body",
    [
        {"action": "approve", "final_answer": "changed"},
        {"action": "edit"},
        {"action": "write", "final_answer": "  "},
        {"action": "reject"},
        {"action": "reject", "reason": "no", "add_to_faq": True},
        {"action": "delete"},
    ],
)
def test_invalid_reviews(body):
    with pytest.raises(ValidationError):
        ReviewCreate(**body)
