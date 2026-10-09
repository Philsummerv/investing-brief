"""Stage 1: collect raw data for every unique symbol across holdings and watchlists."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from datetime import UTC, date, datetime, time, timedelta

import httpx

from research.calendar_utils import collection_window_start, previous_trading_day
from research.collect.edgar import EdgarClient, sec_fixtures_dir
from research.collect.http import CollectorError, stage_deadline
from research.collect.market_data import MarketDataProvider, build_provider
from research.config import Settings
from research.db import Storage
from research.models import RawTickerData, Security, Technicals
from research.technicals import technicals_from_candles

log = logging.getLogger(__name__)

FUND_TYPES = frozenset({"etf", "mutual_fund"})


def unique_symbols(storage: Storage, user_ids: Sequence[str]) -> list[str]:
    symbols = {h.symbol.upper() for h in storage.list_holdings(user_ids)}
    symbols |= {w.symbol.upper() for w in storage.list_watchlist(user_ids)}
    return sorted(symbols)


async def _capture[T](label: str, errors: list[str], coro: Awaitable[T], default: T) -> T:
    try:
        return await coro
    except CollectorError as exc:
        errors.append(f"{label}: {exc}")
    except Exception as exc:  # a single source must never sink the symbol
        log.exception("%s collector crashed", label)
        errors.append(f"{label}: {exc.__class__.__name__}")
    return default


async def collect_symbol(
    symbol: str,
    security: Security | None,
    run_date: date,
    *,
    market: MarketDataProvider,
    edgar: EdgarClient,
    max_news: int = 8,
    max_commentary: int = 5,
    commentary_enabled: bool = False,
    technicals_enabled: bool = False,
    window_start: time = time(3, 30),
) -> RawTickerData:
    errors: list[str] = []
    since = collection_window_start(run_date, window_start)
    news_start = previous_trading_day(run_date)
    sec_type = security.type if security else "stock"

    async def filings():
        cik = await edgar.cik_for(symbol, security.cik if security else None)
        if cik is None:
            if sec_type in FUND_TYPES:
                return []
            raise CollectorError("CIK not found")
        return await edgar.recent_filings(cik, since)

    async def industry():
        cik = await edgar.cik_for(symbol, security.cik if security else None)
        if cik is None:
            return (
                None  # ETFs and funds usually have no CIK; a missing stock CIK is already a `filings:` error
            )
        return await edgar.industry(cik)

    async def nothing(value):
        return value

    async def technicals() -> Technicals | None:
        # ~300 calendar days covers the 200 sessions the 200-day average needs.
        candles = await market.daily_candles(symbol, run_date - timedelta(days=300), run_date)
        return technicals_from_candles(candles, source=market.name)

    is_fund = sec_type == "mutual_fund"  # funds get no key figures or commentary (D9: price line only)
    # Commentary is only collected while COMMENTARY_SECTION_ENABLED is true (founder decision 2026-10-01).
    skip_commentary = is_fund or not commentary_enabled
    skip_technicals = is_fund or not technicals_enabled
    quote, news, filing_list, earnings, dividends, sic, figures, comments, tech = await asyncio.gather(
        _capture("quote", errors, market.quote(symbol), None),
        _capture(
            "news",
            errors,
            market.company_news(symbol, news_start, run_date, published_after=since, limit=max_news),
            [],
        ),
        _capture("filings", errors, filings(), []),
        _capture(
            "earnings", errors, market.next_earnings(symbol, run_date, run_date + timedelta(days=14)), None
        ),
        _capture(
            "dividends",
            errors,
            market.dividends(symbol, run_date - timedelta(days=7), run_date + timedelta(days=30)),
            [],
        ),
        _capture("industry", errors, industry(), None),
        _capture(
            "fundamentals", errors, nothing(None) if is_fund else market.fundamentals(symbol, run_date), None
        ),
        _capture(
            "commentary",
            errors,
            nothing([])
            if skip_commentary
            else market.commentary(symbol, news_start, run_date, limit=max_commentary),
            [],
        ),
        # PRD F27: daily candles only while TECHNICALS_ENABLED is true (not on Finnhub's free plan).
        _capture("technicals", errors, nothing(None) if skip_technicals else technicals(), None),
    )
    return RawTickerData(
        symbol=symbol,
        name=security.name if security else symbol,
        type=sec_type,
        quote=quote,
        news=news,
        filings=filing_list,
        earnings=earnings,
        dividends=dividends,
        industry=sic,
        fundamentals=figures,
        commentary=comments,
        technicals=tech,
        errors=errors,
    )


async def collect(
    storage: Storage,
    settings: Settings,
    run_date: date,
    symbols: Sequence[str],
    *,
    http: httpx.AsyncClient | None = None,
    market: MarketDataProvider | None = None,
    deadline: datetime | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> dict[str, RawTickerData]:
    """At `deadline`, unfinished symbols are canceled and stored with errors ["collect: deadline"]."""
    owns_http = http is None
    http = http or httpx.AsyncClient(timeout=settings.http_timeout_seconds, follow_redirects=True)
    deadline_token = stage_deadline.set(deadline)
    try:
        market = market or build_provider(settings, http)
        edgar = EdgarClient(
            http,
            settings.sec_user_agent,
            min_interval=settings.sec_min_interval_seconds,
            attempts=settings.http_attempts,
            fixtures_dir=sec_fixtures_dir(settings),
        )
        securities = storage.get_securities(symbols)
        sem = asyncio.Semaphore(settings.collector_concurrency)

        async def one(symbol: str) -> RawTickerData:
            async with sem:
                data = await collect_symbol(
                    symbol,
                    securities.get(symbol),
                    run_date,
                    market=market,
                    edgar=edgar,
                    max_news=settings.max_news_per_symbol,
                    max_commentary=settings.max_commentary_per_symbol,
                    commentary_enabled=settings.commentary_section_enabled,
                    technicals_enabled=settings.technicals_enabled,
                    window_start=settings.collect_start_et,
                )
            storage.upsert_raw_ticker_data(run_date, data)
            if data.errors:
                log.warning("collect %s partial: %s", symbol, "; ".join(data.errors))
            return data

        tasks = {asyncio.create_task(one(s)): s for s in symbols}
        timeout = None if deadline is None else max(0.0, (deadline - clock()).total_seconds())
        done, pending = await asyncio.wait(tasks, timeout=timeout) if tasks else (set(), set())
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        results = {r.symbol: r for r in (t.result() for t in done if not t.cancelled() and not t.exception())}
        for task in done:
            if not task.cancelled() and task.exception():
                log.error("collect %s crashed: %r", tasks[task], task.exception())
        for symbol in symbols:
            if symbol not in results:
                security = securities.get(symbol)
                data = RawTickerData(
                    symbol=symbol,
                    name=security.name if security else symbol,
                    type=security.type if security else "stock",
                    errors=["collect: deadline" if deadline is not None else "collect: failed"],
                )
                storage.upsert_raw_ticker_data(run_date, data)
                results[symbol] = data
        if pending:
            log.warning("collect: deadline %s reached; %d symbols not collected", deadline, len(pending))
        return results
    finally:
        stage_deadline.reset(deadline_token)
        if owns_http:
            await http.aclose()
