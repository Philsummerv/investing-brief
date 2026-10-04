"""ClaudeClient against a stubbed SDK surface: stop_reason handling, fallbacks, batches."""

from types import SimpleNamespace as NS

import anthropic
import httpx2
import pytest

from research.agents.claude_client import (
    ClaudeClient,
    LLMError,
    LLMRequest,
    RefusalError,
    TruncatedError,
    blocked_search_domains,
    fallback_kwargs,
    web_search_tool,
)
from research.config import CRAWLER_BLOCKED_DOMAINS, FALLBACK_BETA, SEARCH_DOMAINS, SOURCE_DOMAINS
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
        if isinstance(self._msg, Exception):
            raise self._msg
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


BLOCKED_MESSAGE = (
    "The following domains are not accessible to our user agent: "
    "['apnews.com', 'barrons.com', 'ft.com', 'marketwatch.com', 'reuters.com', 'wsj.com']"
)


def blocked_400(message: str = BLOCKED_MESSAGE) -> anthropic.BadRequestError:
    body = {"type": "error", "error": {"type": "invalid_request_error", "message": message}}
    response = httpx2.Response(
        400, json=body, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    )
    return anthropic.BadRequestError(f"Error code: 400 - {body}", response=response, body=body)


def test_search_domains_exclude_crawler_blocked_sites_but_sources_keep_them() -> None:
    settings = make_settings()
    candidates = {
        "axios.com",
        "fortune.com",
        "morningstar.com",
        "investing.com",
        "benzinga.com",
        "techcrunch.com",
    }
    assert candidates | {"fiercebiotech.com"} <= set(settings.search_domains) & set(settings.source_domains)
    assert not CRAWLER_BLOCKED_DOMAINS & set(settings.search_domains)
    assert set(settings.search_domains) | CRAWLER_BLOCKED_DOMAINS == set(SOURCE_DOMAINS)
    assert settings.search_domains == SEARCH_DOMAINS and "sec.gov" in SEARCH_DOMAINS
    assert {"reuters.com", "apnews.com", "wsj.com"} <= set(settings.source_domains)
    assert settings.reputable_domains == settings.source_domains


def test_blocked_domains_parsed_from_the_400_message() -> None:
    assert blocked_search_domains(str(blocked_400())) == CRAWLER_BLOCKED_DOMAINS
    assert blocked_search_domains("some other invalid request") == set()


async def test_blocked_domains_are_dropped_and_the_call_retried_once(
    caplog: pytest.LogCaptureFixture,
) -> None:
    rows = []
    sdk_messages = FakeMessages(
        [
            blocked_400(
                "The following domains are not accessible to our user agent: ['nasdaq.com', 'ft.com']"
            ),
            message("end_turn", [text("ok")]),
        ]
    )
    sdk = NS(beta=NS(messages=sdk_messages), messages=NS(batches=FakeBatches(())))
    client = ClaudeClient(make_settings(), client=sdk, recorder=NS(record=rows.append))

    tool = web_search_tool(3, ("sec.gov", "nasdaq.com"))
    result = await client.complete(req(tools=[tool]), tag="analyst:AAPL:research")

    assert result.text == "ok"
    sent = [r["tools"][0]["allowed_domains"] for r in sdk_messages.requests]
    assert sent == [["sec.gov", "nasdaq.com"], ["sec.gov"]]
    warning = next(r for r in caplog.records if r.levelname == "WARNING")
    assert "dropped crawler-blocked domains: nasdaq.com;" in warning.getMessage()  # only what was in the list
    assert len(rows) == 1  # the rejected request used no tokens; the retry is recorded as usual


async def test_blocked_domains_retry_happens_only_once() -> None:
    again = blocked_400("The following domains are not accessible to our user agent: ['finance.yahoo.com']")
    client, messages, _ = client_with(
        [blocked_400("The following domains are not accessible to our user agent: ['nasdaq.com']"), again]
    )
    tool = web_search_tool(3, ("sec.gov", "nasdaq.com", "finance.yahoo.com"))
    with pytest.raises(LLMError, match="BadRequestError"):
        await client.complete(req(tools=[tool]), tag="t")
    assert len(messages.requests) == 2


async def test_never_retries_with_an_unrestricted_search() -> None:
    client, messages, _ = client_with(
        [blocked_400("The following domains are not accessible to our user agent: ['reuters.com']")]
    )
    with pytest.raises(LLMError):
        await client.complete(req(tools=[web_search_tool(3, ("reuters.com",))]), tag="t")
    assert len(messages.requests) == 1

    client, messages, _ = client_with([blocked_400()])  # none of the named sites are in the list
    with pytest.raises(LLMError):
        await client.complete(req(tools=[web_search_tool(3, ("sec.gov",))]), tag="t")
    assert len(messages.requests) == 1


async def test_blocked_domain_batch_item_is_retried_sync_without_them() -> None:
    errored = NS(
        custom_id="a",
        result=NS(type="errored", error=NS(error=NS(type="invalid_request_error", message=BLOCKED_MESSAGE))),
    )
    client, messages, _ = client_with(
        [blocked_400(), message("end_turn", [text("ok")])], batch_results=[errored]
    )
    out = await client.run_batch({"a": req(tools=[web_search_tool(3, ("sec.gov", "reuters.com"))])}, tag="b")
    assert out["a"].text == "ok"
    assert messages.requests[-1]["tools"][0]["allowed_domains"] == ["sec.gov"]


def test_reuters_still_a_valid_citation() -> None:
    """Crawler-blocked sites leave the search list only: their URLs still pass the citation allow-list."""
    from research.agents.digest_utils import clean_sources
    from research.models import Source

    url = "https://www.reuters.com/markets/us/stocks-2026-10-04/"
    sources = [Source(id=3, title="Reuters", url=url, publisher="Reuters")]
    kept, _ = clean_sources(sources, known_urls=set(), allowed_domains=make_settings().source_domains)
    assert [s.url for s in kept] == [url]


SCHEMA = {"type": "object", "properties": {}, "additionalProperties": False}


@pytest.mark.parametrize("model", ["claude-haiku-4-5", "claude-haiku-4-5-20251001"])
def test_haiku_requests_omit_adaptive_thinking_and_effort(model: str) -> None:
    params = req(model=model, effort="medium", output_schema=SCHEMA).base_params()
    assert "thinking" not in params
    assert params["output_config"] == {
        "format": {"type": "json_schema", "schema": SCHEMA}
    }  # structured output kept
    assert "output_config" not in req(model=model, effort="medium").base_params()


@pytest.mark.parametrize("model", ["claude-sonnet-5", "claude-opus-5", "some-future-model"])
def test_other_models_keep_adaptive_thinking_and_effort(model: str) -> None:
    params = req(model=model, effort="medium", output_schema=SCHEMA).base_params()
    assert params["thinking"] == {"type": "adaptive"}
    assert params["output_config"] == {
        "effort": "medium",
        "format": {"type": "json_schema", "schema": SCHEMA},
    }


async def test_haiku_call_is_streamed_without_thinking_and_recorded_at_haiku_prices() -> None:
    from decimal import Decimal

    from research.ops.usage import cost_usd

    rows = []
    sdk_messages = FakeMessages([message("end_turn", [text("{}")], model="claude-haiku-4-5")])
    sdk = NS(beta=NS(messages=sdk_messages), messages=NS(batches=FakeBatches(())))
    client = ClaudeClient(make_settings(), client=sdk, recorder=NS(record=rows.append))

    await client.complete(req(model="claude-haiku-4-5", effort="medium"), tag="compose:u1")

    sent = sdk_messages.requests[0]
    assert "thinking" not in sent and "output_config" not in sent and "fallbacks" not in sent
    assert rows[0].model == "claude-haiku-4-5"
    assert rows[0].cost_usd == cost_usd("claude-haiku-4-5", 10, 5) == Decimal("0.000035")  # $1/$5 per MTok
