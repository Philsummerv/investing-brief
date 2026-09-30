"""Stage 2: one analyst per ticker turns raw data into a shared, cited digest.

Two calls per ticker with news: a web-search research pass, then a structured-output pass. Web search
results carry citations, and citations can't be combined with structured outputs in one request.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from pydantic import ValidationError

from research.agents.claude_client import LLMClient, LLMError, LLMRequest, output_schema, web_search_tool
from research.agents.digest_utils import (
    LIMITED_MODEL_TAG,
    UNAVAILABLE_MODEL_TAG,
    clean_sources,
    degraded_tag,
    dumps,
    is_degraded,
    remap_ids,
)
from research.config import Settings
from research.db import Storage
from research.models import Development, Holding, RawTickerData, Source, TickerDigest, UpcomingEvent
from research.ops.budget import BudgetGate
from research.policy import (
    ADVICE_POLICY_FORMAT_ONLY,
    COVERAGE_UNAVAILABLE_HEADLINE,
    LIMITED_COVERAGE_PREFIX,
    WHY_UNAVAILABLE_FILING,
    WHY_UNAVAILABLE_NEWS,
)

log = logging.getLogger(__name__)

DegradedCause = Literal["error", "budget", "deadline"]
# Collector sources whose failure means we can't tell a quiet day from a missed one.
COVERAGE_SOURCES = ("news:", "filings:", "collect:")

RESEARCH_SYSTEM = f"""\
You are an equity research analyst for Investing Brief, an educational news service for US retail \
investors. Each request gives you one security and the raw data our collectors gathered since the \
previous trading session: a quote, vendor news, SEC filings, the next earnings date, and dividends.

Your job is to work out what actually changed for this security and why it may matter to a long-term \
holder.

How to work:
- Start from the raw data. Use web search only to confirm, clarify, or add context to items in it \
(for example, the substance of an 8-K, or why the stock moved), or to check for a major development \
the vendor feed missed. Stop searching once the picture is clear.
- Prefer primary sources (SEC filings, company press releases) and established newswires.
- Separate facts from interpretation. Never present a forecast as fact.
- Ignore stale stories (older than the previous trading session) unless they explain today's news.
- Do not speculate about price direction and do not give price targets or recommendations.

Output plain-text research notes, not JSON:
1. PRICE: one line on the latest move and its likely cause if reported.
2. DEVELOPMENTS: for each distinct development, the facts, why it may matter, a category \
(earnings, filing, news, analyst, dividend, macro, other), and the exact source URL(s).
3. UPCOMING: dated events (earnings, ex-dividend, shareholder votes) with dates as YYYY-MM-DD.
4. MATERIALITY: a 0-5 score with a one-line justification, using this rubric:
   0 nothing notable; 1 minor or routine (small insider sale, routine filing); 2 worth knowing \
(modest news, move of 2-4% on reported news); 3 meaningful (earnings release, guidance update, \
executive departure, notable analyst action); 4 major (guidance cut, large acquisition, regulatory \
action, move over 8% on news); 5 thesis-level (merger agreement, fraud or restatement, bankruptcy risk).

Content policy that applies to everything you write:
{ADVICE_POLICY_FORMAT_ONLY}
"""

STRUCTURE_SYSTEM = """\
You convert an analyst's research notes into Investing Brief's ticker digest JSON. The response \
format is enforced by a schema; your job is to fill it faithfully.

Rules:
- Use only facts present in the research notes or raw data. Do not add new claims.
- `headline`: one neutral line (under 110 characters) summarizing what changed.
- `materiality`: integer 0-5 taken from the notes.
- `price_context`: one sentence on the latest move; empty string if there is no quote.
- `developments`: at most 5, most important first. `what_happened` is factual; `why_it_matters` \
explains relevance for a long-term holder without recommending any action. Every development \
must cite at least one source by id.
- `sources`: every URL you cite, numbered from 0, with a short title and the publisher name. Only \
use URLs that appear in the notes or raw data. Never invent or shorten a URL.
- `upcoming`: dated events only, dates as YYYY-MM-DD.
- Never tell the reader to buy, sell, hold, trim, or add; no price targets; no guarantees.
"""


def needs_llm(
    raw: RawTickerData, run_date: date, *, quiet_move_pct: float = 1.0, event_window_days: int = 7
) -> bool:
    """False only for the CONTRACTS quiet-ticker shortcut: no news, no filings, no earnings or dividend
    event in the window, and |change_pct| below the threshold (or no quote). Mutual funds always qualify."""
    if raw.type == "mutual_fund":
        return False
    if raw.news or raw.filings:
        return True
    start, end = run_date.isoformat(), (run_date + timedelta(days=event_window_days)).isoformat()
    if raw.earnings and start <= raw.earnings.date <= end:
        return True
    if any(start <= d.ex_date <= end for d in raw.dividends):
        return True
    return raw.quote is not None and abs(raw.quote.change_pct) >= quiet_move_pct


def price_context(raw: RawTickerData) -> str:
    q = raw.quote
    if q is None:
        return ""
    direction = "up" if q.change_pct > 0 else "down" if q.change_pct < 0 else "flat"
    change = f" {abs(q.change_pct):.1f}%" if direction != "flat" else ""
    return f"Last price ${q.price:,.2f}, {direction}{change} from the prior close of ${q.prev_close:,.2f}."


def data_upcoming(raw: RawTickerData, run_date: date) -> list[UpcomingEvent]:
    events: list[UpcomingEvent] = []
    if raw.earnings and raw.earnings.date >= run_date.isoformat():
        when = {"bmo": " before the open", "amc": " after the close"}.get(raw.earnings.time, "")
        events.append(UpcomingEvent(date=raw.earnings.date, event=f"Earnings report{when}"))
    for div in raw.dividends:
        if div.ex_date >= run_date.isoformat():
            events.append(
                UpcomingEvent(date=div.ex_date, event=f"Ex-dividend date (${div.amount:.4g} per share)")
            )
    return sorted(events, key=lambda e: e.date)


def quiet_digest(raw: RawTickerData, run_date: date) -> TickerDigest:
    return TickerDigest(
        symbol=raw.symbol,
        headline="No notable news or filings since the last session",
        materiality=0,
        price_context=price_context(raw),
        developments=[],
        upcoming=data_upcoming(raw, run_date),
        sources=[],
    )


def coverage_failure(raw: RawTickerData) -> DegradedCause | None:
    """Cause if news, filings, or the whole symbol failed to collect (QUIET-001), else None.

    Mutual funds always take the quiet shortcut (D9); we never cover their news, so a failure changes nothing.
    """
    if raw.type == "mutual_fund":
        return None
    failed = [e for e in raw.errors if e.startswith(COVERAGE_SOURCES)]
    if not failed:
        return None
    return "deadline" if "collect: deadline" in failed else "error"


def degraded_digest(
    raw: RawTickerData | None, symbol: str, run_date: date, cause: DegradedCause
) -> tuple[TickerDigest, str]:
    """docs/CONTRACTS.md#degraded-digests: "Limited coverage" from collected filings/news, else "Coverage
    unavailable". Returns the digest and its `ticker_digests.model` tag."""
    sources: list[Source] = []
    developments: list[Development] = []
    for filing in (raw.filings if raw else [])[:3]:
        if not filing.url:
            continue
        sources.append(
            Source(id=len(sources), title=f"Form {filing.form}", url=filing.url, publisher="SEC EDGAR")
        )
        developments.append(
            Development(
                title=f"Filed Form {filing.form}",
                what_happened=f"{filing.description} filed {filing.filed_at}.",
                why_it_matters=WHY_UNAVAILABLE_FILING,
                category="filing",
                source_ids=[len(sources) - 1],
            )
        )
    for item in raw.news if raw else []:
        if len(developments) >= 5:
            break
        if not item.url:
            continue
        sources.append(Source(id=len(sources), title=item.headline, url=item.url, publisher=item.source))
        developments.append(
            Development(
                title=item.headline,
                what_happened=item.summary or item.headline,
                why_it_matters=WHY_UNAVAILABLE_NEWS,
                category="news",
                source_ids=[len(sources) - 1],
            )
        )
    context = price_context(raw) if raw else ""
    upcoming = data_upcoming(raw, run_date) if raw else []
    if developments:
        moved = raw is not None and raw.quote is not None and abs(raw.quote.change_pct) > 2.0
        digest = TickerDigest(
            symbol=symbol,
            headline=LIMITED_COVERAGE_PREFIX + developments[0].title,
            materiality=2 if moved else 1,
            price_context=context,
            developments=developments,
            upcoming=upcoming,
            sources=sources,
        )
        return digest, degraded_tag(LIMITED_MODEL_TAG, cause)
    digest = TickerDigest(
        symbol=symbol,
        headline=COVERAGE_UNAVAILABLE_HEADLINE,
        materiality=0,
        price_context=context,
        developments=[],
        upcoming=upcoming,
        sources=[],
    )
    return digest, degraded_tag(UNAVAILABLE_MODEL_TAG, cause)


def raw_urls(raw: RawTickerData) -> set[str]:
    return {n.url for n in raw.news if n.url} | {f.url for f in raw.filings if f.url}


def finalize_digest(
    digest: TickerDigest,
    raw: RawTickerData,
    run_date: date,
    *,
    known_urls: set[str],
    allowed_domains: Sequence[str],
) -> TickerDigest:
    sources, remap = clean_sources(digest.sources, known_urls=known_urls, allowed_domains=allowed_domains)
    developments = []
    for dev in digest.developments:
        ids = remap_ids(dev.source_ids, remap)
        if ids:
            developments.append(dev.model_copy(update={"source_ids": ids}))
        else:
            log.info("%s: dropping uncited development %r", raw.symbol, dev.title)
    upcoming = {(u.date, u.event): u for u in digest.upcoming if u.date >= run_date.isoformat()}
    for event in data_upcoming(raw, run_date):
        if not any(u.date == event.date for u in upcoming.values()):
            upcoming[(event.date, event.event)] = event
    return digest.model_copy(
        update={
            "symbol": raw.symbol,
            "sources": sources,
            "developments": developments,
            "upcoming": sorted(upcoming.values(), key=lambda e: e.date),
            "price_context": digest.price_context or price_context(raw),
            "materiality": digest.materiality if developments or digest.materiality <= 1 else 1,
        }
    )


def research_request(raw: RawTickerData, run_date: date, settings: Settings) -> LLMRequest:
    user = (
        f"Run date: {run_date.isoformat()}\n"
        f"Security: {raw.symbol} ({raw.name}, {raw.type})\n\n"
        f"Raw data:\n{dumps(raw.model_dump(mode='json'))}"
    )
    return LLMRequest(
        model=settings.model_ticker_analyst,
        system=RESEARCH_SYSTEM,
        user=user,
        max_tokens=settings.max_tokens_research,
        effort=settings.effort_research,
        tools=[web_search_tool(settings.analyst_web_search_max_uses, settings.reputable_domains)],
        symbol=raw.symbol,
    )


def structure_request(
    raw: RawTickerData, notes: str, urls: Sequence[str], run_date: date, settings: Settings
) -> LLMRequest:
    user = (
        f"Run date: {run_date.isoformat()}\nSymbol: {raw.symbol}\n\n"
        f"<raw_data>\n{dumps(raw.model_dump(mode='json'))}\n</raw_data>\n\n"
        f"<research_notes>\n{notes}\n</research_notes>\n\n"
        f"<urls_seen_during_research>\n" + "\n".join(urls) + "\n</urls_seen_during_research>"
    )
    return LLMRequest(
        model=settings.model_ticker_analyst,
        system=STRUCTURE_SYSTEM,
        user=user,
        max_tokens=settings.max_tokens_structure,
        effort=settings.effort_structure,
        output_schema=output_schema(TickerDigest),
        symbol=raw.symbol,
    )


def takes_quiet_shortcut(raw: RawTickerData, run_date: date, settings: Settings) -> bool:
    return not needs_llm(
        raw,
        run_date,
        quiet_move_pct=settings.quiet_move_pct,
        event_window_days=settings.quiet_event_window_days,
    )


async def analyze_symbol(
    raw: RawTickerData, run_date: date, llm: LLMClient, settings: Settings
) -> tuple[TickerDigest, str | None, int | None, int | None]:
    """Returns (digest, model, input_tokens, output_tokens)."""
    if takes_quiet_shortcut(raw, run_date, settings):
        cause = coverage_failure(raw)
        if cause is None:
            return quiet_digest(raw, run_date), None, None, None
        # Nothing collected because a source failed: say so instead of calling the day quiet.
        log.warning(
            "analyst %s: collection failed (%s); writing degraded digest", raw.symbol, "; ".join(raw.errors)
        )
        digest, tag = degraded_digest(raw, raw.symbol, run_date, cause)
        return digest, tag, None, None
    try:
        research = await llm.complete(
            research_request(raw, run_date, settings), tag=f"analyst:{raw.symbol}:research"
        )
        structured = await llm.complete(
            structure_request(raw, research.text, research.source_urls, run_date, settings),
            tag=f"analyst:{raw.symbol}:structure",
        )
        digest = structured.parse(TickerDigest)
    except (LLMError, ValidationError) as exc:
        log.error("analyst %s failed, using degraded digest: %s", raw.symbol, exc)
        digest, tag = degraded_digest(raw, raw.symbol, run_date, "error")
        return digest, tag, None, None
    digest = finalize_digest(
        digest,
        raw,
        run_date,
        known_urls=raw_urls(raw) | set(research.source_urls),
        allowed_domains=settings.reputable_domains,
    )
    return (
        digest,
        structured.model,
        research.input_tokens + structured.input_tokens,
        research.output_tokens + structured.output_tokens,
    )


async def analyze(
    storage: Storage,
    llm: LLMClient,
    settings: Settings,
    run_date: date,
    symbols: Sequence[str],
    *,
    force: bool = False,
    deadline: datetime | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    budget: BudgetGate | None = None,
    holdings: Sequence[Holding] | None = None,
) -> dict[str, TickerDigest]:
    """With a deadline: no new analyst calls after deadline - BATCH_FALLBACK_MARGIN_MINUTES, and calls still
    running at the deadline are canceled. Those tickers get a degraded digest with cause "deadline".

    With a budget gate: it is checked right before each analyst dispatch, in `dispatch_order`. Once today's
    spend reaches LLM_DAILY_BUDGET_USD, the remaining tickers get a degraded digest with cause "budget".
    `holdings` (for the priority order) defaults to every onboarded user's holdings."""
    dispatch_cutoff = (
        deadline - timedelta(minutes=settings.batch_fallback_margin_minutes) if deadline is not None else None
    )
    raw_by_symbol = storage.get_raw_ticker_data(run_date, symbols)
    existing = storage.get_ticker_digests(run_date, symbols)
    out: dict[str, TickerDigest] = {}

    def reusable(symbol: str) -> bool:
        stored = existing.get(symbol)
        return bool(stored and not force and stored.model and not is_degraded(stored.model))

    missing = sorted(set(symbols) - set(raw_by_symbol))
    if missing:
        log.warning("analyze: no raw data for %s; writing coverage-unavailable digests", ", ".join(missing))
    for symbol in missing:
        if reusable(symbol):
            out[symbol] = existing[symbol].digest
            continue
        digest, tag = degraded_digest(None, symbol, run_date, "error")
        storage.upsert_ticker_digest(run_date, digest, model=tag, input_tokens=None, output_tokens=None)
        out[symbol] = digest

    sem = asyncio.Semaphore(settings.analyst_concurrency)

    async def one(raw: RawTickerData) -> None:
        if reusable(raw.symbol):
            out[raw.symbol] = existing[raw.symbol].digest
            return
        tokens_in: int | None = None
        tokens_out: int | None = None
        async with sem:
            quiet = takes_quiet_shortcut(
                raw, run_date, settings
            )  # no LLM call, so no deadline or budget check
            if not quiet and dispatch_cutoff is not None and clock() >= dispatch_cutoff:
                log.warning("analyst %s not dispatched: past cutoff %s", raw.symbol, dispatch_cutoff)
                digest, model = degraded_digest(raw, raw.symbol, run_date, "deadline")
            elif not quiet and budget is not None and await budget.check() == "over":
                log.warning("analyst %s not dispatched: daily LLM budget reached", raw.symbol)
                digest, model = degraded_digest(raw, raw.symbol, run_date, "budget")
            elif deadline is None or quiet:
                digest, model, tokens_in, tokens_out = await analyze_symbol(raw, run_date, llm, settings)
            else:
                remaining = max(0.0, (deadline - clock()).total_seconds())
                try:
                    digest, model, tokens_in, tokens_out = await asyncio.wait_for(
                        analyze_symbol(raw, run_date, llm, settings), timeout=remaining
                    )
                except TimeoutError:
                    log.warning("analyst %s canceled at deadline %s", raw.symbol, deadline)
                    digest, model = degraded_digest(raw, raw.symbol, run_date, "deadline")
        storage.upsert_ticker_digest(
            run_date, digest, model=model, input_tokens=tokens_in, output_tokens=tokens_out
        )
        out[raw.symbol] = digest

    if holdings is None:
        holdings = storage.list_holdings([p.user_id for p in storage.list_profiles()])
    ordered = dispatch_order(
        [raw_by_symbol[s] for s in symbols if s in raw_by_symbol],
        holdings,
        run_date,
        settings,
    )
    # Tasks start in this order and asyncio.Semaphore wakes waiters first-in first-out, so analyst calls are
    # dispatched in priority order and the budget cap cuts the lowest-priority tickers (D5).
    await asyncio.gather(*(one(raw) for raw in ordered))
    return out


def dispatch_order(
    raws: Sequence[RawTickerData], holdings: Sequence[Holding], run_date: date, settings: Settings
) -> list[RawTickerData]:
    """docs/CONTRACTS.md#llm-usage (D5). Quiet tickers first (they make no LLM call), then the rest by
    (a) has filings or news, (b) number of holders, (c) summed position weight, then symbol. Weights are
    skipped in `format_only` mode. This only decides who gets analyzed first, never the order of a brief."""
    holders: dict[str, set[str]] = {}
    weight: dict[str, float] = {}
    for h in holdings:
        holders.setdefault(h.symbol, set()).add(h.user_id)
        if h.weight_pct is not None:
            weight[h.symbol] = weight.get(h.symbol, 0.0) + h.weight_pct
    use_weights = settings.personalization_mode != "format_only"

    def key(raw: RawTickerData) -> tuple[bool, int, int, float, str]:
        return (
            not takes_quiet_shortcut(raw, run_date, settings),
            -int(bool(raw.filings or raw.news)),
            -len(holders.get(raw.symbol, ())),
            -(weight.get(raw.symbol, 0.0) if use_weights else 0.0),
            raw.symbol,
        )

    return sorted(raws, key=key)
