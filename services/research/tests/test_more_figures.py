"""PRD F27 / Story 3.11: more key figures, the price move, and price-history figures, all from data by code."""

import httpx
import pytest
import respx

from research.collect.collector import collect
from research.collect.finnhub import FinnhubClient
from research.collect.http import RateLimiter
from research.collect.stub_provider import StubMarketDataProvider
from research.db import InMemoryStorage
from research.models import Candle
from research.policy import find_directive_phrases
from research.technicals import rsi, sma, technicals_from_candles, volume_vs_average
from tests.helpers import RUN_DATE, USER_ID, load_fixture, make_settings

FINNHUB = "finnhub.io"

# StockCharts' published Wilder RSI example ("RSI" ChartSchool article): closes and the RSI values it lists.
WILDER_CLOSES = [44.3389, 44.0902, 44.1497, 43.6124, 44.3278, 44.8264, 45.0955, 45.4245, 45.8433, 46.0826,
                 45.8931, 46.0328, 45.6140, 46.2820, 46.2820]  # fmt: skip
WILDER_NEXT = [46.0028, 46.0328, 46.4116, 46.2222, 45.6439]
WILDER_RSI = [70.53, 66.32, 66.55, 69.41, 66.36, 57.97]


async def _client_fundamentals(metric_json: dict):
    with respx.mock() as router:
        router.get(host=FINNHUB, path="/api/v1/stock/metric").mock(
            return_value=httpx.Response(200, json=metric_json)
        )
        async with httpx.AsyncClient() as http:
            return await FinnhubClient(http, "k", limiter=RateLimiter(0)).fundamentals("AAPL", RUN_DATE)


async def test_metric_parser_reads_the_new_fields() -> None:
    f = await _client_fundamentals(load_fixture("finnhub_metric_aapl.json"))
    assert f is not None
    assert (f.high_52w, f.low_52w, f.beta) == (260.1, 164.08, 1.24)
    assert f.dividend_yield_pct == 0.44
    assert (f.net_margin_pct, f.revenue_growth_pct, f.eps_growth_pct) == (24.3, 2.02, 10.31)
    assert f.debt_to_equity == 1.87
    assert f.avg_volume_10d == 52_340_000  # Finnhub reports millions of shares
    assert f.forward_pe is None  # not in this response: null, never invented


async def test_metric_parser_leaves_missing_fields_null() -> None:
    f = await _client_fundamentals({"metric": {"peTTM": 12.0}})
    assert f is not None and f.pe_ratio == 12.0
    for field in ("high_52w", "low_52w", "beta", "dividend_yield_pct", "net_margin_pct", "revenue_growth_pct",
                  "eps_growth_pct", "debt_to_equity", "forward_pe", "avg_volume_10d"):  # fmt: skip
        assert getattr(f, field) is None, field


async def test_quote_keeps_the_dollar_change() -> None:
    with respx.mock() as router:
        router.get(host=FINNHUB, path="/api/v1/quote").mock(
            return_value=httpx.Response(200, json=load_fixture("finnhub_quote_aapl.json"))
        )
        async with httpx.AsyncClient() as http:
            q = await FinnhubClient(http, "k", limiter=RateLimiter(0)).quote("AAPL")
    assert q is not None and q.change == 5.1 and q.change_pct == 2.25


def test_rsi_matches_the_published_wilder_example() -> None:
    closes = list(WILDER_CLOSES)
    values = [round(rsi(closes), 2)]
    for close in WILDER_NEXT:
        closes.append(close)
        values.append(round(rsi(closes), 2))
    assert values == WILDER_RSI


def test_rsi_edges_and_sma() -> None:
    assert rsi([1.0] * 14) is None  # needs 15 closes
    assert rsi([float(i) for i in range(1, 20)]) == 100.0  # only up days
    assert rsi([5.0] * 20) == 50.0  # no movement at all
    assert sma([1, 2, 3, 4], 4) == 2.5 and sma([1, 2, 3], 4) is None
    assert sma([float(i) for i in range(1, 201)], 200) == 100.5
    assert volume_vs_average([10.0] * 10 + [25.0]) == 2.5 and volume_vs_average([10.0] * 10) is None


def test_technicals_from_candles_needs_enough_history() -> None:
    short = [Candle(date=f"2026-09-{d:02d}", close=100.0 + d, volume=1000.0) for d in range(1, 21)]
    t = technicals_from_candles(short, source="test")
    assert t is not None and t.sma_50 is None and t.sma_200 is None  # 20 sessions only
    assert t.rsi_14 == 100.0 and t.as_of == "2026-09-20" and t.volume_vs_10d == 1.0
    assert technicals_from_candles([], source="test") is None


def _storage() -> InMemoryStorage:
    return InMemoryStorage.from_dict(
        {
            "profiles": [{"user_id": USER_ID, "onboarding_done": True}],
            "securities": [{"symbol": "AAPL", "name": "Apple Inc.", "type": "stock", "cik": "0000320193"}],
            "holdings": [{"user_id": USER_ID, "symbol": "AAPL"}],
        }
    )


@pytest.mark.parametrize("enabled", [False, True])
async def test_technicals_only_while_the_flag_is_on(enabled: bool) -> None:
    settings = make_settings(technicals_enabled=enabled, sec_fixtures_dir=None)
    stub = StubMarketDataProvider()
    calls = []
    original = stub.daily_candles

    async def spy(symbol, start, end):
        calls.append(symbol)
        return await original(symbol, start, end)

    stub.daily_candles = spy  # type: ignore[method-assign]
    with respx.mock(assert_all_called=False) as router:
        router.get("https://www.sec.gov/files/company_tickers.json").mock(
            return_value=httpx.Response(200, json=load_fixture("edgar_company_tickers.json"))
        )
        router.get("https://data.sec.gov/submissions/CIK0000320193.json").mock(
            return_value=httpx.Response(200, json=load_fixture("edgar_submissions_aapl.json"))
        )
        async with httpx.AsyncClient() as http:
            raw = (await collect(_storage(), settings, RUN_DATE, ["AAPL"], http=http, market=stub))["AAPL"]
    assert bool(calls) is enabled
    if enabled:
        assert (
            raw.technicals is not None
            and raw.technicals.sma_50 is not None
            and raw.technicals.sma_200 is not None
        )
        assert 0 <= raw.technicals.rsi_14 <= 100 and raw.technicals.source == "stub"
    else:
        assert raw.technicals is None
    assert not any(e.startswith("technicals:") for e in raw.errors)


async def test_candles_refused_by_the_plan_are_recorded_not_fatal() -> None:
    with respx.mock() as router:
        router.get(host=FINNHUB, path="/api/v1/stock/candle").mock(return_value=httpx.Response(403))
        async with httpx.AsyncClient() as http:
            client = FinnhubClient(http, "k", limiter=RateLimiter(0))
            with pytest.raises(Exception, match="not available on this plan"):
                await client.daily_candles("AAPL", RUN_DATE, RUN_DATE)


async def test_candle_parser() -> None:
    payload = {"s": "ok", "c": [100.0, 101.5], "v": [1000, 1200], "t": [1789084800, 1789171200]}
    with respx.mock() as router:
        router.get(host=FINNHUB, path="/api/v1/stock/candle").mock(
            return_value=httpx.Response(200, json=payload)
        )
        async with httpx.AsyncClient() as http:
            candles = await FinnhubClient(http, "k", limiter=RateLimiter(0)).daily_candles(
                "AAPL", RUN_DATE, RUN_DATE
            )
    assert [(c.close, c.volume) for c in candles] == [(100.0, 1000.0), (101.5, 1200.0)]
    assert candles[0].date < candles[1].date


@pytest.mark.parametrize(
    "text",
    [
        "The stock looks overbought after the run.",
        "RSI says it is oversold",
        "a golden cross formed",
        "Analysts turned bullish",
        "a bearish setup",
        "now in the buy zone",
        "a clear sell signal",
        "price is near its support level",
    ],  # fmt: skip
)
def test_signal_words_are_banned_in_brief_text(text: str) -> None:
    hits = find_directive_phrases(text, "items[0].body")
    assert [h.rule for h in hits] == ["signal_language"]


@pytest.mark.parametrize(
    "text",
    [
        "The S&P 500 entered a bear market in 2022.",
        "The 50-day average is $210.40.",
        "RSI (14 days) is 63.",
        "The company had a breakout year for services revenue.",
    ],  # fmt: skip
)
def test_plain_facts_are_not_flagged(text: str) -> None:
    assert find_directive_phrases(text) == []


def test_writers_are_told_to_avoid_signal_words() -> None:
    """QA S1: the advice policy in every writer prompt names the same words the pre-check bans."""
    from research.agents import composer, reviewer, ticker_analyst
    from research.policy import ADVICE_POLICY_FORMAT_ONLY, ADVICE_POLICY_GOAL_AWARE

    line = (
        "Never use trading-signal words such as overbought, oversold, golden or death cross, bullish, bearish"
    )
    for policy in (ADVICE_POLICY_FORMAT_ONLY, ADVICE_POLICY_GOAL_AWARE):
        assert line in " ".join(policy.split())
    prompts = [ticker_analyst.RESEARCH_SYSTEM, composer.composer_system("format_only"),
               composer.composer_system("goal_aware"), reviewer.rewrite_system("format_only")]  # fmt: skip
    for prompt in prompts:
        assert "trading-signal words" in prompt
    # Every word the line names is caught by the pre-check pattern.
    for word in ("overbought", "oversold", "golden cross", "death cross", "bullish", "bearish", "buy zone",
                 "sell zone", "buy signal", "sell signal", "support level", "resistance level"):  # fmt: skip
        assert find_directive_phrases(f"It looks {word} today.") != [], word


def test_limited_coverage_digests_drop_vendor_headlines_with_signal_words() -> None:
    """QA S1: vendor headlines are copied verbatim into limited digests, so items with signal words are dropped there,
    and the resulting brief text passes the pre-check."""
    from research.agents.ticker_analyst import degraded_digest
    from research.models import NewsItem, RawTickerData

    raw = RawTickerData(
        symbol="AAPL",
        news=[
            NewsItem(
                headline="Apple looks overbought after rally", source="Blog", url="https://www.reuters.com/a"
            ),
            NewsItem(headline="Apple opens a new store", source="Reuters", url="https://www.reuters.com/b"),
            NewsItem(
                headline="Store news",
                summary="Analysts turn bullish",
                source="X",
                url="https://www.reuters.com/c",
            ),
        ],
    )
    digest, tag = degraded_digest(raw, "AAPL", RUN_DATE, "error")
    assert tag.startswith("fallback:limited")
    assert [d.title for d in digest.developments] == ["Apple opens a new store"]
    assert [i.headline for i in digest.sections.company] == ["Apple opens a new store"]
    for item in digest.sections.company:
        assert find_directive_phrases(f"{item.headline} {item.summary}") == []

    only_signal = RawTickerData(symbol="AAPL", news=raw.news[:1])
    _digest, tag = degraded_digest(only_signal, "AAPL", RUN_DATE, "error")
    assert tag.startswith("fallback:unavailable")  # nothing usable left: coverage unavailable, not a bad item
