from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.kb import KbEntryOut


class SuggestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    draft: str | None
    cited_entry_ids: list[int]
    reason: str | None
    model: str | None
    error: str | None
    created_at: datetime


class AdminQuestionSummary(BaseModel):
    id: int
    user_id: str
    text: str
    status: str
    topic: str | None
    has_draft: bool
    created_at: datetime


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    admin_id: str
    action: str
    final_answer: str | None
    reason: str | None
    created_at: datetime


class AdminQuestionDetail(AdminQuestionSummary):
    suggestion: SuggestionOut | None
    # Shown next to the draft so the admin can check it against its sources.
    cited_entries: list[KbEntryOut]
    latest_review: ReviewOut | None


class ReviewCreate(BaseModel):
    action: Literal["approve", "edit", "write", "reject"]
    final_answer: str | None = Field(default=None, max_length=5000)
    reason: str | None = Field(default=None, max_length=1000)
    add_to_faq: bool = False

    @model_validator(mode="after")
    def check_fields_for_action(self) -> Self:
        if self.action == "approve" and self.final_answer is not None:
            raise ValueError("approve uses the draft as is; send action 'edit' to change it")
        if self.action in ("edit", "write") and not (self.final_answer or "").strip():
            raise ValueError(f"final_answer is required for '{self.action}'")
        if self.action == "reject":
            if not (self.reason or "").strip():
                raise ValueError("reason is required for 'reject'")
            if self.add_to_faq:
                raise ValueError("a rejected question cannot be added to the FAQ")
        return self


class StatsOut(BaseModel):
    queue_size: int
    # None until there is at least one review with a draft.
    approved_without_edits_share: float | None
    llm_errors_last_24h: int
