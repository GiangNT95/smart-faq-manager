"""The demo FAQ in seed/kb_entries.json is valid input for the app."""

import json
from pathlib import Path

from app.schemas.kb import KbEntryIn

SEED_FILE = Path(__file__).resolve().parents[1] / "seed" / "kb_entries.json"


def load():
    return json.loads(SEED_FILE.read_text(encoding="utf-8"))


def test_ids_are_unique_and_sequential():
    # The evaluation set refers to entries by id.
    assert [e["id"] for e in load()] == list(range(1, len(load()) + 1))


def test_entries_pass_the_api_validation():
    for entry in load():
        body = KbEntryIn.model_validate({k: v for k, v in entry.items() if k != "id"})
        assert body.question == entry["question"], "no stray whitespace"


def test_questions_are_unique():
    questions = [e["question"].lower() for e in load()]
    assert len(questions) == len(set(questions))
