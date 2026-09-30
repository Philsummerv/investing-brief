"""ClaudeClient against a stubbed SDK surface: stop_reason handling, fallbacks, batches."""

from types import SimpleNamespace as NS

import pytest

from research.agents.claude_client import (
    ClaudeClient,
    LLMError,
    LLMRequest,
    RefusalError,
    TruncatedError,
    fallback_kwargs,
    web_search_tool,
)
from research.config import FALLBACK_BETA
from tests.helpers import make_settings


def usage(i=10, o=5):
    return NS(
        input_tokens=i,
        output_tokens=o,
        cache_read_input_tokens=0,
        cache_creation_input_tokens=0,
        iterations=None,
    )


def message(stop_reason, content, model="claude-opus-5", stop_details=None):
    return NS(stop_reason=stop_reason, content=content, model=model, usage=usage(), stop_details=stop_details)


def text(t, citations=None):
    return NS(type="text", text=t, citations=citations)


class _Stream:
    def __init__(self, msg):
        self._msg = msg

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get_final_message(self):
        return self._msg


class FakeMessages:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def stream(self, **kwargs):
        self.requests.append(kwargs)
        return _Stream(self.responses.pop(0))


class _AsyncIter:
    def __init__(self, items):
        self._items = list(items)

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self._items:
            raise StopAsyncIteration
        return self._items.pop(0)


class FakeBatches:
    def __init__(self, results):
        self._results = results
        self.created = None
        self.polls = 0

    async def create(self, requests):
        self.created = requests
        return NS(id="msgbatch_1", processing_status="in_progress")

    async def retrieve(self, batch_id):
        self.polls += 1
        counts = NS(processing=0, succeeded=1, errored=0)
        return NS(id=batch_id, processing_status="ended", request_counts=counts)

    async def cancel(self, batch_id):
        return None

    async def results(self, batch_id):
        return _AsyncIter(self._results)


def client_with(responses=(), batch_results=()):
    messages = FakeMessages(responses)
    batches = FakeBatches(batch_results)
    sdk = NS(beta=NS(messages=messages), messages=NS(batches=batches))
    return ClaudeClient(make_settings(), client=sdk), messages, batches


def req(**kw):
    base = {"model": "claude-opus-5", "system": "SYSTEM", "user": "hello", "max_tokens": 1000}
    base.update(kw)
    return LLMRequest(**base)


async def test_request_shape_uses_fallbacks_adaptive_thinking_and_cached_system() -> None:
    client, messages, _ = client_with([message("end_turn", [text('{"ok": true}')])])
    schema = {"type": "object", "properties": {}, "additionalProperties": False}
    result = await client.complete(req(effort="low", output_schema=schema), tag="t")

    sent = messages.requests[0]
    assert sent["betas"] == [FALLBACK_BETA] and sent["fallbacks"] == "default"
    assert sent["thinking"] == {"type": "adaptive"}
    assert sent["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert sent["output_config"] == {"effort": "low", "format": {"type": "json_schema", "schema": schema}}
    assert result.json() == {"ok": True}


async def test_pause_turn_is_continued_and_urls_collected() -> None:
    search_result = NS(type="web_search_tool_result", content=[NS(url="https://www.reuters.com/a")])
    cited = text("Notes.", citations=[NS(url="https://apnews.com/b")])
    client, messages, _ = client_with(
        [message("pause_turn", [text("Searching. "), search_result]), message("end_turn", [cited])]
    )
    tool = web_search_tool(3, ("reuters.com",))
    result = await client.complete(req(tools=[tool]), tag="t")

    assert len(messages.requests) == 2
    second = messages.requests[1]["messages"]
    assert second[0]["role"] == "user" and second[1]["role"] == "assistant"
    assert result.text == "Searching. Notes."
    assert result.source_urls == ["https://www.reuters.com/a", "https://apnews.com/b"]
    assert result.input_tokens == 20
    assert messages.requests[0]["tools"][0] == {
        "type": "web_search_20260209",
        "name": "web_search",
        "max_uses": 3,
        "allowed_domains": ["reuters.com"],
    }


async def test_refusal_after_fallback_raises() -> None:
    details = NS(category="cyber", explanation="declined")
    client, _, _ = client_with([message("refusal", [], stop_details=details)])
    with pytest.raises(RefusalError) as exc:
        await client.complete(req(), tag="t")
    assert exc.value.category == "cyber"


async def test_max_tokens_retries_once_with_larger_budget() -> None:
    client, messages, _ = client_with([message("max_tokens", [text("{")]), message("end_turn", [text("{}")])])
    result = await client.complete(req(max_tokens=8000), tag="t")
    assert [r["max_tokens"] for r in messages.requests] == [8000, 16000]
    assert result.text == "{}"

    client, _, _ = client_with([message("max_tokens", [text("{")])])
    with pytest.raises(TruncatedError):
        await client.complete(req(max_tokens=64000), tag="t")


async def test_batch_results_keyed_by_custom_id_and_refusals_retried_sync() -> None:
    ok = NS(custom_id="compose-a", result=NS(type="succeeded", message=message("end_turn", [text("A")])))
    refused = NS(
        custom_id="compose-b",
        result=NS(
            type="succeeded", message=message("refusal", [], stop_details=NS(category=None, explanation=""))
        ),
    )
    invalid = NS(
        custom_id="compose-c",
        result=NS(type="errored", error=NS(error=NS(type="invalid_request_error", message="bad"))),
    )
    client, messages, batches = client_with(
        responses=[message("end_turn", [text("B via fallback")])], batch_results=[ok, refused, invalid]
    )

    out = await client.run_batch({"compose-a": req(), "compose-b": req(), "compose-c": req()}, tag="compose")

    assert "fallbacks" not in batches.created[0]["params"]
    assert batches.created[0]["custom_id"] == "compose-a"
    assert out["compose-a"].text == "A"
    assert out["compose-b"].text == "B via fallback"
    assert messages.requests[0]["fallbacks"] == "default"
    assert isinstance(out["compose-c"], LLMError)


def test_fallback_kwargs_only_for_documented_models():
    assert fallback_kwargs("claude-opus-5") == {"fallbacks": "default", "betas": [FALLBACK_BETA]}
    assert fallback_kwargs("claude-sonnet-5") == {}
    assert fallback_kwargs("claude-haiku-4-5") == {}
