"""FAQ management for admins (design doc section 3, API: /admin/kb).

Archived entries are treated as gone: they are not listed, and editing or
archiving one again returns 404. They stay in the table so that past
suggestions can still show what they cited.

Every change here alters the FAQ block in the prompt, so the next LLM call
writes a new prompt cache. Drafts already waiting for review are not
regenerated; the admin sees the current text of the cited entries.
"""

import logging
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.core.errors import NotFoundError
from app.models import KbEntry
from app.repositories import kb as kb_repo
from app.schemas.kb import KbEntryIn, KbEntryOut

logger = logging.getLogger(__name__)


def list_entries(db: Session) -> list[KbEntryOut]:
    return [KbEntryOut.model_validate(e) for e in kb_repo.list_active(db)]


def create_entry(db: Session, admin: CurrentUser, body: KbEntryIn) -> KbEntryOut:
    entry = KbEntry(**body.model_dump())
    db.add(entry)
    db.commit()
    db.refresh(entry)
    _log("kb_entry_created", admin, entry)
    return KbEntryOut.model_validate(entry)


def update_entry(db: Session, admin: CurrentUser, entry_id: int, body: KbEntryIn) -> KbEntryOut:
    entry = _get_active(db, entry_id)
    for field, value in body.model_dump().items():
        setattr(entry, field, value)
    db.commit()
    db.refresh(entry)  # updated_at is set by the database
    _log("kb_entry_updated", admin, entry)
    return KbEntryOut.model_validate(entry)


def archive_entry(db: Session, admin: CurrentUser, entry_id: int) -> None:
    entry = _get_active(db, entry_id)
    entry.archived_at = datetime.now(UTC)
    db.commit()
    _log("kb_entry_archived", admin, entry)


def _get_active(db: Session, entry_id: int) -> KbEntry:
    entry = kb_repo.get_active(db, entry_id)
    if entry is None:
        raise NotFoundError(f"FAQ entry {entry_id} not found")
    return entry


def _log(event: str, admin: CurrentUser, entry: KbEntry) -> None:
    logger.info(event, extra={"fields": {"kb_entry_id": entry.id, "admin_id": admin.id}})
