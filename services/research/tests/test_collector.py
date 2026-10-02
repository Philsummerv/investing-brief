import asyncio
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest
import respx

from research.collect.collector import collect, unique_symbols
from research.collect.http import (
    MAX_RETRY_DELAY_SECONDS,
    CollectorError,
    get_json,
    parse_retry_after,
    retry_delay,
    stage_deadline,
)
from research.collect.market_data import MarketDataProvider, build_provider
from research.db import InMemoryStorage
from research.models import Dividend, Quote
from tests.helpers import RUN_DATE, USER_ID, load_fixture, make_settings

FINNHUB = "finnhub.io"


def _storage() -> InMemoryStorage:
    return InMemoryStorage.from_dict(
        {
            "profiles": [{"user_id": USER_ID, "onboarding_done": True}],
            "securities": [
                {"symbol": "AAPL", "name": "Apple Inc.", "type": "stock", "cik": "0000320193"},
                {"symbol": "VTI", "name": "Vanguard Total Stock Market ETF", "type": "etf"},
            ],
            "holdings": [
                {"user_id": USER_ID, "symbol": "aapl", "shares": 1},
                {"user_id": USER_ID, "symbol": "VTI"},
            ],
            "watchlist": [{"user_id": USER_ID, "symbol": "AAPL"}],
        }
    )


def _mock_sec(router: respx.MockRouter) -> None:
    router.get("https://www.sec.gov/files/company_tickers.json").mock(
        return_value=httpx.Response(200, json=load_fixture("edgar_company_tickers.json"))
    )
    router.get("https://data.sec.gov/submissions/CIK0000320193.json").mock(
        return_value=httpx.Response(200, json=load_fixture("edgar_submissions_aapl.json"))
    )


def _mock_v05(router: respx.MockRouter) -> None:
    """Key figures and analyst rating changes (PRD v0.5, Story 3.9)."""
    router.get(host=FINNHUB, path="/api/v1/stock/metric").mock(
        return_value=httpx.Response(200, json=load_fixture("finnhub_metric_aapl.json"))
    )
    router.get(host=FINNHUB, path="/api/v1/stock/upgrade-downgrade").mock(
        return_value=httpx.Response(200, json=load_fixture("finnhub_upgrade_downgrade_aapl.json"))
    )


def test_unique_symbols_across_holdings_and_watchlist() -> None:
    assert unique_symbols(_storage(), [USER_ID]) == ["AAPL", "VTI"]


@pytest.mark.respx(assert_all_called=False)
async def test_collector_records_partial_failures(respx_mock: respx.MockRouter) -> None:
    _mock_sec(respx_mock)
    _mock_v05(respx_mock)
    respx_mock.get(host=FINNHUB, path="/api/v1/quote", params={"symbol": "AAPL"}).mock(
        return_value=httpx.Response(200, json=load_fixture("finnhub_quote_aapl.json"))
    )
    respx_mock.get(host=FINNHUB, path="/api/v1/quote", params={"symbol": "VTI"}).mock(
        return_value=httpx.Response(200, json={"c": 300.0, "pc": 301.0, "dp": -0.33, "t": 1789502400})
    )
    news = respx_mock.get(host=FINNHUB, path="/api/v1/company-news").mock(return_value=httpx.Response(500))
    respx_mock.get(host=FINNHUB, path="/api/v1/calendar/earnings").mock(
        return_value=httpx.Response(200, json=load_fixture("finnhub_earnings_aapl.json"))
    )
    respx_mock.get(host=FINNHUB, path="/api/v1/stock/dividend").mock(side_effect=httpx.ReadTimeout("slow"))

    storage = _storage()
    settings = make_settings()
    async with httpx.AsyncClient() as http:
        results = await collect(storage, settings, RUN_DATE, ["AAPL", "VTI"], http=http)

    aapl = results["AAPL"]
    assert aapl.quote is not None and aapl.quote.change_pct == 2.25
    assert aapl.news == []
    assert [f.form for f in aapl.filings] == ["4", "8-K"]
    assert aapl.earnings is not None and aapl.earnings.time == "amc" and aapl.earnings.eps_estimate == 1.78
    assert sorted(aapl.errors) == ["dividends: timeout", "news: HTTP 500"]
    assert news.calls[0].request.headers["X-Finnhub-Token"] == "test-key"

    vti = results["VTI"]
    assert vti.filings == []  # ETFs have no CIK; that is not an error
    assert "filings" not in " ".join(vti.errors)
    assert storage.get_raw_ticker_data(RUN_DATE)["VTI"].quote.price == 300.0


@pytest.mark.respx(assert_all_called=False)
async def test_collector_news_filters_window_and_duplicates(respx_mock: respx.MockRouter) -> None:
    _mock_sec(respx_mock)
    _mock_v05(respx_mock)
    respx_mock.get(host=FINNHUB, path="/api/v1/quote").mock(
        return_value=httpx.Response(200, json=load_fixture("finnhub_quote_aapl.json"))
    )
    respx_mock.get(host=FINNHUB, path="/api/v1/company-news").mock(
        return_value=httpx.Response(200, json=load_fixture("finnhub_news_aapl.json"))
    )
    respx_mock.get(host=FINNHUB, path="/api/v1/calendar/earnings").mock(
        return_value=httpx.Response(200, json={"earningsCalendar": []})
    )
    respx_mock.get(host=FINNHUB, path="/api/v1/stock/dividend").mock(
        return_value=httpx.Response(200, json=load_fixture("finnhub_dividends_aapl.json"))
    )
    async with httpx.AsyncClient() as http:
        results = await collect(
            _storage(), make_settings(commentary_section_enabled=True), RUN_DATE, ["AAPL"], http=http
        )

    aapl = results["AAPL"]
    assert aapl.errors == []
    assert [n.source for n in aapl.news] == ["Business Wire", "Reuters"]
    assert aapl.earnings is None
    assert aapl.dividends[0].amount == 0.26
    # v0.5: SEC SIC industry from the same submissions call, key figures, and attributed rating changes.
    assert aapl.industry is not None and aapl.industry.sic_code == "3571"
    assert aapl.industry.sic_description == "Electronic Computers"
    figures = aapl.fundamentals
    assert figures is not None and figures.pe_ratio == 35.1 and figures.eps_ttm == 6.59
    assert figures.market_cap == 3420000.5 * 1_000_000
    # Finnhub has no revenue total: market cap ($3.42T) / P/S (8.75) = about $390.9B, Apple's real scale.
    assert figures.revenue_ttm == 390_857_000_000
    assert figures.as_of == RUN_DATE.isoformat() and figures.source == "finnhub"
    assert [c.source for c in aapl.commentary] == ["Example Securities", "Sample Capital"]
    first = aapl.commentary[0]
    assert first.kind == "analyst_rating" and first.headline == "Example Securities upgraded AAPL: Buy"
    assert first.summary == "Example Securities upgraded AAPL with a rating of Buy (previously Hold)."
    assert first.url == ""  # Finnhub gives no article URL


@pytest.mark.respx(assert_all_called=False)
async def test_v05_sources_fail_softly(respx_mock: respx.MockRouter) -> None:
    """`industry:`, `fundamentals:`, `commentary:` failures are recorded, never fatal (FR12)."""
    respx_mock.get("https://www.sec.gov/files/company_tickers.json").mock(
        return_value=httpx.Response(200, json=load_fixture("edgar_company_tickers.json"))
    )
    respx_mock.get("https://data.sec.gov/submissions/CIK0000320193.json").mock(
        return_value=httpx.Response(404)
    )
    respx_mock.get(host=FINNHUB, path="/api/v1/quote").mock(
        return_value=httpx.Response(200, json=load_fixture("finnhub_quote_aapl.json"))
    )
    respx_mock.get(host=FINNHUB, path="/api/v1/company-news").mock(return_value=httpx.Response(200, json=[]))
    respx_mock.get(host=FINNHUB, path="/api/v1/calendar/earnings").mock(
        return_value=httpx.Response(200, json={"earningsCalendar": []})
    )
    respx_mock.get(host=FINNHUB, path="/api/v1/stock/dividend").mock(
        return_value=httpx.Response(200, json=[])
    )
    respx_mock.get(host=FINNHUB, path="/api/v1/stock/metric").mock(return_value=httpx.Response(200, json={}))
    respx_mock.get(host=FINNHUB, path="/api/v1/stock/upgrade-downgrade").mock(
        return_value=httpx.Response(403)
    )
    async with httpx.AsyncClient() as http:
        settings = make_settings(commentary_section_enabled=True)
        aapl = (await collect(_storage(), settings, RUN_DATE, ["AAPL"], http=http))["AAPL"]

    assert aapl.quote is not None
    assert aapl.industry is None and aapl.fundamentals is None and aapl.commentary == []
    assert sorted(aapl.errors) == [
        "commentary: HTTP 403: not available on this plan",
        "filings: HTTP 404",
        "industry: HTTP 404",
    ]


async def test_collector_without_api_key_is_not_fatal() -> None:
    with respx.mock(assert_all_called=False) as router:
        _mock_sec(router)
        async with httpx.AsyncClient() as http:
            results = await collect(
                _storage(), make_settings(finnhub_api_key=None), RUN_DATE, ["AAPL"], http=http
            )
    assert "quote: FINNHUB_API_KEY not set" in results["AAPL"].errors
    assert len(results["AAPL"].filings) == 2


@pytest.mark.respx(assert_all_called=False)
async def test_commentary_is_not_collected_while_the_flag_is_off(respx_mock: respx.MockRouter) -> None:
    """Founder decision 2026-10-01: no commentary calls (and so no commentary tokens) with the flag off."""
    _mock_sec(respx_mock)
    _mock_v05(respx_mock)
    for path in ("/api/v1/quote", "/api/v1/company-news", "/api/v1/stock/dividend"):
        respx_mock.get(host=FINNHUB, path=path).mock(return_value=httpx.Response(200, json=[]))
    respx_mock.get(host=FINNHUB, path="/api/v1/calendar/earnings").mock(
        return_value=httpx.Response(200, json={"earningsCalendar": []})
    )
    async with httpx.AsyncClient() as http:
        aapl = (await collect(_storage(), make_settings(), RUN_DATE, ["AAPL"], http=http))["AAPL"]
    assert aapl.commentary == [] and not any(e.startswith("commentary:") for e in aapl.errors)
    assert not [c for c in respx_mock.calls if c.request.url.path.endswith("/upgrade-downgrade")]
    assert aapl.fundamentals is not None  # key figures are still collected


async def test_revenue_is_null_without_a_price_to_sales_ratio() -> None:
    from research.collect.finnhub import FinnhubClient
    from research.collect.http import RateLimiter

    with respx.mock() as router:
        router.get(host=FINNHUB, path="/api/v1/stock/metric").mock(
            return_value=httpx.Response(200, json={"metric": {"marketCapitalization": 1000.0, "peTTM": 12.0}})
        )
        async with httpx.AsyncClient() as http:
            client = FinnhubClient(http, "k", limiter=RateLimiter(0))
            figures = await client.fundamentals("XYZ", RUN_DATE)
    assert figures is not None and figures.revenue_ttm is None and figures.market_cap == 1_000_000_000


class FakeVendor:
    """Any vendor satisfying MarketDataProvider can replace Finnhub without touching the collector."""

    name = "fake"

    async def quote(self, symbol):
        return Quote(price=10.0, prev_close=9.0, change_pct=11.11, as_of="2026-09-15T20:00:00+00:00")

    async def company_news(self, symbol, start, end, *, published_after=None, limit=8):
        raise CollectorError("vendor outage")

    async def next_earnings(self, symbol, start, end):
        return None

    async def dividends(self, symbol, start, end):
        return [Dividend(ex_date="2026-09-20", amount=0.5)]

    async def fundamentals(self, symbol, as_of):
        return None

    async def commentary(self, symbol, start, end, *, limit=5):
        return []


async def test_collector_is_vendor_neutral() -> None:
    vendor: MarketDataProvider = FakeVendor()
    with respx.mock(assert_all_called=False) as router:
        _mock_sec(router)
        async with httpx.AsyncClient() as http:
            results = await collect(_storage(), make_settings(), RUN_DATE, ["AAPL"], http=http, market=vendor)
    aapl = results["AAPL"]
    assert aapl.quote.change_pct == 11.11
    assert aapl.dividends[0].amount == 0.5
    assert aapl.errors == ["news: vendor outage"]


async def test_default_provider_is_finnhub() -> None:
    async with httpx.AsyncClient() as http:
        assert build_provider(make_settings(), http).name == "finnhub"


class SlowVTIVendor(FakeVendor):
    async def quote(self, symbol):
        if symbol == "VTI":
            await asyncio.sleep(30)
        return await super().quote(symbol)


async def test_collect_deadline_marks_unfinished_symbols() -> None:
    storage = _storage()
    deadline = datetime.now(UTC) + timedelta(seconds=2)  # AAPL finishes in milliseconds; VTI would take 30s
    with respx.mock(assert_all_called=False) as router:
        _mock_sec(router)
        async with httpx.AsyncClient() as http:
            results = await collect(
                storage,
                make_settings(),
                RUN_DATE,
                ["AAPL", "VTI"],
                http=http,
                market=SlowVTIVendor(),
                deadline=deadline,
            )
    assert "collect: deadline" not in results["AAPL"].errors
    assert results["VTI"].errors == ["collect: deadline"]
    assert storage.get_raw_ticker_data(RUN_DATE)["VTI"].errors == ["collect: deadline"]


async def test_collect_after_deadline_collects_nothing() -> None:
    storage = _storage()
    past = datetime(2026, 9, 16, 4, 45, tzinfo=UTC)
    results = await collect(
        storage, make_settings(), RUN_DATE, ["AAPL"], market=FakeVendor(), deadline=past,
        clock=lambda: past + timedelta(minutes=1),
    )  # fmt: skip
    assert results["AAPL"].errors == ["collect: deadline"] and results["AAPL"].quote is None


class Sleeps:
    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)


NOW = datetime(2026, 9, 16, 8, 35, tzinfo=UTC)
QUOTE_URL = "https://finnhub.io/api/v1/quote"


async def _get(respx_mock: respx.MockRouter, responses: list[httpx.Response], **kw):
    respx_mock.get(QUOTE_URL).mock(side_effect=responses)
    sleeps = Sleeps()
    async with httpx.AsyncClient() as http:
        try:
            result = await get_json(
                http, QUOTE_URL, sleep=sleeps, clock=lambda: NOW, jitter=lambda a, b: 0.0, **kw
            )
        except CollectorError as exc:
            result = exc
    return result, sleeps.delays


async def test_429_honors_retry_after_seconds_then_succeeds(respx_mock: respx.MockRouter) -> None:
    result, delays = await _get(
        respx_mock, [httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json={"c": 1})]
    )
    assert result == {"c": 1} and delays == [7.0]


async def test_retry_after_http_date_and_cap(respx_mock: respx.MockRouter) -> None:
    in_12s = format_datetime(NOW + timedelta(seconds=12), usegmt=True)
    result, delays = await _get(
        respx_mock,
        [
            httpx.Response(503, headers={"Retry-After": in_12s}),
            httpx.Response(429, headers={"Retry-After": "3600"}),  # capped
            httpx.Response(200, json={}),
        ],
    )
    assert result == {} and delays == [12.0, MAX_RETRY_DELAY_SECONDS]


async def test_repeated_429_without_retry_after_backs_off_exponentially(respx_mock: respx.MockRouter) -> None:
    result, delays = await _get(respx_mock, [httpx.Response(429)] * 4, attempts=4, backoff=1.0)
    assert isinstance(result, CollectorError) and str(result) == "HTTP 429"
    assert delays == [1.0, 2.0, 4.0]  # several seconds in total, not ~1.5 s


async def test_retry_never_sleeps_past_the_stage_deadline(respx_mock: respx.MockRouter) -> None:
    token = stage_deadline.set(NOW + timedelta(seconds=5))
    try:
        result, delays = await _get(respx_mock, [httpx.Response(429, headers={"Retry-After": "20"})])
    finally:
        stage_deadline.reset(token)
    assert isinstance(result, CollectorError) and "stage deadline" in str(result)
    assert delays == []


def test_parse_retry_after_ignores_garbage() -> None:
    assert parse_retry_after(None, NOW) is None
    assert parse_retry_after("soon", NOW) is None
    assert parse_retry_after(format_datetime(NOW - timedelta(minutes=1), usegmt=True), NOW) == 0.0
    assert retry_delay(3, backoff=1.0, retry_after=None, jitter=lambda a, b: b) == 5.0
