# Demo FAQ data

`kb_entries.json` holds the demo knowledge base: 20-30 Q&A pairs rewritten from TP's public
shareholder FAQ (design doc section 2), read on 2026-12-26. Figures that go out of date
(market capitalisation, tax rates, event dates) were left out on purpose.

Format, one object per entry:

```json
[
  {
    "id": 1,
    "question": "Where can I find the annual report?",
    "answer": "…",
    "source_url": "https://www.tp.com/en-us/investors/individual-shareholders/faq-and-glossary/"
  }
]
```

- Keep `id` stable: the evaluation set (`eval/eval_set.json`) refers to it.
- Avoid entries with figures or dates that go out of date.
- Rewrite in your own words; this is demo data, not an official source.

Load it with `python -m app.scripts.seed` (it only runs on an empty table).
