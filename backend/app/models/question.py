import enum
from datetime import datetime

from sqlalchemy import DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class QuestionStatus(enum.StrEnum):
    PENDING_REVIEW = "pending_review"
    ANSWERED = "answered"
    REJECTED = "rejected"


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), index=True)
    text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(20), index=True, default=QuestionStatus.PENDING_REVIEW
    )
    topic: Mapped[str | None] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    suggestions: Mapped[list["Suggestion"]] = relationship(  # noqa: F821
        back_populates="question", order_by="Suggestion.id"
    )
    reviews: Mapped[list["Review"]] = relationship(  # noqa: F821
        back_populates="question", order_by="Review.id"
    )
