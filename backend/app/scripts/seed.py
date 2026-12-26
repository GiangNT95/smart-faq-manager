"""Load the demo FAQ into an empty kb_entries table.

    python -m app.scripts.seed

Entries keep the ids from seed/kb_entries.json, so the evaluation set can refer to them.
"""

import json
import logging
from pathlib import Path

from sqlalchemy import func, select, text

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.session import SessionLocal
from app.models import KbEntry

SEED_FILE = Path(__file__).resolve().parents[2] / "seed" / "kb_entries.json"
logger = logging.getLogger(__name__)


def main() -> None:
    setup_logging(get_settings().log_level)
    entries = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    with SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(KbEntry)):
            logger.info("seed_skipped", extra={"fields": {"reason": "kb_entries not empty"}})
            return
        for item in entries:
            db.add(
                KbEntry(
                    id=item["id"],
                    question=item["question"],
                    answer=item["answer"],
                    source_url=item.get("source_url"),
                )
            )
        db.flush()
        if entries:
            # Explicit ids bypass the sequence; move it past the highest id.
            db.execute(
                text(
                    "SELECT setval(pg_get_serial_sequence('kb_entries', 'id'), "
                    "(SELECT MAX(id) FROM kb_entries))"
                )
            )
        db.commit()
    logger.info("seed_done", extra={"fields": {"entries": len(entries)}})


if __name__ == "__main__":
    main()
