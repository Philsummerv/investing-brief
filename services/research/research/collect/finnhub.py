"""Finnhub implementation of MarketDataProvider.

Finnhub's free and personal plans do not allow redistribution; production use needs a commercial
license or another vendor behind the same protocol.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import httpx

from research.collect.http import CollectorError, RateLimiter, get_json
from research.models import Dividend, Earnings, NewsItem, Quote

FINNHUB_BASE = "https://finnhub.io/api/v1"

_EARNINGS_TIME = {"bmo": "bmo", "amc": "amc"}


def _iso_from_unix(ts: Any) -> str:
    try:
        return datetime.fromtimestamp(int(ts), tz=UTC).isoformat()
    except (TypeError, ValueError, OSError):
        return ""


class FinnhubClient:
    name = "finnhub"

    def __init__(
        self,
        http: httpx.AsyncClient,
        api_key: str | None,
        *,
        limiter: RateLimiter,
        attempts: int = 3,
        backoff: float = 0.5,
    ) -> None:
        self._http = http
        self._api_key = api_key
        self._limiter = limiter
        self._attempts = attempts
        self._backoff = backoff

    async def _get(self, path: str, params: dict[str, Any]) -> Any:
        if not self._api_key:
            raise CollectorError("FINNHUB_API_KEY not set")
        return await get_json(
            self._http,
            f"{FINNHUB_BASE}{path}",
            params=params,
            headers={"X-Finnhub-Token": self._api_key},
            attempts=self._attempts,
            backoff=self._backoff,
            limiter=self._limiter,
        )

    async def quote(self, symbol: str) -> Quote | None:
        data = await self._get("/quote", {"symbol": symbol})
        if not isinstance(data, dict) or not data.get("c"):
            return None
        price = float(data["c"])
        prev_close = float(data.get("pc") or 0)
        change_pct = data.get("dp")
        if change_pct is None:
            change_pct = (price - prev_close) / prev_close * 100 if prev_close else 0.0
        return Quote(
            price=price,
            prev_close=prev_close,
            change_pct=round(float(change_pct), 2),
            as_of=_iso_from_unix(data.get("t")),
        )

    async def company_news(
        self, symbol: str, start: date, end: date, *, published_after: datetime | None = None, limit: int = 8
    ) -> list[NewsItem]:
        data = await self._get(
            "/company-news", {"symbol": symbol, "from": start.isoformat(), "to": end.isoformat()}
        )
        if not isinstance(data, list):
            raise CollectorError("unexpected company-news payload")
        cutoff = published_after.timestamp() if published_after else None
        seen: set[str] = set()
        rows = sorted(data, key=lambda r: r.get("datetime") or 0, reverse=True)
        out: list[NewsItem] = []
        for row in rows:
            headline = (row.get("headline") or "").strip()
            key = headline.lower()
            if not headline or key in seen:
                continue
            if cutoff is not None and (row.get("datetime") or 0) < cutoff:
                continue
            seen.add(key)
            out.append(
                NewsItem(
                    headline=headline,
                    summary=(row.get("summary") or "").strip()[:600],
                    source=row.get("source") or "",
                    url=row.get("url") or "",
                    published_at=_iso_from_unix(row.get("datetime")),
                )
            )
            if len(out) >= limit:
                break
        return out

    async def next_earnings(self, symbol: str, start: date, end: date) -> Earnings | None:
        data = await self._get(
            "/calendar/earnings", {"symbol": symbol, "from": start.isoformat(), "to": end.isoformat()}
        )
        rows = (data or {}).get("earningsCalendar") or []
        upcoming = sorted((r for r in rows if r.get("date")), key=lambda r: r["date"])
        if not upcoming:
            return None
        row = upcoming[0]
        estimate = row.get("epsEstimate")
        return Earnings(
            date=row["date"],
            eps_estimate=float(estimate) if estimate is not None else None,
            time=_EARNINGS_TIME.get((row.get("hour") or "").lower(), "unknown"),  # type: ignore[arg-type]
        )

    async def dividends(self, symbol: str, start: date, end: date) -> list[Dividend]:
        data = await self._get(
            "/stock/dividend", {"symbol": symbol, "from": start.isoformat(), "to": end.isoformat()}
        )
        if not isinstance(data, list):
            raise CollectorError("unexpected dividend payload")
        out = [
            Dividend(ex_date=row["date"], amount=float(row.get("amount") or 0))
            for row in data
            if row.get("date")
        ]
        return sorted(out, key=lambda d: d.ex_date)
