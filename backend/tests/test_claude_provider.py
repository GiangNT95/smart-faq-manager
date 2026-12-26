"""ClaudeProvider against a fake client: request shape and response handling,
without calling the API."""

import json
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from app.llm.base import LLMError, LLMInvalidOutputError
from app.llm.claude import REFUSAL_FALLBACK_BETA, ClaudeProvider
from app.llm.parsing import parse_draft


def make_response(text='{"draft": null}', stop_reason="end_turn", **usage):
    return SimpleNamespace(
        model="claude-opus-5-5",
        stop_reason=stop_reason,
        stop_details=SimpleNamespace(category="cyber") if stop_reason == "refusal" else None,
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=text),
        ],
        usage=SimpleNamespace(
            input_tokens=usage.get("input_tokens", 20),
            cache_read_input_tokens=usage.get("cache_read", 0),
            cache_creation_input_tokens=usage.get("cache_write", 0),
        ),
    )


class FakeClient:
    def __init__(self, result):
        self.result = result
        self.requests: list[dict] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **request):
        self.requests.append(request)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def provider(result, refusal_fallback=True):
    client = FakeClient(result)
    p = ClaudeProvider(
        model="claude-opus-5-5",
        effort="medium",
        timeout_seconds=30,
        max_retries=2,
        refusal_fallback=refusal_fallback,
        client=client,
    )
    return p, client


def test_request_caches_faq_prefix_and_puts_question_last(entries):
    p, client = provider(make_response())
    p.draft_answer("Do dividends arrive by bank transfer?", entries, ["dividends"])
    request = client.requests[0]

    system = request["system"][0]
    assert system["cache_control"] == {"type": "ephemeral"}
    assert "[1]" in system["text"] and "bank transfer" not in system["text"]
    assert "bank transfer" in request["messages"][0]["content"]
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert request["output_config"]["effort"] == "medium"
    assert request["betas"] == [REFUSAL_FALLBACK_BETA]
    assert request["fallbacks"] == "default"


def test_fallback_can_be_turned_off(entries):
    p, client = provider(make_response(), refusal_fallback=False)
    p.draft_answer("q", entries, [])
    assert "fallbacks" not in client.requests[0]
    assert "betas" not in client.requests[0]


def test_response_text_and_usage(entries):
    payload = {"draft": "Once a year.", "cited_entry_ids": [1], "reason": "r", "topic": "dividends"}
    p, _ = provider(
        make_response(json.dumps(payload), input_tokens=30, cache_read=900, cache_write=0)
    )
    response = p.draft_answer("q", entries, [])

    assert parse_draft(response.raw_text, {1, 2, 3}).cited_entry_ids == [1]
    assert response.info.model == "claude-opus-5-5"
    assert response.info.input_tokens == 930
    assert response.info.cached_tokens == 900


def test_refusal_is_an_error(entries):
    p, _ = provider(make_response(stop_reason="refusal"))
    with pytest.raises(LLMError, match="cyber"):
        p.draft_answer("q", entries, [])


def test_truncated_output_is_invalid(entries):
    p, _ = provider(make_response(stop_reason="max_tokens"))
    with pytest.raises(LLMInvalidOutputError):
        p.draft_answer("q", entries, [])


def test_api_failures_become_llm_errors(entries):
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    p, _ = provider(anthropic.APIConnectionError(request=request))
    with pytest.raises(LLMError, match="unreachable"):
        p.draft_answer("q", entries, [])
