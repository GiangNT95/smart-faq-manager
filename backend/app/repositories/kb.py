from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import KbEntry


def list_active(db: Session) -> list[KbEntry]:
    """Active entries ordered by id. The order matters: it keeps the prompt prefix
    identical between calls, so prompt caching works (design doc section 5)."""
    stmt = select(KbEntry).where(KbEntry.archived_at.is_(None)).order_by(KbEntry.id)
    return list(db.scalars(stmt))


def get(db: Session, entry_id: int) -> KbEntry | None:
    return db.get(KbEntry, entry_id)


def get_active(db: Session, entry_id: int) -> KbEntry | None:
    entry = db.get(KbEntry, entry_id)
    return entry if entry is not None and entry.archived_at is None else None
