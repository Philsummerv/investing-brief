"""Finnhub implementation of MarketDataProvider.

Finnhub's free and personal plans do not allow redistribution; production use needs a commercial
license or another vendor behind the same protocol.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

import httpx

from research.collect.http import CollectorError, RateLimiter, get_json
from research.models import Candle, CommentaryItem, Dividend, Earnings, Fundamentals, NewsItem, Quote

FINNHUB_BASE = "https://finnhub.io/api/v1"

_EARNINGS_TIME = {"bmo": "bmo", "amc": "amc"}


_ACTION_WORDS = {"up": "upgraded", "down": "downgraded", "init": "started coverage of", "main": "maintained",
                 "reit": "reiterated"}  # fmt: skip


def _number(metric: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        value = metric.get(key)
        if isinstance(value, int | float) and not isinstance(value, bool):
            return float(value)
    return None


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
        backoff: float = 1.0,
    ) -> None:
        self._http = http
        self._api_key = api_key
        self._limiter = limiter
        self._attempts = attempts
        self._backoff = backoff

    async def _get(self, path: str, params: dict[str, Any]) -> Any:
        if not self._api_key:
            raise CollectorError("FINNHUB_API_KEY not set")
        try:
            return await self._fetch(path, params)
        except CollectorError as exc:
            if str(exc) in ("HTTP 401", "HTTP 403"):
                raise CollectorError(f"{exc}: not available on this plan") from exc
            raise

    async def _fetch(self, path: str, params: dict[str, Any]) -> Any:
        assert self._api_key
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
        change = data.get("d")
        if change is None and prev_close:
            change = price - prev_close
        return Quote(
            price=price,
            prev_close=prev_close,
            change_pct=round(float(change_pct), 2),
            as_of=_iso_from_unix(data.get("t")),
            change=round(float(change), 2) if change is not None else None,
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

    async def fundamentals(self, symbol: str, as_of: date) -> Fundamentals | None:
        """Key figures from /stock/metric (Finnhub "basic financials").

        Finnhub reports `marketCapitalization` in millions of USD. The metric block has no revenue total, only
        ratios such as `psTTM` (price-to-sales, trailing 12 months) and `revenuePerShareTTM`, so revenue is derived
        as market cap / P/S (both from the same response). With either missing, `revenue_ttm` is null and the page
        says "not available"."""
        data = await self._get("/stock/metric", {"symbol": symbol, "metric": "all"})
        metric = (data or {}).get("metric") if isinstance(data, dict) else None
        if not isinstance(metric, dict) or not metric:
            return None
        cap = _number(metric, "marketCapitalization")  # millions of USD
        price_to_sales = _number(metric, "psTTM")
        revenue = cap / price_to_sales * 1_000_000 if cap and price_to_sales and price_to_sales > 0 else None
        avg_volume = _number(metric, "10DayAverageTradingVolume")  # millions of shares
        figures = Fundamentals(
            pe_ratio=_number(metric, "peTTM", "peBasicExclExtraTTM", "peNormalizedAnnual"),
            eps_ttm=_number(metric, "epsTTM", "epsBasicExclExtraItemsTTM", "epsInclExtraItemsTTM"),
            revenue_ttm=round(revenue, -6) if revenue is not None else None,
            market_cap=cap * 1_000_000 if cap is not None else None,
            # PRD F27. Finnhub field names from its basic-financials response; percent fields are already percents.
            high_52w=_number(metric, "52WeekHigh"),
            low_52w=_number(metric, "52WeekLow"),
            beta=_number(metric, "beta"),
            dividend_yield_pct=_number(metric, "dividendYieldIndicatedAnnual", "currentDividendYieldTTM"),
            net_margin_pct=_number(metric, "netProfitMarginTTM"),
            revenue_growth_pct=_number(metric, "revenueGrowthTTMYoy"),
            eps_growth_pct=_number(metric, "epsGrowthTTMYoy"),
            debt_to_equity=_number(metric, "totalDebt/totalEquityQuarterly", "totalDebt/totalEquityAnnual"),
            forward_pe=_number(metric, "forwardPE"),
            avg_volume_10d=avg_volume * 1_000_000 if avg_volume is not None else None,
            currency="USD",
            as_of=as_of.isoformat(),
            source="finnhub",
            url="",
        )
        if all(
            v is None for v in (figures.pe_ratio, figures.eps_ttm, figures.revenue_ttm, figures.market_cap)
        ):
            return None
        return figures

    async def commentary(
        self, symbol: str, start: date, end: date, *, limit: int = 5
    ) -> list[CommentaryItem]:
        """Analyst rating changes from /stock/upgrade-downgrade (may need a paid plan). Finnhub gives no article
        URL, so `url` is empty: the analyst must find a citable source or drop the item."""
        data = await self._get(
            "/stock/upgrade-downgrade", {"symbol": symbol, "from": start.isoformat(), "to": end.isoformat()}
        )
        if not isinstance(data, list):
            raise CollectorError("unexpected upgrade-downgrade payload")
        out: list[CommentaryItem] = []
        for row in sorted(data, key=lambda r: r.get("gradeTime") or 0, reverse=True):
            firm = (row.get("company") or "").strip()
            to_grade = (row.get("toGrade") or "").strip()
            if not firm or not to_grade:
                continue
            action = _ACTION_WORDS.get((row.get("action") or "").lower(), "rated")
            from_grade = (row.get("fromGrade") or "").strip()
            summary = f"{firm} {action} {symbol} with a rating of {to_grade}"
            summary += f" (previously {from_grade})." if from_grade and from_grade != to_grade else "."
            out.append(
                CommentaryItem(
                    kind="analyst_rating",
                    headline=f"{firm} {action} {symbol}: {to_grade}",
                    summary=summary,
                    source=firm,
                    url="",
                    published_at=_iso_from_unix(row.get("gradeTime")),
                )
            )
            if len(out) >= limit:
                break
        return out

    async def daily_candles(self, symbol: str, start: date, end: date) -> list[Candle]:
        """Daily bars from /stock/candle. Not on Finnhub's free plan (it answers 403), which the collector records as
        a `technicals:` error; that's why TECHNICALS_ENABLED defaults to false (PRD F27)."""
        start_ts = int(datetime.combine(start, datetime.min.time(), tzinfo=UTC).timestamp())
        end_ts = int(datetime.combine(end, datetime.max.time(), tzinfo=UTC).timestamp())
        data = await self._get(
            "/stock/candle", {"symbol": symbol, "resolution": "D", "from": start_ts, "to": end_ts}
        )
        if not isinstance(data, dict):
            raise CollectorError("unexpected candle payload")
        if data.get("s") == "no_data":
            return []
        closes, volumes, times = data.get("c") or [], data.get("v") or [], data.get("t") or []
        out: list[Candle] = []
        for i, (close, ts) in enumerate(zip(closes, times, strict=False)):
            day = _iso_from_unix(ts)[:10]
            if close is None or not day:
                continue
            volume = volumes[i] if i < len(volumes) else None
            out.append(
                Candle(date=day, close=float(close), volume=float(volume) if volume is not None else None)
            )
        return out
