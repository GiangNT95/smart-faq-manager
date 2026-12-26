import json

import pytest

from app.llm.base import LLMInvalidOutputError
from app.llm.parsing import parse_draft

VALID_IDS = {1, 2, 3}


def raw(**fields) -> str:
    return json.dumps(fields)


def test_valid_draft():
    result = parse_draft(
        raw(draft="Once a year.", cited_entry_ids=[1], reason="entry 1", topic=" Dividends "),
        VALID_IDS,
    )
    assert result.draft == "Once a year."
    assert result.cited_entry_ids == [1]
    assert result.topic == "dividends"


def test_no_draft_when_faq_does_not_cover_question():
    result = parse_draft(raw(draft=None, cited_entry_ids=[], reason="not covered"), VALID_IDS)
    assert result.draft is None


def test_draft_citing_unknown_entry_is_discarded():
    result = parse_draft(raw(draft="Made up.", cited_entry_ids=[1, 99]), VALID_IDS)
    assert result.draft is None
    assert "99" in result.reason


def test_draft_without_citations_is_discarded():
    result = parse_draft(raw(draft="Ungrounded.", cited_entry_ids=[]), VALID_IDS)
    assert result.draft is None


def test_code_fence_is_accepted():
    text = '```json\n{"draft": null, "cited_entry_ids": []}\n```'
    assert parse_draft(text, VALID_IDS).draft is None


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "[1, 2]",
        raw(draft=123),
        raw(draft="x", cited_entry_ids="1"),
        raw(draft="x", cited_entry_ids=[True]),
    ],
)
def test_invalid_output_raises(text):
    with pytest.raises(LLMInvalidOutputError):
        parse_draft(text, VALID_IDS)
