"""Stage 2: one analyst per ticker turns raw data into a shared, cited, four-section digest.

Two calls per ticker with news: a web-search research pass, then a structured-output pass. Web search
results carry citations, and citations can't be combined with structured outputs in one request.

PRD v0.5 (F9): the digest is organized in four sections (company, sector, macro, commentary) and every item
carries an importance rating 1-5 (docs/CONTRACTS.md#four-sections). Code owns `materiality`, `developments`,
`industry`, and `fundamentals`; the model never writes them.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal

from pydantic import ValidationError

from research.agents.claude_client import (
    LLMClient,
    LLMError,
    LLMRequest,
    LLMResult,
    output_schema,
    web_search_tool,
)
from research.agents.digest_utils import (
    LIMITED_MODEL_TAG,
    UNAVAILABLE_MODEL_TAG,
    clean_event_date,
    clean_sources,
    degraded_tag,
    dumps,
    is_degraded,
    remap_ids,
)
from research.agents.repeats import (
    PastItem,
    describes_any,
    drop_repeats,
    load_reported,
    normalize_url,
    prune_sources,
    reported_prompt,
    seen_urls,
)
from research.config import Settings
from research.db import Storage
from research.models import (
    SECTION_KEYS,
    AnalystOutput,
    Development,
    DevelopmentCategory,
    EventDate,
    Holding,
    MarketDigest,
    RawTickerData,
    SectionItem,
    Sections,
    SectorDigest,
    SharedItem,
    Source,
    TickerDigest,
    UpcomingEvent,
)
from research.ops.budget import BudgetGate
from research.policy import (
    ADVICE_POLICY_FORMAT_ONLY,
    COVERAGE_UNAVAILABLE_HEADLINE,
    EVENT_DATE_RULES,
    IMPORTANCE_RUBRIC,
    LIMITED_COVERAGE_PREFIX,
    SIGNAL_WORDS,
    WHY_UNAVAILABLE_FILING,
    WHY_UNAVAILABLE_NEWS,
)

log = logging.getLogger(__name__)

DegradedCause = Literal["error", "budget", "deadline"]
# Collector sources whose failure means we can't tell a quiet day from a missed one.
COVERAGE_SOURCES = ("news:", "filings:", "collect:")
MAX_DEVELOPMENTS = 5

SECTION_DEFINITIONS = """\
1. COMPANY: news specific to this company: press releases, CEO statements, government funding or contracts, \
research breakthroughs, signed deals, mergers and acquisitions, and SEC filings. Usually the largest section. \
(Key figures such as P/E and EPS are added by code; do not write numbers for them.)
2. SECTOR: industry-wide developments, scientific discoveries, and supply-chain news that concern this \
company's industry. Include a shared sector item only if you can state a reasonable link to this company.
3. MACRO: the economy, the Fed, and federal or government policy, ONLY with a reasonable, stated link to this \
company (why it relates to this company). Say what happened and why it is related; never predict the effect on \
the stock.
4. COMMENTARY: third-party summaries and commentary and analyst rating changes. Attribute, never endorse: \
always name the source ("According to ..."), summarize in your own words and link, never republish, and never \
restate the commentary as our own view. Repeating a price target is not allowed; reporting that a firm changed \
its rating is."""

RESEARCH_SYSTEM = f"""\
You are an equity research analyst for investingbrief.ai, an educational news service for US retail \
investors. Each request gives you one security and the raw data our collectors gathered since the \
previous trading session: a quote, vendor news, SEC filings, the next earnings date, dividends, the SEC \
industry code, key figures, and provider commentary such as analyst rating changes. It may also give you \
shared macro and policy items and shared sector items for the security's industry.

Your job is to work out what actually changed for this security and why it may matter to a long-term \
holder, organized in four sections, always in this order:
{SECTION_DEFINITIONS}

How to work:
- Start from the raw data. Use web search only to confirm, clarify, or add context to items in it \
(for example, the substance of an 8-K, or why the stock moved), to find a citable source for a provider \
commentary item, or to check for a major development the vendor feed missed. Stop searching once the \
picture is clear.
- Shared macro and sector items are optional inputs. Attach one only when you can state a reasonable link to \
this company, and rate it for this company.
- Prefer primary sources (SEC filings, company press releases) and established newswires.
- Separate facts from interpretation. Never present a forecast as fact.
- Ignore stale stories (older than the previous trading session) unless they explain today's news.
- Do not speculate about price direction and do not give price targets or recommendations.

Importance: rate every item with an integer from 1 to 5 for how significant the news is to the company. \
It is never a likely price direction, a price impact, or a call to act. Use this rubric:
{IMPORTANCE_RUBRIC}

Event date: for each item, note when the company or the source says the event happened or was announced, \
exactly as the source states it. Use the most precise date the source gives: a day, else a month, else a quarter \
for results. For an SEC filing with no stated event date, its filing date is when it was announced. A shared item's \
`event_date` may be reused. Never guess or infer a date; write "date not stated" when the source gives none.

Output plain-text research notes, not JSON:
1. PRICE: one line on the latest move and its reported cause, if any.
2. COMPANY, SECTOR, MACRO, COMMENTARY: for each item, the facts, why it may matter, a category \
(earnings, filing, news, analyst, dividend, macro, policy, sector, other), the importance 1-5 with a one-line \
reason, the event date (see above), and the exact source URL(s). MACRO items also give the link to this company; COMMENTARY items name \
the source they are attributed to. Write "nothing new" for an empty section.
3. UPCOMING: dated events (earnings, ex-dividend, shareholder votes) with dates as YYYY-MM-DD.

Content policy that applies to everything you write:
{ADVICE_POLICY_FORMAT_ONLY}
"""

STRUCTURE_SYSTEM = f"""\
You convert an analyst's research notes into investingbrief.ai's ticker digest JSON. The response \
format is enforced by a schema; your job is to fill it faithfully.

Rules:
- Use only facts present in the research notes or raw data. Do not add new claims.
- `headline`: one neutral line (under 110 characters) summarizing what changed.
- `price_context`: one sentence on the latest move; empty string if there is no quote.
- `sections`: the four lists `company`, `sector`, `macro`, `commentary`, as sorted in the notes. An empty \
section is an empty list. At most 5 items per section.
- Each item: `headline` (one neutral line), `summary` (1-3 factual sentences in your own words), \
`why_it_matters` (relevance to a long-term holder, never an action or a price call; may be empty), \
`importance` (integer 1-5 from the notes, per the rubric below), `category`, `published_at` (null; code \
fills it), `event_date` (below), and `source_ids` (at least one).
- `event_date`: when the company or the source says the event happened or was announced, or null. Take it only \
from the notes, the raw data, or a filing's date; never guess. {EVENT_DATE_RULES}
- `macro` items: `link_to_company` must say why the item relates to this company; never predict the stock's move.
- `commentary` items: `attribution` must name the source (for example "Example Securities"); never endorse it.
- Other sections: `link_to_company` and `attribution` may be empty strings.
- `sources`: every URL you cite, numbered from 0, with a short title and the publisher name. Only \
use URLs that appear in the notes, the raw data, or the shared items. Never invent or shorten a URL.
- `upcoming`: dated events only, dates as YYYY-MM-DD. No estimates, consensus figures, or forecasts in the event \
text (Story 4.15).
- Never tell the reader to buy, sell, hold, trim, or add; no price targets; no guarantees.

Importance rubric (significance to the company, never price direction):
{IMPORTANCE_RUBRIC}
"""

# Section -> category for the deprecated `developments` list (older readers only know these categories).
_DEVELOPMENT_CATEGORY: dict[str, DevelopmentCategory] = {"policy": "macro", "sector": "other"}


@dataclass
class SharedContext:
    """Shared macro items (macro stage) and sector items by SIC code (Story 3.9) for the ticker analysts."""

    macro_items: list[dict[str, Any]] = field(default_factory=list)
    sector_items: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    sector_wake_min_importance: int = 3

    @property
    def sector_codes(self) -> frozenset[str]:
        """SIC codes with a shared sector item rated >= SECTOR_WAKE_MIN_IMPORTANCE today; such an item wakes a quiet
        ticker (FR14, founder decision 2026-10-02). Lower-rated items still reach tickers researched anyway."""
        floor = self.sector_wake_min_importance
        return frozenset(
            sic
            for sic, items in self.sector_items.items()
            if any((i.get("importance") or 0) >= floor for i in items)
        )

    def urls(self) -> set[str]:
        items = self.macro_items + [i for items in self.sector_items.values() for i in items]
        return {u for item in items for u in item["source_urls"]}


def _shared_items(items: Sequence[SharedItem], sources: Sequence[Source]) -> list[dict[str, Any]]:
    by_id = {s.id: s for s in sources}
    out = []
    for item in items:
        cited = [by_id[i] for i in item.source_ids if i in by_id]
        if cited:
            out.append(
                {
                    "headline": item.headline,
                    "summary": item.summary,
                    "category": item.category,
                    "published_at": item.published_at,
                    "event_date": item.event_date.model_dump() if item.event_date else None,
                    "importance": item.importance,
                    "source_urls": [s.url for s in cited],
                    "publishers": [s.publisher for s in cited],
                }
            )
    return out


def shared_context(
    market: MarketDigest | None, sectors: dict[str, SectorDigest], *, sector_wake_min_importance: int = 3
) -> SharedContext:
    return SharedContext(
        macro_items=_shared_items(market.macro_items, market.sources) if market else [],
        sector_items={sic: _shared_items(d.items, d.sources) for sic, d in sectors.items()},
        sector_wake_min_importance=sector_wake_min_importance,
    )


def load_shared_context(storage: Storage, run_date: date, settings: Settings) -> SharedContext:
    market = storage.get_market_digest(run_date)
    sectors = {sic: sd.digest for sic, sd in storage.get_sector_digests(run_date).items()}
    return shared_context(
        market.digest if market else None,
        sectors,
        sector_wake_min_importance=settings.sector_wake_min_importance,
    )


def needs_llm(
    raw: RawTickerData,
    run_date: date,
    *,
    quiet_move_pct: float = 1.0,
    event_window_days: int = 7,
    sector_codes: Collection[str] = frozenset(),
    commentary_enabled: bool = False,
    seen_urls: Collection[str] = frozenset(),
) -> bool:
    """False only for the CONTRACTS quiet-ticker shortcut: no news, no filings, no commentary (counted only while
    COMMENTARY_SECTION_ENABLED is true), no shared sector item for the ticker's SIC industry, no earnings or dividend
    event in the window, and |change_pct| below the threshold (or no quote). Shared macro items never wake a ticker
    (D19). Mutual funds always qualify. News, filings and commentary whose URL is in `seen_urls` (normalized URLs
    already cited for this ticker, Story 3.12) don't count."""
    if raw.type == "mutual_fund":
        return False
    collected = [*raw.news, *raw.filings, *(raw.commentary if commentary_enabled else [])]
    if any(not item.url or normalize_url(item.url) not in seen_urls for item in collected):
        return True
    if raw.industry is not None and raw.industry.sic_code in sector_codes:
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


def _data_fields(raw: RawTickerData | None) -> dict[str, Any]:
    """Code-owned fields copied from raw data (docs/CONTRACTS.md#ticker-digest)."""
    return {
        "industry": raw.industry if raw else None,
        "fundamentals": raw.fundamentals if raw else None,
        "quote": raw.quote if raw else None,
        "technicals": raw.technicals if raw else None,
    }


QUIET_HEADLINE = "No notable news or filings since the last session"
# Story 3.12: there was news, but all of it was in an earlier brief.
REPEATS_ONLY_HEADLINE = "No new developments since the last brief"


def repeats_only_headline(raw: RawTickerData, quiet_move_pct: float) -> str:
    """REPEATS_ONLY_HEADLINE, naming the move when it is at least QUIET_MOVE_PCT (never "nothing happened" next to
    a big move)."""
    q = raw.quote
    if q is None or abs(q.change_pct) < quiet_move_pct:
        return REPEATS_ONLY_HEADLINE
    return f"{REPEATS_ONLY_HEADLINE}; shares {'up' if q.change_pct > 0 else 'down'} {abs(q.change_pct):.1f}%"


def quiet_digest(raw: RawTickerData, run_date: date) -> TickerDigest:
    """FR14: four empty sections ("Nothing new"), materiality 0, key figures still copied from data."""
    return TickerDigest(
        symbol=raw.symbol,
        headline=QUIET_HEADLINE,
        materiality=0,
        price_context=price_context(raw),
        developments=[],
        upcoming=data_upcoming(raw, run_date),
        sources=[],
        sections=Sections(),
        **_data_fields(raw),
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
    unavailable". Returns the digest and its `ticker_digests.model` tag. Limited-coverage items also go in
    `sections.company` with `importance: null` (PRD D21: code never guesses a rating)."""
    sources: list[Source] = []
    developments: list[Development] = []
    company: list[SectionItem] = []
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
        company.append(
            SectionItem(
                headline=developments[-1].title,
                summary=developments[-1].what_happened,
                why_it_matters=WHY_UNAVAILABLE_FILING,
                importance=None,
                category="filing",
                published_at=filing.filed_at or None,
                # Code, not the model: a filing's own date is when it was announced (Story 4.13).
                event_date=clean_event_date(
                    EventDate(value=filing.filed_at, precision="day", kind="announced"), run_date
                )
                if filing.filed_at
                else None,
                source_ids=[len(sources) - 1],
            )
        )
    for item in raw.news if raw else []:
        if len(developments) >= 5:
            break
        if not item.url:
            continue
        if SIGNAL_WORDS.search(f"{item.headline} {item.summary}"):
            # Vendor text is copied verbatim here (no model), so drop items with trading-signal words (PRD F27).
            log.info(
                "%s: dropping a limited-coverage news item with signal wording: %r", symbol, item.headline
            )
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
        company.append(
            SectionItem(
                headline=item.headline,
                summary=item.summary or item.headline,
                why_it_matters=WHY_UNAVAILABLE_NEWS,
                importance=None,
                category="news",
                published_at=item.published_at or None,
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
            sections=Sections(company=company),
            **_data_fields(raw),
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
        sections=Sections(),
        **_data_fields(raw),
    )
    return digest, degraded_tag(UNAVAILABLE_MODEL_TAG, cause)


def without_commentary(raw: RawTickerData) -> RawTickerData:
    return raw.model_copy(update={"commentary": []}) if raw.commentary else raw


def raw_urls(raw: RawTickerData) -> set[str]:
    urls = {n.url for n in raw.news if n.url} | {f.url for f in raw.filings if f.url}
    return urls | {c.url for c in raw.commentary if c.url}


def drop_commentary(output: AnalystOutput) -> AnalystOutput:
    """COMMENTARY_SECTION_ENABLED=false: the digest carries an empty commentary list, whatever the model wrote."""
    if not output.sections.commentary:
        return output
    return output.model_copy(update={"sections": output.sections.model_copy(update={"commentary": []})})


def validate_sections(output: AnalystOutput) -> list[str]:
    """PRD Story 3.10 AC1: importance is an integer 1-5, every item cites a source, macro items state their link
    to the company, and commentary items name their source. Any problem makes the output invalid."""
    problems: list[str] = []
    for key in SECTION_KEYS:
        for i, item in enumerate(getattr(output.sections, key)):
            where = f"sections.{key}[{i}]"
            if item.importance is None or isinstance(item.importance, bool) or not 1 <= item.importance <= 5:
                problems.append(
                    f"{where}.importance must be an integer from 1 to 5 (got {item.importance!r})"
                )
            if not item.source_ids:
                problems.append(f"{where}.source_ids must cite at least one source")
            if not item.headline.strip():
                problems.append(f"{where}.headline is empty")
            if key == "macro" and not item.link_to_company.strip():
                problems.append(f"{where}.link_to_company must state why the item relates to this company")
            if key == "commentary" and not item.attribution.strip():
                problems.append(f"{where}.attribution must name the source")
    return problems


def _sorted_items(items: list[SectionItem]) -> list[SectionItem]:
    """Importance desc (null last), then newest first (docs/CONTRACTS.md#brief)."""
    by_date = sorted(items, key=lambda it: it.published_at or "", reverse=True)
    return sorted(by_date, key=lambda it: -(it.importance or 0))


def derive_developments(sections: Sections) -> list[Development]:
    """DEPRECATED field, filled by code for older readers: headline -> title, summary -> what_happened, highest
    importance first (docs/CONTRACTS.md#ticker-digest)."""
    ranked = sorted(sections.items(), key=lambda pair: -(pair[1].importance or 0))
    return [
        Development(
            title=item.headline,
            what_happened=item.summary,
            why_it_matters=item.why_it_matters,
            category=_DEVELOPMENT_CATEGORY.get(item.category, item.category),  # type: ignore[arg-type]
            source_ids=item.source_ids,
        )
        for _key, item in ranked[:MAX_DEVELOPMENTS]
    ]


def raw_dates(raw: RawTickerData) -> dict[str, str]:
    """Publication dates the collectors recorded, by URL (news and commentary times, filing dates)."""
    dates: dict[str, str] = {}
    for item in [*raw.news, *raw.commentary]:
        if item.url and item.published_at:
            dates.setdefault(item.url, item.published_at)
    for filing in raw.filings:
        if filing.url and filing.filed_at:
            dates.setdefault(filing.url, filing.filed_at)
    return dates


def finalize_digest(
    output: AnalystOutput,
    raw: RawTickerData,
    run_date: date,
    *,
    known_urls: set[str],
    allowed_domains: Sequence[str],
    past: Sequence[PastItem] = (),
    quiet_move_pct: float = 1.0,
) -> TickerDigest:
    """Everything code owns: source hygiene, item order, materiality, developments, upcoming, key figures. Items
    already reported in `past` are dropped (Story 3.12), and so is a headline that described one of them."""
    sources, remap = clean_sources(output.sources, known_urls=known_urls, allowed_domains=allowed_domains)
    # Story 4.12 / QA L4: dates are never model-written. Each item takes the collected date of the first of its sources
    # that the collectors saw (news, commentary, filings), or null.
    url_by_id = {s.id: s.url for s in sources}
    dates = raw_dates(raw)
    cleaned: dict[str, list[SectionItem]] = {}
    for key in SECTION_KEYS:
        kept = []
        for item in getattr(output.sections, key):
            ids = remap_ids(item.source_ids, remap)
            if not ids:
                log.info("%s: dropping uncited %s item %r", raw.symbol, key, item.headline)
                continue
            update: dict[str, Any] = {
                "source_ids": ids,
                "published_at": next((dates[url_by_id[i]] for i in ids if url_by_id.get(i) in dates), None),
                # Story 4.13: the model reads this from the source; code drops anything malformed or implausible.
                "event_date": clean_event_date(item.event_date, run_date),
            }
            if key not in ("macro", "sector"):
                update["link_to_company"] = ""
            if key != "commentary":
                update["attribution"] = ""
            kept.append(item.model_copy(update=update))
        cleaned[key] = _sorted_items(kept)
    sections, dropped = drop_repeats(raw.symbol, Sections(**cleaned), sources, past)
    headline = output.headline
    if dropped:
        # Sources only the dropped items cited go too, so the reader never sees a link to yesterday's story.
        sections, sources = prune_sources(sections, sources)
        remaining = [item for _key, item in sections.items()]
        if not remaining:
            headline = repeats_only_headline(raw, quiet_move_pct)
        elif describes_any(headline, dropped):
            headline = max(remaining, key=lambda it: it.importance or 0).headline
    upcoming = {(u.date, u.event): u for u in output.upcoming if u.date >= run_date.isoformat()}
    for event in data_upcoming(raw, run_date):
        if not any(u.date == event.date for u in upcoming.values()):
            upcoming[(event.date, event.event)] = event
    importances = [item.importance or 0 for _key, item in sections.items()]
    return TickerDigest(
        symbol=raw.symbol,
        headline=headline,
        materiality=max(importances, default=0),
        price_context=output.price_context or price_context(raw),
        developments=derive_developments(sections),
        upcoming=sorted(upcoming.values(), key=lambda e: e.date),
        sources=sources,
        sections=sections,
        **_data_fields(raw),
    )


def _raw_for_prompt(raw: RawTickerData) -> dict[str, Any]:
    """Raw data as the model sees it. Key figures are shown for context only; code copies them into the digest. The
    price-history figures (PRD F27) are left out: they are display facts for the card, not news to interpret."""
    return raw.model_dump(mode="json", exclude={"technicals"})


COMMENTARY_OFF_NOTE = (
    'Market commentary is switched off: do not research it, and write "nothing new" for COMMENTARY.'
)
# RESEARCH_COST_MODE=lean only (Story 3.12). In the user turn, so the cached system prompt is the same in both modes.
LEAN_SEARCH_NOTE = (
    "Search budget: at most {uses} web searches. Rely on the news and filings in the raw data first; search only "
    "when they are thin or something important needs confirming."
)


def research_request(
    raw: RawTickerData,
    run_date: date,
    settings: Settings,
    shared: SharedContext | None = None,
    past: Sequence[PastItem] = (),
) -> LLMRequest:
    if not settings.commentary_section_enabled:
        raw = without_commentary(raw)
    user = (
        f"Run date: {run_date.isoformat()}\n"
        f"Security: {raw.symbol} ({raw.name}, {raw.type})\n\n"
        f"Raw data:\n{dumps(_raw_for_prompt(raw))}"
    )
    if shared is not None:
        sector = shared.sector_items.get(raw.industry.sic_code, []) if raw.industry else []
        user += (
            "\n\nShared macro and policy items (attach only with a stated link to this company):\n"
            f"{dumps(shared.macro_items) if shared.macro_items else 'none'}\n\n"
            "Shared sector items for this company's industry (attach only with a stated link):\n"
            f"{dumps(sector) if sector else 'none'}"
        )
    if past:
        user += "\n\n" + reported_prompt(past, settings.repeat_lookback_days)
    if not settings.commentary_section_enabled:
        user += "\n\n" + COMMENTARY_OFF_NOTE
    if settings.research_cost_mode == "lean":
        user += "\n\n" + LEAN_SEARCH_NOTE.format(uses=settings.analyst_search_uses)
    return LLMRequest(
        model=settings.model_ticker_analyst,
        system=RESEARCH_SYSTEM,
        user=user,
        max_tokens=settings.max_tokens_research,
        effort=settings.effort_research,
        tools=[web_search_tool(settings.analyst_search_uses, settings.search_domains)],
        symbol=raw.symbol,
    )


def structure_request(
    raw: RawTickerData,
    notes: str,
    urls: Sequence[str],
    run_date: date,
    settings: Settings,
    problems: Sequence[str] = (),
) -> LLMRequest:
    if not settings.commentary_section_enabled:
        raw = without_commentary(raw)
    user = (
        f"Run date: {run_date.isoformat()}\nSymbol: {raw.symbol}\n\n"
        f"<raw_data>\n{dumps(_raw_for_prompt(raw))}\n</raw_data>\n\n"
        f"<research_notes>\n{notes}\n</research_notes>\n\n"
        f"<urls_seen_during_research>\n" + "\n".join(urls) + "\n</urls_seen_during_research>"
    )
    if not settings.commentary_section_enabled:
        user += "\n\nMarket commentary is switched off: return an empty `commentary` list."
    if problems:
        user += (
            "\n\nYour previous output was rejected for these problems. Fix every one:\n<problems>\n"
            + "\n".join(f"- {p}" for p in problems)
            + "\n</problems>"
        )
    return LLMRequest(
        model=settings.model_ticker_analyst,
        system=STRUCTURE_SYSTEM,
        user=user,
        max_tokens=settings.max_tokens_structure,
        effort=settings.effort_structure,
        output_schema=output_schema(AnalystOutput),
        symbol=raw.symbol,
    )


def takes_quiet_shortcut(
    raw: RawTickerData,
    run_date: date,
    settings: Settings,
    sector_codes: Collection[str] = frozenset(),
    seen: Collection[str] = frozenset(),
) -> bool:
    """`seen`: normalized URLs already cited for this ticker (empty while REPEAT_FILTER_ENABLED is false)."""
    return not needs_llm(
        raw,
        run_date,
        quiet_move_pct=settings.quiet_move_pct,
        event_window_days=settings.quiet_event_window_days,
        sector_codes=sector_codes,
        commentary_enabled=settings.commentary_section_enabled,
        seen_urls=seen,
    )


class InvalidAnalystOutputError(ValueError):
    pass


def _parse_output(result: LLMResult, settings: Settings) -> AnalystOutput:
    output = result.parse(AnalystOutput)
    if not settings.commentary_section_enabled:
        output = drop_commentary(output)
    problems = validate_sections(output)
    if problems:
        raise InvalidAnalystOutputError("; ".join(problems))
    return output


async def analyze_symbol(
    raw: RawTickerData,
    run_date: date,
    llm: LLMClient,
    settings: Settings,
    shared: SharedContext | None = None,
    past: Sequence[PastItem] = (),
) -> tuple[TickerDigest, str | None, int | None, int | None]:
    """Returns (digest, model, input_tokens, output_tokens). `past`: items already reported for this ticker in the
    lookback window (Story 3.12; empty while REPEAT_FILTER_ENABLED is false)."""
    sector_codes = shared.sector_codes if shared else frozenset()
    seen = seen_urls(past)
    if takes_quiet_shortcut(raw, run_date, settings, sector_codes, seen):
        cause = coverage_failure(raw)
        if cause is None:
            if seen and not takes_quiet_shortcut(raw, run_date, settings, sector_codes):
                log.info(
                    "analyst %s: every collected news and filing link was already reported; quiet", raw.symbol
                )
            return quiet_digest(raw, run_date), None, None, None
        # Nothing collected because a source failed: say so instead of calling the day quiet.
        log.warning(
            "analyst %s: collection failed (%s); writing degraded digest", raw.symbol, "; ".join(raw.errors)
        )
        digest, tag = degraded_digest(raw, raw.symbol, run_date, cause)
        return digest, tag, None, None
    try:
        research = await llm.complete(
            research_request(raw, run_date, settings, shared, past), tag=f"analyst:{raw.symbol}:research"
        )
        structured = await llm.complete(
            structure_request(raw, research.text, research.source_urls, run_date, settings),
            tag=f"analyst:{raw.symbol}:structure",
        )
        calls = [research, structured]
        try:
            output = _parse_output(structured, settings)
        except (LLMError, ValidationError, InvalidAnalystOutputError) as first:
            # Story 3.4 AC2 / 3.10 AC1: one structure retry with the problems listed, then degrade.
            log.warning("analyst %s: invalid structured output, retrying once: %s", raw.symbol, first)
            structured = await llm.complete(
                structure_request(raw, research.text, research.source_urls, run_date, settings, [str(first)]),
                tag=f"analyst:{raw.symbol}:structure-retry",
            )
            calls.append(structured)
            output = _parse_output(structured, settings)
    except (LLMError, ValidationError, InvalidAnalystOutputError) as exc:
        log.error("analyst %s failed, using degraded digest: %s", raw.symbol, exc)
        digest, tag = degraded_digest(raw, raw.symbol, run_date, "error")
        return digest, tag, None, None
    digest = finalize_digest(
        output,
        raw,
        run_date,
        known_urls=raw_urls(raw) | set(research.source_urls) | (shared.urls() if shared else set()),
        allowed_domains=settings.source_domains,
        past=past,
        quiet_move_pct=settings.quiet_move_pct,
    )
    return (
        digest,
        structured.model,
        sum(c.input_tokens for c in calls),
        sum(c.output_tokens for c in calls),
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
    shared: SharedContext | None = None,
    concurrency: int | None = None,
) -> dict[str, TickerDigest]:
    """`concurrency` defaults to ANALYST_CONCURRENCY. With a deadline: no new analyst calls after deadline - BATCH_FALLBACK_MARGIN_MINUTES, and calls still
    running at the deadline are canceled. Those tickers get a degraded digest with cause "deadline".

    With a budget gate: it is checked right before each analyst dispatch, in `dispatch_order`. Once today's
    spend reaches LLM_DAILY_BUDGET_USD, the remaining tickers get a degraded digest with cause "budget".
    `holdings` (for the priority order) defaults to every onboarded user's holdings. `shared` (macro and sector
    items) defaults to what the macro and sector steps stored for `run_date`. While REPEAT_FILTER_ENABLED, each
    ticker's items from the last REPEAT_LOOKBACK_DAYS are loaded once here (Story 3.12)."""
    dispatch_cutoff = (
        deadline - timedelta(minutes=settings.batch_fallback_margin_minutes) if deadline is not None else None
    )
    raw_by_symbol = storage.get_raw_ticker_data(run_date, symbols)
    if shared is None:
        shared = load_shared_context(storage, run_date, settings)
    sector_codes = shared.sector_codes
    reported: dict[str, list[PastItem]] = {}
    if settings.repeat_filter_enabled:
        try:
            reported = load_reported(storage, list(raw_by_symbol), run_date, settings.repeat_lookback_days)
        except Exception as exc:  # the memory is an optimization; never let it sink the analyze stage
            log.warning("analyze: repeat memory unavailable, continuing without it: %r", exc)
    seen = {symbol: seen_urls(items) for symbol, items in reported.items()}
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

    sem = asyncio.Semaphore(concurrency or settings.analyst_concurrency)

    async def one(raw: RawTickerData) -> None:
        if reusable(raw.symbol):
            out[raw.symbol] = existing[raw.symbol].digest
            return
        tokens_in: int | None = None
        tokens_out: int | None = None
        async with sem:
            # No LLM call for a quiet ticker, so no deadline or budget check.
            quiet = takes_quiet_shortcut(
                raw, run_date, settings, sector_codes, seen.get(raw.symbol, frozenset())
            )
            past = reported.get(raw.symbol, [])
            if not quiet and dispatch_cutoff is not None and clock() >= dispatch_cutoff:
                log.warning("analyst %s not dispatched: past cutoff %s", raw.symbol, dispatch_cutoff)
                digest, model = degraded_digest(raw, raw.symbol, run_date, "deadline")
            elif not quiet and budget is not None and await budget.check() == "over":
                log.warning("analyst %s not dispatched: daily LLM budget reached", raw.symbol)
                digest, model = degraded_digest(raw, raw.symbol, run_date, "budget")
            elif deadline is None or quiet:
                digest, model, tokens_in, tokens_out = await analyze_symbol(
                    raw, run_date, llm, settings, shared, past
                )
            else:
                remaining = max(0.0, (deadline - clock()).total_seconds())
                try:
                    digest, model, tokens_in, tokens_out = await asyncio.wait_for(
                        analyze_symbol(raw, run_date, llm, settings, shared, past), timeout=remaining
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
        sector_codes,
        seen,
    )
    # Tasks start in this order and asyncio.Semaphore wakes waiters first-in first-out, so analyst calls are
    # dispatched in priority order and the budget cap cuts the lowest-priority tickers (D5).
    await asyncio.gather(*(one(raw) for raw in ordered))
    return out


def dispatch_order(
    raws: Sequence[RawTickerData],
    holdings: Sequence[Holding],
    run_date: date,
    settings: Settings,
    sector_codes: Collection[str] = frozenset(),
    seen: Mapping[str, Collection[str]] | None = None,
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
            not takes_quiet_shortcut(raw, run_date, settings, sector_codes, (seen or {}).get(raw.symbol, ())),
            -int(bool(raw.filings or raw.news or (settings.commentary_section_enabled and raw.commentary))),
            -len(holders.get(raw.symbol, ())),
            -(weight.get(raw.symbol, 0.0) if use_weights else 0.0),
            raw.symbol,
        )

    return sorted(raws, key=key)
