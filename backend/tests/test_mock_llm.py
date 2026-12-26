from app.llm.base import KbEntryForPrompt
from app.llm.mock import MockLLMProvider
from app.llm.parsing import parse_draft


def run(question, entries, topics=()):
    response = MockLLMProvider().draft_answer(question, entries, list(topics))
    return parse_draft(response.raw_text, {e.id for e in entries})


def test_matching_question_gets_a_cited_draft(entries):
    result = run("When will dividends be paid this year?", entries, ["dividends"])
    assert result.draft == "Once a year."
    assert result.cited_entry_ids == [1]
    assert result.topic == "dividends"


def test_unrelated_question_gets_no_draft(entries):
    result = run("Can I bring my dog to the office?", entries)
    assert result.draft is None
    assert result.topic == "general"


def test_accented_words_are_kept_whole():
    entries = [KbEntryForPrompt(1, "đây có phải là công ty TP không ?", "không nhé")]
    result = run("đây có phải là công ty TP không", entries)
    assert result.cited_entry_ids == [1]
