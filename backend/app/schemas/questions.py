from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

QUESTION_MAX_LENGTH = 1000


class QuestionCreate(BaseModel):
    text: str = Field(min_length=1, max_length=QUESTION_MAX_LENGTH)

    @field_validator("text")
    @classmethod
    def not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Question must not be blank")
        return value


class QuestionOut(BaseModel):
    """What a user sees about their own question."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    text: str
    status: str
    answer: str | None = None
    rejection_reason: str | None = None
    created_at: datetime
