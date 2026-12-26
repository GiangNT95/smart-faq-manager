from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class KbEntryIn(BaseModel):
    # Strip first, so a blank question or answer fails min_length.
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=1, max_length=1000)
    answer: str = Field(min_length=1, max_length=5000)
    source_url: str | None = Field(default=None, max_length=500)

    @field_validator("source_url")
    @classmethod
    def blank_url_is_none(cls, value: str | None) -> str | None:
        return value or None


class KbEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    question: str
    answer: str
    source_url: str | None
    updated_at: datetime
