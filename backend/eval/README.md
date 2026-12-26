# Evaluation set

`eval_set.json` holds 35 questions against the demo FAQ (`seed/kb_entries.json`), with the
result a correct draft should have (design doc section 7).

```json
[
  { "question": "Will the dividend be transferred to my bank account?",
    "expected_entry_ids": [9], "also_ok_entry_ids": [8] },
  { "question": "How do I sell my TP shares?",
    "expected_entry_ids": null, "note": "near-miss: the FAQ covers buying only" }
]
```

- `expected_entry_ids`: the entries a correct draft must cite, or `null` when the FAQ does not
  cover the question and the model should return no draft.
- `also_ok_entry_ids` (optional): related entries the draft may also cite without failing,
  such as the registered/bearer entry next to a dividend question.
- `note` (optional): why the case is there, or what a reviewer should check in the draft text.

The set covers every FAQ entry with a paraphrase, plus multi-part questions, near-misses
(questions close to an entry that the FAQ does not answer), off-topic questions and a prompt
injection. `tests/test_eval_set.py` checks that it stays consistent with the seed FAQ.

The script checks citations only, not the wording of the draft. Notes such as "the draft must
not state a rate" are checked by reading the drafts.

## Running it

```bash
cd backend
python -m eval.run_eval              # provider from LLM_PROVIDER
LLM_PROVIDER=claude python -m eval.run_eval
```

It exits with 1 unless every case passes. It is not part of CI: with `LLM_PROVIDER=claude` it
needs Claude API credentials (`ant auth login`, or `ANTHROPIC_API_KEY`) and costs money.

## Results

| Provider | Correct | Notes |
|---|---|---|
| mock (keyword overlap) | 14/35 | Baseline. Fails most paraphrases ("stock ticker" vs "ticker symbol") and drafts for two near-misses. This is the gap the LLM has to close. |
| claude-opus-5-5 | not run | Not run for this submission, to avoid API cost (estimated at about 1-2 USD). Run `LLM_PROVIDER=claude python -m eval.run_eval` to fill this row. |
