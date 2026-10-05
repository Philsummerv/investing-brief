"""Deterministic MarketDataProvider with no network (MARKET_DATA_PROVIDER=stub).

Used by the CI integration job and local dry runs. Story 6.3 may extend it with a fixture directory.
AAPL gets a 2.3% move and one news story (so the analyst runs); every other symbol is flat and quiet, except
that `RATED` (a dedicated symbol, unused by the CI loop) has one analyst rating change. Every symbol gets key figures.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from research.calendar_utils import MARKET_TZ
from research.models import Candle, CommentaryItem, Dividend, Earnings, Fundamentals, NewsItem, Quote

NEWSWORTHY = frozenset({"AAPL"})
RATED = frozenset({"RATED"})


def _price(symbol: str) -> float:
    return float(50 + sum(ord(c) for c in symbol) % 450)


class StubMarketDataProvider:
    name = "stub"

    async def quote(self, symbol: str) -> Quote | None:
        price = _price(symbol)
        change_pct = 2.3 if symbol in NEWSWORTHY else 0.1
        prev_close = round(price / (1 + change_pct / 100), 2)
        return Quote(
            price=price,
            prev_close=prev_close,
            change_pct=change_pct,
            as_of="",
            change=round(price - prev_close, 2),
        )

    async def company_news(
        self, symbol: str, start: date, end: date, *, published_after: datetime | None = None, limit: int = 8
    ) -> list[NewsItem]:
        if symbol not in NEWSWORTHY:
            return []
        published = datetime.combine(end, time(6, 0), tzinfo=MARKET_TZ)
        return [
            NewsItem(
                headline=f"{symbol} announces a product update",
                summary="The company described an update to its product line.",
                source="Reuters",
                url=f"https://www.reuters.com/technology/{symbol.lower()}-stub-news/",
                published_at=published.isoformat(),
            )
        ][:limit]

    async def next_earnings(self, symbol: str, start: date, end: date) -> Earnings | None:
        return None

    async def dividends(self, symbol: str, start: date, end: date) -> list[Dividend]:
        return []

    async def fundamentals(self, symbol: str, as_of: date) -> Fundamentals | None:
        price = _price(symbol)
        return Fundamentals(
            pe_ratio=round(price / 10, 1),
            eps_ttm=10.0,
            revenue_ttm=price * 1_000_000_000,
            market_cap=price * 10_000_000_000,
            high_52w=round(price * 1.2, 2),
            low_52w=round(price * 0.8, 2),
            beta=1.1,
            dividend_yield_pct=None,
            net_margin_pct=20.0,
            revenue_growth_pct=5.0,
            eps_growth_pct=8.0,
            debt_to_equity=0.9,
            forward_pe=None,
            avg_volume_10d=10_000_000.0,
            as_of=as_of.isoformat(),
            source="stub",
        )

    async def commentary(
        self, symbol: str, start: date, end: date, *, limit: int = 5
    ) -> list[CommentaryItem]:
        if symbol not in RATED:
            return []
        published = datetime.combine(end, time(6, 0), tzinfo=MARKET_TZ)
        return [
            CommentaryItem(
                kind="analyst_rating",
                headline=f"Example Securities upgraded {symbol}: Buy",
                summary=f"Example Securities upgraded {symbol} with a rating of Buy (previously Hold).",
                source="Example Securities",
                published_at=published.isoformat(),
            )
        ][:limit]

    async def daily_candles(self, symbol: str, start: date, end: date) -> list[Candle]:
        """A gentle deterministic zig-zag around the stub price, one bar per weekday."""
        base = _price(symbol)
        out: list[Candle] = []
        day = start
        n = 0
        while day <= end:
            if day.weekday() < 5:
                out.append(Candle(date=day.isoformat(), close=round(base * (1 + 0.01 * ((n % 7) - 3)), 2),
                                  volume=1_000_000.0 + 10_000 * (n % 5)))  # fmt: skip
                n += 1
            day += timedelta(days=1)
        return out
