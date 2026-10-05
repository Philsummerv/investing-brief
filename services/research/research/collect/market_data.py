"""Vendor-neutral market data interface. Collectors and agents depend only on this module."""

from __future__ import annotations

from datetime import date, datetime
from typing import Protocol

import httpx

from research.config import Settings
from research.models import Candle, CommentaryItem, Dividend, Earnings, Fundamentals, NewsItem, Quote


class MarketDataProvider(Protocol):
    """Quotes, company news, earnings dates and dividends for one symbol.

    Implementations raise `research.collect.http.CollectorError` for recoverable failures so the
    collector can record them per source.
    """

    name: str

    async def quote(self, symbol: str) -> Quote | None: ...

    async def company_news(
        self, symbol: str, start: date, end: date, *, published_after: datetime | None = None, limit: int = 8
    ) -> list[NewsItem]: ...

    async def next_earnings(self, symbol: str, start: date, end: date) -> Earnings | None: ...

    async def dividends(self, symbol: str, start: date, end: date) -> list[Dividend]: ...

    # PRD v0.5 (F9, FR12): key figures and third-party commentary, when the vendor plan provides them.
    async def fundamentals(self, symbol: str, as_of: date) -> Fundamentals | None: ...

    async def commentary(
        self, symbol: str, start: date, end: date, *, limit: int = 5
    ) -> list[CommentaryItem]: ...

    # PRD F27 (Story 3.11): daily bars, oldest first, for the price-history figures. Called only while
    # TECHNICALS_ENABLED is true.
    async def daily_candles(self, symbol: str, start: date, end: date) -> list[Candle]: ...


def build_provider(settings: Settings, http: httpx.AsyncClient) -> MarketDataProvider:
    """One provider per process run: its rate limiter is shared by collect and the macro index quotes."""
    if settings.market_data_provider == "finnhub":
        from research.collect.finnhub import FinnhubClient
        from research.collect.http import RateLimiter

        return FinnhubClient(
            http,
            settings.finnhub_api_key.get_secret_value() if settings.finnhub_api_key else None,
            limiter=RateLimiter(settings.finnhub_min_interval_seconds),
            attempts=settings.http_attempts,
        )
    if settings.market_data_provider == "stub":
        from research.collect.stub_provider import StubMarketDataProvider
        from research.testing import require_test_seams_allowed

        require_test_seams_allowed("MARKET_DATA_PROVIDER=stub")
        return StubMarketDataProvider()
    raise ValueError(f"Unknown MARKET_DATA_PROVIDER {settings.market_data_provider!r}")
