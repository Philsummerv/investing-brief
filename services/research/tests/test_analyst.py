import asyncio
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from research.agents import ticker_analyst
from research.agents.claude_client import LLMError, LLMResult
from research.agents.digest_utils import LIMITED_MODEL_TAG, UNAVAILABLE_MODEL_TAG
from research.agents.ticker_analyst import analyze, needs_llm
from research.db import InMemoryStorage
from research.models import Dividend, Earnings, Filing, NewsItem, Quote, RawTickerData
from research.policy import COVERAGE_UNAVAILABLE_HEADLINE, LIMITED_COVERAGE_PREFIX, WHY_UNAVAILABLE_FILING
from tests.helpers import REUTERS_URL, RUN_DATE, FakeLLM, make_settings

LIMITED_ERROR = f"{LIMITED_MODEL_TAG}:error"
LIMITED_DEADLINE = f"{LIMITED_MODEL_TAG}:deadline"
UNAVAILABLE_ERROR = f"{UNAVAILABLE_MODEL_TAG}:error"
QUOTE_FLAT = Quote(price=100.0, prev_close=99.5, change_pct=0.5, as_of="2026-09-15T20:00:00+00:00")
EARNINGS = Earnings(date="2026-10-29", eps_estimate=1.78, time="amc")


def _quiet() -> RawTickerData:
    return RawTickerData(symbol="MSFT", name="Microsoft", quote=QUOTE_FLAT, earnings=EARNINGS)


def _newsy() -> RawTickerData:
    return RawTickerData(
        symbol="AAPL",
        name="Apple Inc.",
        quote=Quote(price=231.5, prev_close=226.4, change_pct=2.25, as_of=""),
        news=[NewsItem(headline="Apple shares rise", source="Reuters", url=REUTERS_URL)],
        filings=[
            Filing(
                form="8-K",
                filed_at="2026-09-15",
                description="Results of operations",
                url="https://www.sec.gov/x.htm",
            )
        ],
        earnings=EARNINGS,
    )


def _with(**update) -> RawTickerData:
    return _quiet().model_copy(update=update)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (_quiet(), False),  # +0.5%, earnings 43 days out
        (_with(quote=None), False),
        (_with(quote=QUOTE_FLAT.model_copy(update={"change_pct": -0.99})), False),
        (_with(quote=QUOTE_FLAT.model_copy(update={"change_pct": 1.0})), True),  # |move| must be < 1.0
        (_with(quote=QUOTE_FLAT.model_copy(update={"change_pct": -2.4})), True),
        (_with(earnings=Earnings(date="2026-09-23", time="bmo")), True),  # 7 days out
        (_with(earnings=Earnings(date="2026-09-24", time="bmo")), False),  # 8 days out
        (_with(dividends=[Dividend(ex_date="2026-09-18", amount=0.83)]), True),
        (_with(dividends=[Dividend(ex_date="2026-09-01", amount=0.83)]), False),  # already past
        (_newsy(), True),
        (_with(filings=_newsy().filings), True),
        (_newsy().model_copy(update={"type": "mutual_fund"}), False),
    ],
)
def test_quiet_ticker_shortcut(raw: RawTickerData, expected: bool) -> None:
    assert needs_llm(raw, RUN_DATE, quiet_move_pct=1.0, event_window_days=7) is expected


async def test_quiet_symbol_skips_llm() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _quiet())
    llm = FakeLLM(lambda req, tag: (_ for _ in ()).throw(AssertionError("LLM must not be called")))

    out = await analyze(storage, llm, make_settings(), RUN_DATE, ["MSFT"])

    assert llm.calls == []
    assert out["MSFT"].materiality == 0
    assert out["MSFT"].upcoming[0].event == "Earnings report after the close"
    stored = storage.get_ticker_digests(RUN_DATE)["MSFT"]
    assert stored.model is None


async def test_research_then_structure_with_source_hygiene() -> None:
    def handler(req, tag):
        if tag.endswith(":research"):
            assert req.tools and req.tools[0]["type"] == "web_search_20260209"
            assert "reuters.com" in req.tools[0]["allowed_domains"]
            assert req.output_schema is None
            return LLMResult(
                text="PRICE: up 2.25% on iPhone reviews. Source: " + REUTERS_URL,
                stop_reason="end_turn",
                model="claude-opus-5",
                input_tokens=100,
                output_tokens=50,
                source_urls=[REUTERS_URL],
            )
        assert tag.endswith(":structure")
        assert req.tools is None and req.output_schema is not None
        assert REUTERS_URL in req.user
        return {
            "symbol": "aapl",
            "headline": "Apple rises after iPhone reviews",
            "materiality": 7,
            "price_context": "Up 2.25%.",
            "developments": [
                {
                    "title": "Unsupported rumor",
                    "what_happened": "x",
                    "why_it_matters": "y",
                    "category": "news",
                    "source_ids": [5],
                },
                {
                    "title": "Positive reviews",
                    "what_happened": "x",
                    "why_it_matters": "y",
                    "category": "news",
                    "source_ids": [9, 5],
                },
            ],
            "upcoming": [{"date": "2026-01-01", "event": "stale"}],
            "sources": [
                {"id": 5, "title": "Blog", "url": "https://rumors.example.com/aapl", "publisher": "Blog"},
                {"id": 9, "title": "Reuters", "url": REUTERS_URL, "publisher": "Reuters"},
            ],
        }

    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy())
    llm = FakeLLM(handler)

    out = await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"])

    d = out["AAPL"]
    assert llm.tags() == ["analyst:AAPL:research", "analyst:AAPL:structure"]
    assert d.symbol == "AAPL"
    assert d.materiality == 5  # clamped
    assert [s.url for s in d.sources] == [REUTERS_URL]
    assert [s.id for s in d.sources] == [0]
    assert [dev.title for dev in d.developments] == ["Positive reviews"]
    assert d.developments[0].source_ids == [0]
    assert [(u.date, u.event) for u in d.upcoming] == [("2026-10-29", "Earnings report after the close")]
    assert storage.get_ticker_digests(RUN_DATE)["AAPL"].model == "claude-opus-5"


async def test_llm_failure_writes_limited_coverage_digest() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy())
    llm = FakeLLM(lambda req, tag: LLMError("refused"))

    out = await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"])

    d = out["AAPL"]
    assert d.materiality == 2  # |2.25%| > 2.0
    assert d.headline == LIMITED_COVERAGE_PREFIX + "Filed Form 8-K"
    assert [dev.category for dev in d.developments] == ["filing", "news"]
    assert d.developments[0].why_it_matters == WHY_UNAVAILABLE_FILING
    assert {s.url for s in d.sources} == {REUTERS_URL, "https://www.sec.gov/x.htm"}
    assert storage.get_ticker_digests(RUN_DATE)["AAPL"].model == LIMITED_ERROR

    # A later rerun retries fallback digests but keeps model-written ones.
    llm.handler = lambda req, tag: LLMError("still down")
    await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"])
    assert len(llm.calls) == 2


def test_price_context_wording() -> None:
    assert (
        ticker_analyst.price_context(_newsy())
        == "Last price $231.50, up 2.2% from the prior close of $226.40."
    )


class SlowLLM:
    def __init__(self) -> None:
        self.started = 0

    async def complete(self, req, *, tag):
        self.started += 1
        await asyncio.sleep(5)
        raise AssertionError("should have been canceled")

    async def run_batch(self, reqs, *, tag, deadline=None):
        raise AssertionError("analyst never batches")


ET = ZoneInfo("America/New_York")
ANALYZE_DEADLINE = datetime(2026, 9, 16, 5, 45, tzinfo=ET)


async def test_no_analyst_dispatch_after_cutoff() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy())
    storage.upsert_raw_ticker_data(RUN_DATE, _quiet())
    llm = FakeLLM(lambda req, tag: (_ for _ in ()).throw(AssertionError("no dispatch after cutoff")))
    clock = lambda: datetime(2026, 9, 16, 5, 36, tzinfo=ET)  # noqa: E731  cutoff is 05:35

    out = await analyze(
        storage, llm, make_settings(), RUN_DATE, ["AAPL", "MSFT"], deadline=ANALYZE_DEADLINE, clock=clock
    )

    assert llm.calls == []
    stored = storage.get_ticker_digests(RUN_DATE)
    assert stored["AAPL"].model == LIMITED_DEADLINE and out["AAPL"].sources
    assert stored["MSFT"].model is None  # quiet tickers never needed the model


async def test_in_flight_analyst_canceled_at_deadline() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy())
    llm = SlowLLM()
    deadline = datetime.now(UTC) + timedelta(seconds=0.3)
    settings = make_settings(batch_fallback_margin_minutes=0)

    await analyze(storage, llm, settings, RUN_DATE, ["AAPL"], deadline=deadline)

    assert llm.started == 1
    assert storage.get_ticker_digests(RUN_DATE)["AAPL"].model == LIMITED_DEADLINE


async def test_llm_failure_without_filings_or_news_writes_coverage_unavailable() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _with(quote=QUOTE_FLAT.model_copy(update={"change_pct": -3.1})))
    llm = FakeLLM(lambda req, tag: LLMError("refused"))

    out = await analyze(storage, llm, make_settings(), RUN_DATE, ["MSFT"])

    d = out["MSFT"]
    assert (d.headline, d.materiality, d.developments, d.sources) == (
        COVERAGE_UNAVAILABLE_HEADLINE,
        0,
        [],
        [],
    )
    assert d.price_context.startswith("Last price $100.00, down 3.1%")
    assert [u.date for u in d.upcoming] == ["2026-10-29"]
    assert storage.get_ticker_digests(RUN_DATE)["MSFT"].model == UNAVAILABLE_ERROR


@pytest.mark.parametrize(
    "errors",
    [
        [
            "news: HTTP 429",
            "filings: timeout",
            "quote: HTTP 429",
            "earnings: HTTP 429",
            "dividends: HTTP 429",
        ],
        ["news: HTTP 500"],
        ["filings: CIK not found"],
        ["collect: failed"],
    ],
)
async def test_collector_failure_is_not_reported_as_quiet(errors: list[str]) -> None:
    """QUIET-001: a failed source means we don't know the day was quiet."""
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _with(quote=None, earnings=None, errors=errors))
    llm = FakeLLM(lambda req, tag: (_ for _ in ()).throw(AssertionError("LLM must not be called")))

    out = await analyze(storage, llm, make_settings(), RUN_DATE, ["MSFT"])

    assert llm.calls == []
    assert out["MSFT"].headline == COVERAGE_UNAVAILABLE_HEADLINE
    assert "No notable news" not in out["MSFT"].headline
    assert storage.get_ticker_digests(RUN_DATE)["MSFT"].model == UNAVAILABLE_ERROR


async def test_collect_deadline_gives_unavailable_deadline_and_quote_only_failure_stays_quiet() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _with(quote=None, earnings=None, errors=["collect: deadline"]))
    storage.upsert_raw_ticker_data(
        RUN_DATE,
        RawTickerData(symbol="JNJ", name="J&J", quote=None, errors=["quote: HTTP 500", "dividends: timeout"]),
    )
    storage.upsert_raw_ticker_data(
        RUN_DATE, RawTickerData(symbol="VFIAX", name="Fund", type="mutual_fund", errors=["news: HTTP 500"])
    )
    llm = FakeLLM(lambda req, tag: (_ for _ in ()).throw(AssertionError("LLM must not be called")))

    await analyze(storage, llm, make_settings(), RUN_DATE, ["MSFT", "JNJ", "VFIAX"])

    stored = storage.get_ticker_digests(RUN_DATE)
    assert stored["MSFT"].model == f"{UNAVAILABLE_MODEL_TAG}:deadline"
    assert stored["JNJ"].model is None  # news and filings were collected and empty: really quiet
    assert stored["VFIAX"].model is None  # funds always take the shortcut (D9)


async def test_symbol_without_raw_row_gets_coverage_unavailable_and_is_retried() -> None:
    storage = InMemoryStorage()
    llm = FakeLLM(lambda req, tag: (_ for _ in ()).throw(AssertionError("LLM must not be called")))

    out = await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"])

    assert out["AAPL"].headline == COVERAGE_UNAVAILABLE_HEADLINE and out["AAPL"].price_context == ""
    assert storage.get_ticker_digests(RUN_DATE)["AAPL"].model == UNAVAILABLE_ERROR

    # Degraded digests are never reused: once raw data exists, a rerun analyzes the symbol.
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy())
    llm.handler = lambda req, tag: LLMError("still down")
    await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"])
    assert storage.get_ticker_digests(RUN_DATE)["AAPL"].model == LIMITED_ERROR
