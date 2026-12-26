"""Run the evaluation set against the seed FAQ (no database needed).

    python -m eval.run_eval

Reports the key metrics from design doc section 7:
- wrong citations: a draft was expected but it misses an expected entry, or cites one
  that is neither expected nor listed in also_ok_entry_ids;
- missed "no draft": the FAQ does not cover the question, yet the model drafted one.
"""

import json
import sys
from pathlib import Path

from app.llm.base import KbEntryForPrompt, LLMError
from app.llm.factory import get_llm_provider
from app.llm.parsing import parse_draft

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    seed = json.loads((ROOT / "seed" / "kb_entries.json").read_text(encoding="utf-8"))
    cases = json.loads((ROOT / "eval" / "eval_set.json").read_text(encoding="utf-8"))
    if not seed or not cases:
        print("Seed FAQ or evaluation set is empty; fill them first (see their README files).")
        return 1

    entries = [KbEntryForPrompt(e["id"], e["question"], e["answer"]) for e in seed]
    valid_ids = {e.id for e in entries}
    llm = get_llm_provider()

    correct = wrong_citations = missed_no_draft = missing_draft = errors = 0
    for case in cases:
        expected = case["expected_entry_ids"]
        try:
            result = parse_draft(
                llm.draft_answer(case["question"], entries, []).raw_text, valid_ids
            )
        except LLMError as exc:
            errors += 1
            print(f"ERROR    {case['question']!r}: {exc}")
            continue

        if expected is None:
            ok = result.draft is None
            if not ok:
                missed_no_draft += 1
        elif result.draft is None:
            ok = False
            missing_draft += 1
        else:
            cited = set(result.cited_entry_ids)
            # Every expected entry, plus any related one the case allows.
            ok = set(expected) <= cited <= set(expected) | set(case.get("also_ok_entry_ids", []))
            if not ok:
                wrong_citations += 1

        correct += ok
        label = "OK  " if ok else "FAIL"
        print(
            f"{label}     {case['question']!r}: expected {expected}, "
            f"got {result.cited_entry_ids if result.draft else None}"
        )

    print(
        f"\n{correct}/{len(cases)} correct | wrong citations: {wrong_citations} | "
        f"missed no-draft: {missed_no_draft} | missing draft: {missing_draft} | errors: {errors}"
    )
    return 0 if correct == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
