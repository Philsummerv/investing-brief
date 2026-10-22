"""Stage 3: one market overview per day (index moves, economic calendar, Fed, big headlines)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import httpx
from pydantic import BaseModel, ValidationError

from research.agents.claude_client import LLMClient, LLMError, LLMRequest, output_schema, web_search_tool
from research.agents.digest_utils import clean_event_date, clean_sources, dumps, remap_ids
from research.collect.http import CollectorError, stage_deadline
from research.collect.market_data import MarketDataProvider, build_provider
from research.config import INDEX_PROXIES, Settings
from research.db import Storage
from research.models import CalendarEntry, IndexMove, MarketDigest, Quote, SharedItem, Source, Theme
from research.policy import ADVICE_POLICY_FORMAT_ONLY, EVENT_DATE_RULES

log = logging.getLogger(__name__)

RESEARCH_SYSTEM = f"""\
You are the markets editor for investingbrief.ai, an educational morning news service for US retail \
investors. Each request gives you a date and the latest index ETF quotes we collected.

Build a short pre-market picture for that date:
- How US stock index futures are trading this morning, if reported.
- Economic releases scheduled for today with their times in ET (for example CPI, jobs report, \
retail sales, jobless claims), and any Federal Reserve meetings, minutes, or scheduled speeches.
- The two to four biggest overnight or pre-market stories that affect the broad market (not single \
stocks unless they move the whole market).
- Up to six macro and policy items since the previous session that companies may be affected by: economic \
data, Federal Reserve decisions and statements, and federal or government policy (for example tariffs, \
regulation, spending, or tax changes). Ticker analysts may later attach these to holdings with a stated \
link, so describe each one factually and never say how any stock will react.

Use web search, preferring official sources (federalreserve.gov, bls.gov, bea.gov) for the calendar \
and established newswires for headlines. Stop once you have enough. Keep facts and interpretation \
separate, never state a forecast as fact, and never recommend any action.

Output plain-text notes with the exact source URL for each claim:
HEADLINE, SUMMARY (2-4 sentences), INDICES (name and % change), CALENDAR (time ET and event), THEMES, \
MACRO_ITEMS (each with its category, macro or policy, and the date the source says it happened or was \
announced, or "date not stated"; never guess).

Content policy:
{ADVICE_POLICY_FORMAT_ONLY}
"""

STRUCTURE_SYSTEM = f"""\
You convert market research notes into investingbrief.ai's market digest JSON. The response format is \
enforced by a schema; fill it faithfully.

Rules:
- Use only facts in the notes. Do not add claims.
- `headline`: one neutral line. `summary`: 2-4 plain sentences.
- Index numbers are filled in by code from collected quotes; do not restate percentages that are not \
in the provided quotes or cited notes.
- `calendar`: today's scheduled events with `time` like "08:30 ET" (or "" if unknown).
- `themes`: at most 4, each citing at least one source id.
- `macro_items`: at most 6 economy, Fed, and government-policy items from the notes, each with a neutral \
`headline`, a 1-2 sentence factual `summary`, `category` "macro" or "policy", `published_at` (null; code \
fills it), `event_date` (below), and at least one source id. Never predict how any stock will react. Empty list if there are none.
- `event_date` on macro items: when the source says it happened or was announced, from the notes only, or null. \
{EVENT_DATE_RULES}
- `sources`: every cited URL, numbered from 0. Only URLs that appear in the notes. Never invent a URL.
- No recommendations, price targets, or predictions stated as fact.
"""


class MarketNarrative(BaseModel):
    """What the model may write. `indices` are code-owned: only collected quotes (MACRO-001)."""

    headline: str
    summary: str
    calendar: list[CalendarEntry]
    themes: list[Theme]
    sources: list[Source]
    macro_items: list[SharedItem] = []


# Story 4.15 (QA L2): an index quote older than this is left out of the market line (Friday's close still counts on
# the Tuesday after a holiday Monday).
MAX_INDEX_QUOTE_AGE = timedelta(days=4)


def _usable(q: Quote, now: datetime) -> bool:
    """A quote whose move is known (Finnhub sent a change or a previous close) and that is not stale."""
    if not q.prev_close and q.change is None:
        return False
    try:
        as_of = datetime.fromisoformat(q.as_of)
    except ValueError:
        return True  # no timestamp: nothing to check
    return now - as_of <= MAX_INDEX_QUOTE_AGE


async def index_quotes(
    settings: Settings,
    http: httpx.AsyncClient | None = None,
    market: MarketDataProvider | None = None,
    now: datetime | None = None,
) -> list[IndexMove]:
    now = now or datetime.now(UTC)
    owns = http is None
    http = http or httpx.AsyncClient(timeout=settings.http_timeout_seconds)
    try:
        market = market or build_provider(settings, http)

        async def one(symbol: str, name: str) -> IndexMove | None:
            try:
                q = await market.quote(symbol)
            except CollectorError as exc:
                log.warning("macro: %s quote failed: %s", symbol, exc)
                return None
            if q and not _usable(q, now):
                log.warning("macro: %s quote left out (move unknown or stale, as of %r)", symbol, q.as_of)
                return None
            return IndexMove(name=name, change_pct=q.change_pct) if q else None

        moves = await asyncio.gather(*(one(s, n) for s, n in INDEX_PROXIES.items()))
        return [m for m in moves if m]
    finally:
        if owns:
            await http.aclose()


def fallback_market_digest(indices: list[IndexMove]) -> MarketDigest:
    if indices:
        moves = ", ".join(f"{m.name} {m.change_pct:+.1f}%" for m in indices)
        summary = f"Latest session moves for major index funds: {moves}."
    else:
        summary = "A market overview is not available this morning."
    return MarketDigest(
        headline="Market overview", summary=summary, indices=indices, calendar=[], themes=[], sources=[]
    )


def finalize_market_digest(
    digest: MarketDigest, known_urls: set[str], settings: Settings, run_date: date
) -> MarketDigest:
    sources, remap = clean_sources(
        digest.sources, known_urls=known_urls, allowed_domains=settings.source_domains
    )
    themes = [
        t.model_copy(update={"source_ids": ids})
        for t in digest.themes
        if (ids := remap_ids(t.source_ids, remap))
    ]
    # Shared macro/policy items for the ticker analysts (FR16): uncited ones are dropped; "sector" isn't allowed here.
    # No importance on macro items: an economy-level rating must not anchor the per-company one (QA NIT).
    macro_items = [
        item.model_copy(
            update={
                "source_ids": ids,
                "category": "policy" if item.category == "policy" else "macro",
                "importance": None,
                "published_at": None,  # never model-written (QA L4); no collected data dates these
                "event_date": clean_event_date(item.event_date, run_date),  # Story 4.13
            }
        )
        for item in digest.macro_items
        if (ids := remap_ids(item.source_ids, remap))
    ]
    return digest.model_copy(update={"sources": sources, "themes": themes, "macro_items": macro_items})


async def run_macro(
    storage: Storage,
    llm: LLMClient,
    settings: Settings,
    run_date: date,
    *,
    force: bool = False,
    http: httpx.AsyncClient | None = None,
    market: MarketDataProvider | None = None,
    deadline: datetime | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    dispatch_margin_minutes: float | None = None,
) -> MarketDigest:
    """Same deadline rule as the analysts: no model call after deadline - margin, cancel at the deadline,
    and fall back to the index-quote digest. The pipeline passes macro's soft deadline (DEADLINE_MACRO_ET) with no
    margin; the default margin is BATCH_FALLBACK_MARGIN_MINUTES. Macro is always synchronous (one call pair a day):
    an attempt is cut off after MACRO_ATTEMPT_TIMEOUT_MINUTES and retried once if MACRO_MIN_RETRY_MINUTES remain."""
    existing = storage.get_market_digest(run_date)
    if existing and existing.model and existing.model != "fallback" and not force:
        return existing.digest

    deadline_token = stage_deadline.set(deadline)
    try:
        indices = await index_quotes(settings, http, market, now=clock())
    finally:
        stage_deadline.reset(deadline_token)
    if deadline is not None:
        margin = (
            settings.batch_fallback_margin_minutes
            if dispatch_margin_minutes is None
            else dispatch_margin_minutes
        )
        cutoff = deadline - timedelta(minutes=margin)
        if clock() >= cutoff:
            log.warning("macro: past dispatch cutoff %s; using fallback digest", cutoff)
            digest = fallback_market_digest(indices)
            storage.upsert_market_digest(run_date, digest, model="fallback")
            return digest
        digest, model = await _macro_before(deadline, llm, settings, run_date, indices, clock)
    else:
        digest, model = await _macro_with_model(llm, settings, run_date, indices)
    storage.upsert_market_digest(run_date, digest, model=model)
    return digest


async def _macro_before(
    deadline: datetime,
    llm: LLMClient,
    settings: Settings,
    run_date: date,
    indices: list[IndexMove],
    clock: Callable[[], datetime],
) -> tuple[MarketDigest, str]:
    attempt_limit = settings.macro_attempt_timeout_minutes * 60
    for attempt in (1, 2):
        remaining = (deadline - clock()).total_seconds()
        try:
            return await asyncio.wait_for(
                _macro_with_model(llm, settings, run_date, indices),
                timeout=max(0.0, min(remaining, attempt_limit)),
            )
        except TimeoutError:
            left = (deadline - clock()).total_seconds()
            if attempt == 1 and left >= settings.macro_min_retry_minutes * 60:
                log.warning("macro: attempt 1 cut off after %.0f min; retrying once (%.0f min left)",
                            min(remaining, attempt_limit) / 60, left / 60)  # fmt: skip
                continue
            break
    log.warning("macro: no result by deadline %s; using fallback digest", deadline)
    return fallback_market_digest(indices), "fallback"


async def _macro_with_model(
    llm: LLMClient, settings: Settings, run_date: date, indices: list[IndexMove]
) -> tuple[MarketDigest, str]:
    quotes = [m.model_dump() for m in indices]
    try:
        research = await llm.complete(
            LLMRequest(
                model=settings.model_macro,
                system=RESEARCH_SYSTEM,
                user=f"Date: {run_date.isoformat()} ({run_date.strftime('%A')})\n\nIndex ETF quotes:\n{dumps(quotes)}",
                max_tokens=settings.max_tokens_research,
                effort=settings.effort_research,
                tools=[web_search_tool(settings.macro_search_uses, settings.search_domains)],
            ),
            tag="macro:research",
        )
        structured = await llm.complete(
            LLMRequest(
                model=settings.model_macro,
                system=STRUCTURE_SYSTEM,
                user=(
                    f"Date: {run_date.isoformat()}\n\n<index_quotes>\n{dumps(quotes)}\n</index_quotes>\n\n"
                    f"<research_notes>\n{research.text}\n</research_notes>\n\n"
                    "<urls_seen_during_research>\n"
                    + "\n".join(research.source_urls)
                    + "\n</urls_seen_during_research>"
                ),
                max_tokens=settings.max_tokens_structure,
                effort=settings.effort_structure,
                output_schema=output_schema(MarketNarrative),
            ),
            tag="macro:structure",
        )
        narrative = structured.parse(MarketNarrative)
        digest = finalize_market_digest(
            MarketDigest(indices=indices, **narrative.model_dump()),
            set(research.source_urls),
            settings,
            run_date,
        )
        model: str = structured.model
    except (LLMError, ValidationError) as exc:
        log.error("macro failed, using fallback digest: %s", exc)
        digest, model = fallback_market_digest(indices), "fallback"
    return digest, model
