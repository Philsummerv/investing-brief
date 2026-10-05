"""2026-10-05 production fixes: macro always finishes synchronously in its own window (attempt timeout, one retry),
and sector/analyst calls use the Batches API when there is time, falling back to sync near the deadline."""

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo

import pytest

from research.agents.claude_client import BatchingLLM, ClaudeClient, LLMError, LLMRequest, LLMResult
from research.agents.macro import run_macro
from research.agents.ticker_analyst import analyze
from research.db import InMemoryStorage
from research.models import NewsItem, Quote, RawTickerData
from research.run import batched
from tests.helpers import REUTERS_URL, RUN_DATE, FakeLLM, analyst_output, make_settings

ET = ZoneInfo("America/New_York")
DEADLINE = datetime(2026, 9, 16, 5, 45, tzinfo=ET)


def req(user: str = "u") -> LLMRequest:
    return LLMRequest(model="claude-sonnet-5", system="s", user=user, max_tokens=100)


# ---------------------------------------------------------------------------
# BatchingLLM
# ---------------------------------------------------------------------------


async def test_concurrent_calls_share_one_batch_and_research_stops_waiting_earlier() -> None:
    inner = FakeLLM(lambda r, tag: f"answer to {r.user}")
    llm = batched(inner, make_settings(batch_gather_seconds=0.01), DEADLINE)

    research = await asyncio.gather(
        llm.complete(req("a"), tag="analyst:AAPL:research"),
        llm.complete(req("b"), tag="analyst:BRK.B:research"),
    )
    structure = await llm.complete(req("c"), tag="analyst:AAPL:structure")

    assert [r.text for r in research] == ["answer to a", "answer to b"]
    assert structure.text == "answer to c"
    assert inner.batches == [
        ("analyst", ["AAPL-research", "BRK-B-research"]),
        ("analyst", ["AAPL-structure"]),
    ]
    # Research batches stop waiting RESEARCH_BATCH_RESERVE_MINUTES (10) before the structuring batches.
    assert inner.deadlines["analyst"] == DEADLINE  # the last batch: structuring


async def test_research_batch_deadline_is_reserved() -> None:
    seen: list[datetime | None] = []

    class Recorder(FakeLLM):
        async def run_batch(self, reqs, *, tag, deadline=None):
            seen.append(deadline)
            return await super().run_batch(reqs, tag=tag, deadline=deadline)

    llm = batched(Recorder(lambda r, tag: "ok"), make_settings(batch_gather_seconds=0.01), DEADLINE)
    await llm.complete(req(), tag="sector:3571:research")
    await llm.complete(req(), tag="sector:3571:structure")
    assert seen == [DEADLINE - timedelta(minutes=10), DEADLINE]


async def test_batch_errors_reach_the_caller_and_a_caller_that_gave_up_is_skipped() -> None:
    inner = FakeLLM(lambda r, tag: LLMError("refused") if r.user == "bad" else "ok")
    llm = BatchingLLM(inner, deadline_for=lambda tag: DEADLINE, gather_seconds=0.01)

    gave_up = asyncio.ensure_future(llm.complete(req("slow"), tag="analyst:X:research"))
    ok = asyncio.ensure_future(llm.complete(req("good"), tag="analyst:Y:research"))
    bad = asyncio.ensure_future(llm.complete(req("bad"), tag="analyst:Z:research"))
    gave_up.cancel()

    assert (await ok).text == "ok"
    with pytest.raises(LLMError, match="refused"):
        await bad
    assert gave_up.cancelled()


async def test_a_batch_that_cannot_start_fails_every_waiting_call() -> None:
    class NoCredentials(FakeLLM):
        async def run_batch(self, reqs, *, tag, deadline=None):
            raise LLMError("no Claude credentials")

    llm = BatchingLLM(NoCredentials(lambda r, t: "x"), deadline_for=lambda tag: DEADLINE, gather_seconds=0)
    with pytest.raises(LLMError, match="no Claude credentials"):
        await llm.complete(req(), tag="sector:1:research")


def test_batch_results_keep_the_web_search_urls() -> None:
    """Analyst citations need the URLs seen during research, also when the research ran in a batch."""
    message = NS(
        stop_reason="end_turn",
        model="claude-sonnet-5",
        content=[
            NS(type="web_search_tool_result", content=[NS(url="https://www.sec.gov/a")]),
            NS(type="text", text="Notes.", citations=[NS(url="https://www.cnbc.com/b")]),
        ],
        usage=NS(input_tokens=1, output_tokens=1, cache_read_input_tokens=0, cache_creation_input_tokens=0),
    )
    client = ClaudeClient(make_settings(), client=NS())
    results: dict = {}
    item = NS(custom_id="AAPL-research", result=NS(type="succeeded", message=message))
    client._take_batch_item(item, {"AAPL-research": req()}, results, [], tag="analyst")
    assert results["AAPL-research"].source_urls == ["https://www.sec.gov/a", "https://www.cnbc.com/b"]


async def test_analysts_send_their_research_and_structuring_calls_as_batches() -> None:
    def handler(r, tag):
        if tag.endswith("-research"):
            return LLMResult(
                text="Notes", stop_reason="end_turn", model="claude-sonnet-5", source_urls=[REUTERS_URL]
            )
        symbol = "AAPL" if "AAPL" in tag else "NVDA"
        return analyst_output(symbol)

    storage = InMemoryStorage()
    for symbol in ("AAPL", "NVDA"):
        storage.upsert_raw_ticker_data(
            RUN_DATE,
            RawTickerData(
                symbol=symbol,
                name=symbol,
                quote=Quote(price=100.0, prev_close=97.0, change_pct=3.1, as_of=""),
                news=[NewsItem(headline=f"{symbol} rises", source="Reuters", url=REUTERS_URL)],
            ),
        )
    inner = FakeLLM(handler)
    settings = make_settings(batch_gather_seconds=0.01)
    clock = lambda: DEADLINE - timedelta(minutes=30)  # noqa: E731

    out = await analyze(
        storage, batched(inner, settings, DEADLINE), settings, RUN_DATE, ["AAPL", "NVDA"],
        deadline=DEADLINE, clock=clock, concurrency=settings.analyst_batch_concurrency,
    )  # fmt: skip

    assert sorted(out) == ["AAPL", "NVDA"]
    assert inner.batches == [
        ("analyst", ["AAPL-research", "NVDA-research"]),
        ("analyst", ["AAPL-structure", "NVDA-structure"]),
    ]
    assert storage.get_ticker_digests(RUN_DATE)["AAPL"].model == "claude-opus-5"


# ---------------------------------------------------------------------------
# Macro: synchronous, attempt timeout, one retry
# ---------------------------------------------------------------------------


class IndexVendor:
    name = "fake"

    async def quote(self, symbol):
        return Quote(price=100.0, prev_close=100.0, change_pct=0.4, as_of="")


class SlowFirstAttempt(FakeLLM):
    """The first research call hangs; later calls answer at once."""

    def __init__(self, hang_seconds: float) -> None:
        super().__init__(self._answer)
        self.hang_seconds = hang_seconds
        self.research_calls = 0

    @staticmethod
    def _answer(r, tag):
        if tag == "macro:research":
            return "HEADLINE: steady"
        return {
            "headline": "Steady",
            "summary": "Flat.",
            "indices": [],
            "calendar": [],
            "themes": [],
            "sources": [],
        }

    async def complete(self, r, *, tag):
        if tag == "macro:research":
            self.research_calls += 1
            if self.research_calls == 1:
                await asyncio.sleep(self.hang_seconds)
        return await super().complete(r, tag=tag)

    async def run_batch(self, reqs, *, tag, deadline=None):
        raise AssertionError("macro must not use the Batches API")


async def test_macro_attempt_is_cut_off_and_retried_once() -> None:
    settings = make_settings(macro_attempt_timeout_minutes=0.3 / 60, macro_min_retry_minutes=0.5 / 60)
    llm = SlowFirstAttempt(hang_seconds=30)
    storage = InMemoryStorage()

    digest = await run_macro(
        storage, llm, settings, RUN_DATE, market=IndexVendor(),
        deadline=datetime.now(UTC) + timedelta(seconds=5), clock=lambda: datetime.now(UTC), dispatch_margin_minutes=0,
    )  # fmt: skip

    assert digest.headline == "Steady" and llm.research_calls == 2
    assert storage.get_market_digest(RUN_DATE).model == "claude-opus-5"


async def test_macro_does_not_retry_without_enough_time_left() -> None:
    settings = make_settings(macro_attempt_timeout_minutes=0.3 / 60, macro_min_retry_minutes=10)
    llm = SlowFirstAttempt(hang_seconds=30)
    storage = InMemoryStorage()

    await run_macro(
        storage, llm, settings, RUN_DATE, market=IndexVendor(),
        deadline=datetime.now(UTC) + timedelta(seconds=5), clock=lambda: datetime.now(UTC), dispatch_margin_minutes=0,
    )  # fmt: skip

    assert llm.research_calls == 1
    assert storage.get_market_digest(RUN_DATE).model == "fallback"


async def test_macro_never_runs_past_its_deadline() -> None:
    settings = make_settings(macro_attempt_timeout_minutes=15)
    llm = SlowFirstAttempt(hang_seconds=30)
    storage = InMemoryStorage()
    started = datetime.now(UTC)

    await run_macro(
        storage, llm, settings, RUN_DATE, market=IndexVendor(),
        deadline=started + timedelta(seconds=0.5), clock=lambda: datetime.now(UTC), dispatch_margin_minutes=0,
    )  # fmt: skip

    assert datetime.now(UTC) - started < timedelta(seconds=3)
    assert storage.get_market_digest(RUN_DATE).model == "fallback"
