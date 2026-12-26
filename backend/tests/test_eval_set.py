"""The evaluation set in eval/eval_set.json is consistent with the seed FAQ."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED_IDS = {e["id"] for e in json.loads((ROOT / "seed" / "kb_entries.json").read_text("utf-8"))}
CASES = json.loads((ROOT / "eval" / "eval_set.json").read_text(encoding="utf-8"))
KEYS = {"question", "expected_entry_ids", "also_ok_entry_ids", "note"}


def test_cases_refer_to_existing_entries():
    for case in CASES:
        assert set(case) <= KEYS, case
        ids = (case["expected_entry_ids"] or []) + case.get("also_ok_entry_ids", [])
        assert set(ids) <= SEED_IDS, case["question"]


def test_no_draft_cases_have_no_allowed_entries():
    for case in CASES:
        if case["expected_entry_ids"] is None:
            assert "also_ok_entry_ids" not in case, case["question"]
        else:
            assert case["expected_entry_ids"], "use null for 'no draft'"
            assert not set(case["expected_entry_ids"]) & set(case.get("also_ok_entry_ids", []))


def test_every_entry_is_covered_and_near_misses_are_included():
    expected = {i for c in CASES for i in c["expected_entry_ids"] or []}
    assert expected == SEED_IDS
    assert sum(c["expected_entry_ids"] is None for c in CASES) >= 5
    assert sum(len(c["expected_entry_ids"] or []) > 1 for c in CASES) >= 2


def test_questions_are_unique():
    questions = [c["question"].lower() for c in CASES]
    assert len(questions) == len(set(questions))
