"""Deterministic MarketDataProvider with no network (MARKET_DATA_PROVIDER=stub).

Used by the CI integration job and local dry runs. Story 6.3 may extend it with a fixture directory.
AAPL gets a 2.3% move and one news story (so the analyst runs); every other symbol is flat and quiet, except
that `RATED` (a dedicated symbol, unused by the CI loop) has one analyst rating change. Every symbol gets key figures.
"""

from __future__ import annotations

from datetime import date, datetime, time

from research.calendar_utils import MARKET_TZ
from research.models import CommentaryItem, Dividend, Earnings, Fundamentals, NewsItem, Quote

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
        return Quote(price=price, prev_close=prev_close, change_pct=change_pct, as_of="")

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
