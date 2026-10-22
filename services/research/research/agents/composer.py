"""Stage 4: one brief per user.

PRD v0.5 (F8, F9): code builds each holding's four sections from the shared digests (fixed order, items by
importance, commentary only while COMMENTARY_SECTION_ENABLED is true); the model writes only the intro, the market summary,
the email teaser, the SMS teaser, the learning note, and optional re-wordings of item headlines and summaries.
Holding order is materiality-only in `format_only` and materiality x position weight in `goal_aware`.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Literal

from pydantic import ValidationError

from research.agents.claude_client import (
    DeadlineMissedError,
    LLMClient,
    LLMError,
    LLMRequest,
    execute,
    output_schema,
)
from research.agents.digest_utils import dumps, is_limited, is_unavailable
from research.agents.filing_changes import brief_items
from research.agents.filing_changes import evidence as filing_evidence
from research.agents.themes import build_themes
from research.agents.ticker_analyst import load_shared_context
from research.calendar_utils import brief_title
from research.config import PersonalizationMode, Settings
from research.db import Storage, StoredDigest, StoredFilingChange
from research.models import (
    EMAIL_TEASER_MAX,
    SECTION_KEYS,
    SMS_TEXT_MAX,
    Brief,
    BriefHolding,
    BriefItem,
    BriefSectionItem,
    BriefTheme,
    BriefUpcoming,
    ComposerOutput,
    Coverage,
    Holding,
    MarketDigest,
    MarketSection,
    Profile,
    SectionItem,
    TickerDigest,
)
from research.policy import (
    ADVICE_POLICY_FORMAT_ONLY,
    ADVICE_POLICY_GOAL_AWARE,
    COVERAGE_UNAVAILABLE_QUIET,
    LIMITED_COVERAGE_NOTE,
    PERSONAL_REFERENCE,
    clean_event,
)

log = logging.getLogger(__name__)

MAX_ITEMS = {"short": 3, "standard": 6}
# Items per section on the full brief page, by brief_length (Story 4.11).
MAX_SECTION_ITEMS = {"short": 2, "standard": 5}
MAX_WATCHLIST_ITEMS = 2
WATCHLIST_MIN_MATERIALITY = 3
UPCOMING_DAYS = 14
MAX_UPCOMING = 6
SMS_TARGET_CHARS = 200
# Story 4.15: the index moves come from our own quote feed (macro.index_quotes); the code-built line credits it, by
# MARKET_DATA_PROVIDER (QA L2).
MARKET_DATA_CREDITS = {"finnhub": "Finnhub", "stub": "test quotes"}

_COMMON_FIELD_RULES = f"""\
- `title`: use the exact title given in the request.
- `market.summary`: 1-3 sentences drawn from the market digest; `market.source_urls` from its sources. If the \
market digest has no sources, return an empty summary: code writes the index line from the quote data.
- `email_teaser`: 2-4 plain sentences (at most {EMAIL_TEASER_MAX} characters) saying which holdings have \
something new today, in the order given. No links, no disclaimer, no ratings, no advice. If nothing is new, \
say so in one sentence. It is the body of a short email that links to the full brief.
- `learning_note`: null when the request's `learning_note_enabled` is false. Otherwise one term from \
today's brief explained simply: always include one for beginners, include one for intermediate readers \
when a term deserves it, and use null for advanced readers unless a concept is genuinely unusual.
- `item_rewrites`: optional. Each holding item in the request has a `ref`. To shorten an item for the \
reader's length or make it plainer for their tone, return its `ref` with a new `headline` and `summary`. \
Keep the facts; never change what section an item is in, its importance, or its sources (code keeps \
those). A macro or sector item's `link_to_company` and a commentary item's `attribution` may be re-worded the \
same way (the attribution must still name the same source). Leave the list empty to use the digest wording.
- Holdings with `limited_coverage: true` have only collected facts (filings, headlines, price move) and \
no analyst explanation. Add no interpretation for them.
- `sms_text`: a plain-text teaser of at most {SMS_TARGET_CHARS} characters naming the one or two \
most important developments. No links, no emoji, no disclaimer (code appends those).
"""


def _writing_rules(policy: str) -> str:
    return f"""\
Writing rules:
- Match the reader's experience: define jargon for beginners, be more technical for advanced readers.
- `brief_length` "short" means about a two-minute read: bodies of at most two sentences. "standard" \
means about five minutes: bodies of two to four sentences.
- `tone` "plain" means everyday language; "detailed" means more numbers and context.
- Honor exclusions: do not discuss excluded topics beyond a one-sentence factual note when a featured \
item is mainly about one.
- Use only facts and URLs from the digests. Never invent numbers, events, or links.
- Attribute forecasts and opinions to their source ("analysts at X expect") and never state them as fact.
- Do not include disclaimers or sign-offs; code adds them.

Content policy (strict):
{policy}
Frame anything decision-like as questions an investor might research or discuss with a licensed \
professional.
"""


COMPOSER_SYSTEM_FORMAT_ONLY = f"""\
You write investingbrief.ai, a morning research brief about the securities a US retail investor follows. \
The brief is impersonal and educational: it explains what happened to those securities and the \
market, and why this kind of news can matter to long-term investors in general. It never tells the \
reader what to do and never refers to their personal circumstances, finances, or position sizes.

Each request gives you the reader's format preferences (experience, interests, exclusions, length, \
tone), the symbols they follow, the holdings with news (each with its research in four sections: Company, \
Sector & industry, Macro & policy, Market commentary, every item rated for importance to the company), a \
list of quiet symbols, and the day's market digest. Code lays out the full brief from those sections; you \
write the framing around them. The response format is enforced by a JSON schema.

Field rules:
{_COMMON_FIELD_RULES}\
- `intro`: 1-2 sentences of general educational context for today's most important development. Name the \
companies; never say "your holdings", "your portfolio", or anything else about the reader's own positions.

{_writing_rules(ADVICE_POLICY_FORMAT_ONLY)}"""

COMPOSER_SYSTEM_GOAL_AWARE = f"""\
You write investingbrief.ai, a personalized morning research brief for a US retail investor. The \
brief is educational: it explains what happened to the reader's holdings and the market, and why \
it may matter given the goals the reader told us. It never tells them what to do.

Each request gives you the reader's questionnaire answers, their holdings with portfolio weights, the \
holdings with news (each with its research in four sections, every item rated for importance to the \
company), a list of quiet holdings, and the day's market digest. Code lays out the full brief from those \
sections; you write the framing around them. The response format is enforced by a JSON schema.

Field rules:
{_COMMON_FIELD_RULES}\
- `intro`: 1-2 sentences connecting today's most important development to the reader's stated goals.
- `goal_notes`: for each featured holding, optionally one or two sentences relating it to the reader's \
stated goals, time horizon, or interests (for example what an income-focused investor might want to \
understand about a dividend change) without suggesting any action.

{_writing_rules(ADVICE_POLICY_GOAL_AWARE)}"""


def composer_system(mode: PersonalizationMode) -> str:
    return COMPOSER_SYSTEM_GOAL_AWARE if mode == "goal_aware" else COMPOSER_SYSTEM_FORMAT_ONLY


@dataclass
class WeightedHolding:
    symbol: str
    weight_pct: float
    shares: float | None
    market_value: float | None
    account_types: list[str]
    weight_source: Literal["weight_pct", "value", "equal"]


@dataclass
class Candidate:
    symbol: str
    weight_pct: float
    materiality: int
    score: float
    digest: TickerDigest
    is_watchlist: bool = False
    limited: bool = False


@dataclass
class ComposeContext:
    profile: Profile
    run_date: date
    title: str
    weights: list[WeightedHolding]
    featured: list[Candidate]
    quiet: list[str]
    upcoming: list[BriefUpcoming]
    market: MarketDigest | None
    mode: PersonalizationMode = "format_only"
    allowed_urls: set[str] = field(default_factory=set)
    market_urls: set[str] = field(default_factory=set)
    # Held symbols with a "coverage unavailable" digest or no digest row (CONTRACTS §degraded-digests).
    coverage_unavailable: list[str] = field(default_factory=list)
    learning_note_enabled: bool = True
    # PRD v0.5: every held symbol's four sections, in brief order (built by code), and the commentary gate.
    holdings: list[BriefHolding] = field(default_factory=list)
    commentary_visible: bool = False
    # Four-section views of featured watchlist-only names (they appear in the deprecated `items` only).
    watch_holdings: dict[str, BriefHolding] = field(default_factory=dict)
    # Every digest behind the brief (all holdings plus featured watchlist names), commentary removed while switched
    # off: the reviewer's and rewriter's evidence (QA S2).
    evidence_digests: dict[str, TickerDigest] = field(default_factory=dict)
    # Story 11.1: connect-the-dots lines built by code from the digest wording (before any re-wording), only for readers
    # the THEMES_* switches allow. Review empties it when a theme fails (AC4).
    themes: list[BriefTheme] = field(default_factory=list)
    # Story 8.2: the stored filing-change summaries behind this reader's filing items (reviewer and rewriter evidence).
    evidence_filing_changes: list[dict[str, Any]] = field(default_factory=list)
    # Story 4.15: who the code-built market line credits for the index quotes (from MARKET_DATA_PROVIDER).
    market_data_credit: str = "Finnhub"


def learning_note_enabled(profile: Profile) -> bool:
    """front-end-spec §5.2 / Story 4.1 AC3: glossary help only when `chat_glossary` is on or the reader is a
    beginner. `finalize_brief` enforces it; the prompt flag just tells the model not to write one."""
    q = profile.questionnaire
    return q.chat_glossary or q.experience == "beginner"


def derive_weights(holdings: Sequence[Holding], prices: dict[str, float | None]) -> list[WeightedHolding]:
    """Portfolio weights per symbol.

    Explicit weight_pct wins. Holdings with shares are valued at the latest price and share whatever
    weight explicit entries leave over. Holdings with neither get an equal 1/n slot. Result sums to 100.
    """
    grouped: dict[str, list[Holding]] = defaultdict(list)
    for h in holdings:
        grouped[h.symbol.upper()].append(h)
    n = len(grouped)
    if n == 0:
        return []

    explicit: dict[str, float] = {}
    valued: dict[str, float] = {}
    shares_by: dict[str, float | None] = {}
    unknown: list[str] = []
    for symbol, rows in grouped.items():
        pcts = [r.weight_pct for r in rows if r.weight_pct is not None]
        share_counts = [r.shares for r in rows if r.shares is not None]
        shares_by[symbol] = sum(share_counts) if share_counts else None
        price = prices.get(symbol)
        if pcts:
            explicit[symbol] = sum(pcts)
        elif share_counts and price:
            valued[symbol] = sum(share_counts) * price
        else:
            unknown.append(symbol)

    raw: dict[str, float] = dict(explicit)
    remaining = max(0.0, 100.0 - sum(explicit.values()))
    if valued:
        unknown_each = 100.0 / n
        pool = max(0.0, remaining - unknown_each * len(unknown))
        total_value = sum(valued.values())
        for symbol, value in valued.items():
            raw[symbol] = pool * value / total_value if total_value else 0.0
    else:
        unknown_each = remaining / len(unknown) if unknown else 0.0
    for symbol in unknown:
        raw[symbol] = unknown_each

    total = sum(raw.values())
    out: list[WeightedHolding] = []
    for symbol, rows in grouped.items():
        weight = raw[symbol] * 100.0 / total if total else 100.0 / n
        source: Literal["weight_pct", "value", "equal"] = (
            "weight_pct" if symbol in explicit else "value" if symbol in valued else "equal"
        )
        out.append(
            WeightedHolding(
                symbol=symbol,
                weight_pct=round(weight, 2),
                shares=shares_by[symbol],
                market_value=round(valued[symbol], 2) if symbol in valued else None,
                account_types=sorted({r.account_type for r in rows}),
                weight_source=source,
            )
        )
    return sorted(out, key=lambda w: (-w.weight_pct, w.symbol))


def rank_candidates(
    weights: Sequence[WeightedHolding],
    digests: dict[str, TickerDigest],
    watchlist: Sequence[str] = (),
    *,
    mode: PersonalizationMode,
) -> list[Candidate]:
    """Holdings with news, then notable watchlist names.

    goal_aware ranks holdings by materiality x position weight; format_only by materiality alone, so
    holdings decide which symbols appear but not their order.
    """
    held = {w.symbol for w in weights}
    holdings = [
        Candidate(
            w.symbol,
            w.weight_pct,
            d.materiality,
            round(d.materiality * w.weight_pct, 4) if mode == "goal_aware" else float(d.materiality),
            d,
        )
        for w in weights
        if (d := digests.get(w.symbol)) and d.materiality > 0
    ]
    holdings.sort(key=lambda c: (-c.score, -c.materiality, c.symbol))
    watch = [
        Candidate(s, 0.0, d.materiality, 0.0, d, is_watchlist=True)
        for s in dict.fromkeys(x.upper() for x in watchlist)
        if s not in held and (d := digests.get(s)) and d.materiality >= WATCHLIST_MIN_MATERIALITY
    ]
    watch.sort(key=lambda c: (-c.materiality, c.symbol))
    return holdings + watch


def select_featured(candidates: Sequence[Candidate], brief_length: str) -> list[Candidate]:
    cap = MAX_ITEMS.get(brief_length, MAX_ITEMS["standard"])
    held = [c for c in candidates if not c.is_watchlist][:cap]
    room = min(MAX_WATCHLIST_ITEMS, cap - len(held))
    watch = [c for c in candidates if c.is_watchlist][: max(0, room)]
    return held + watch


def upcoming_events(
    digests: dict[str, TickerDigest], symbols: Sequence[str], run_date: date
) -> list[BriefUpcoming]:
    """Story 4.15: an estimate clause (\"consensus EPS ...\") is removed by code; it has no source of its own."""
    horizon = (run_date + timedelta(days=UPCOMING_DAYS)).isoformat()
    events = {
        (u.date, s, event): BriefUpcoming(date=u.date, symbol=s, event=event)
        for s in symbols
        if (d := digests.get(s))
        for u in d.upcoming
        if run_date.isoformat() <= u.date <= horizon and (event := clean_event(u.event))
    }
    return sorted(events.values(), key=lambda e: (e.date, e.symbol))[:MAX_UPCOMING]


def _sorted_items(items: Sequence[SectionItem]) -> list[SectionItem]:
    """Importance desc (null last), then newest first (docs/CONTRACTS.md#brief)."""
    by_date = sorted(items, key=lambda it: it.published_at or "", reverse=True)
    return sorted(by_date, key=lambda it: -(it.importance or 0))


def brief_holding(
    symbol: str,
    stored: StoredDigest | None,
    *,
    commentary_visible: bool,
    max_items: int,
    filing_items: Sequence[BriefSectionItem] = (),
) -> BriefHolding:
    """One holding's four sections for this reader (docs/CONTRACTS.md#brief, #four-sections, #degraded-digests).

    Code copies every item from the digest. All four keys are always present; while commentary is switched off
    (COMMENTARY_SECTION_ENABLED=false) its list stays empty for every reader (founder decision 2026-10-01).

    `filing_items` (Story 8.2, only for readers the FILING_CHANGES_* switches allow) go first in Company, ahead of the
    digest's items, and count toward its item limit."""
    keys = [k for k in SECTION_KEYS if k != "commentary" or commentary_visible]
    empty: dict[str, list[BriefSectionItem]] = {k: [] for k in SECTION_KEYS}
    if filing_items:
        holding = _brief_holding(symbol, stored, keys, empty, max_items)
        company = [*filing_items, *holding.sections["company"]][:max_items]
        visible = [
            item for key, items in holding.sections.items() if key != "company" for item in items
        ] + company
        coverage = holding.coverage if holding.coverage in ("limited", "full") else "full"
        materiality = (
            max(holding.materiality, *(i.importance or 0 for i in filing_items))
            if coverage == "limited"
            else max((i.importance or 0 for i in visible), default=0)
        )
        return holding.model_copy(
            update={
                "sections": holding.sections | {"company": company},
                "coverage": coverage,
                "materiality": materiality,
            }
        )
    return _brief_holding(symbol, stored, keys, empty, max_items)


def _brief_holding(
    symbol: str,
    stored: StoredDigest | None,
    keys: Sequence[str],
    empty: dict[str, list[BriefSectionItem]],
    max_items: int,
) -> BriefHolding:
    if stored is None or is_unavailable(stored.model):
        d0 = stored.digest if stored else None
        return BriefHolding(
            symbol=symbol,
            materiality=0,
            coverage="unavailable",
            fundamentals=d0.fundamentals if d0 else None,
            quote=d0.quote if d0 else None,
            technicals=d0.technicals if d0 else None,
            sections=empty,
        )
    d = stored.digest
    urls = {s.id: s.url for s in d.sources}
    sections = dict(empty)
    for key in keys:
        sections[key] = [
            BriefSectionItem(
                headline=item.headline,
                summary=item.summary,
                importance=item.importance,
                category=item.category,
                link_to_company=item.link_to_company,
                attribution=item.attribution,
                source_urls=[urls[i] for i in item.source_ids if i in urls],
                published_at=item.published_at,
                event_date=item.event_date,  # Story 4.13: copied by code; the composer never writes it
            )
            for item in _sorted_items(getattr(d.sections, key))
        ][:max_items]
    legacy = not any(d.sections.items()) and bool(d.developments)
    if legacy:
        # A digest written before v0.5 has only `developments`: show them as unrated Company items.
        sections["company"] = [
            BriefSectionItem(
                headline=dev.title,
                summary=dev.what_happened,
                importance=None,
                category=dev.category,
                source_urls=[urls[i] for i in dev.source_ids if i in urls],
            )
            for dev in d.developments
        ][:max_items]
    visible = [item for items in sections.values() for item in items]
    coverage: Coverage
    if is_limited(stored.model):
        coverage, materiality = "limited", d.materiality  # degraded digests keep their own materiality rule
    elif legacy:
        coverage, materiality = "full", d.materiality
    elif visible:
        coverage, materiality = "full", max((i.importance or 0 for i in visible), default=0)
    else:
        coverage, materiality = "quiet", 0  # nothing to show today: "Nothing new"
    return BriefHolding(
        symbol=symbol,
        materiality=materiality,
        coverage=coverage,
        fundamentals=d.fundamentals,
        quote=d.quote,
        technicals=d.technicals,
        sections=sections,
    )


def build_context(
    storage: Storage,
    profile: Profile,
    run_date: date,
    *,
    mode: PersonalizationMode,
    commentary_visible: bool = False,
    filing_changes: dict[str, list[StoredFilingChange]] | None = None,
) -> ComposeContext | None:
    """`filing_changes` (Story 8.2): ready summaries for this brief's date, by symbol; only passed for readers the
    FILING_CHANGES_* switches allow. Held symbols only, never watchlist names."""
    holdings = storage.list_holdings([profile.user_id])
    if not holdings:
        return None
    watchlist = [w.symbol.upper() for w in storage.list_watchlist([profile.user_id])]
    symbols = sorted({h.symbol.upper() for h in holdings} | set(watchlist))
    raw = storage.get_raw_ticker_data(run_date, symbols)
    prices = {s: (r.quote.price if r.quote else None) for s, r in raw.items()}
    stored = storage.get_ticker_digests(run_date, symbols)
    max_items = MAX_SECTION_ITEMS.get(profile.questionnaire.brief_length, MAX_SECTION_ITEMS["standard"])
    held = {h.symbol.upper() for h in holdings}
    changes = {s: rows for s, rows in (filing_changes or {}).items() if s in held}
    filing_items = {s: brief_items(rows, run_date) for s, rows in changes.items()}
    views = {
        s: brief_holding(
            s,
            stored.get(s),
            commentary_visible=commentary_visible,
            max_items=max_items,
            filing_items=filing_items.get(s, ()),
        )
        for s in symbols
    }
    # Decisions use the model tag only, never headlines. Ranking uses what this reader can see (FR18, D20).
    unavailable = {s for s, v in views.items() if v.coverage == "unavailable"}
    limited = {s for s, v in views.items() if v.coverage == "limited"}
    digests = {
        s: d.digest.model_copy(
            update={"materiality": views[s].materiality} | _filing_headline(d.digest, filing_items)
        )
        for s, d in stored.items()
        if s not in unavailable
    }
    weights = derive_weights(holdings, prices)
    candidates = rank_candidates(weights, digests, watchlist, mode=mode)
    for candidate in candidates:
        candidate.limited = candidate.symbol in limited
    featured = select_featured(candidates, profile.questionnaire.brief_length)
    featured_symbols = {c.symbol for c in featured}
    coverage_unavailable = [w.symbol for w in weights if w.symbol not in digests]
    quiet = [w.symbol for w in weights if (d := digests.get(w.symbol)) is not None and d.materiality == 0]
    if mode == "format_only":
        quiet.sort()
        coverage_unavailable.sort()
    # Holding order (FR18): every held symbol with news by the candidate ranking, then quiet, then unavailable.
    ranked_held = [c.symbol for c in candidates if not c.is_watchlist]
    ordered = ranked_held + quiet + coverage_unavailable
    stored_market = storage.get_market_digest(run_date)
    market = stored_market.digest if stored_market else None
    market_urls = {s.url for s in market.sources} if market else set()
    held_views = [views[s] for s in ordered]
    item_urls = {u for v in held_views for items in v.sections.values() for i in items for u in i.source_urls}
    allowed = {src.url for c in featured for src in c.digest.sources} | market_urls | item_urls
    return ComposeContext(
        profile=profile,
        run_date=run_date,
        title=brief_title(run_date),
        weights=weights,
        featured=featured,
        quiet=quiet,
        upcoming=upcoming_events(digests, [w.symbol for w in weights] + sorted(featured_symbols), run_date),
        market=market,
        mode=mode,
        allowed_urls=allowed,
        market_urls=market_urls,
        coverage_unavailable=coverage_unavailable,
        learning_note_enabled=learning_note_enabled(profile),
        holdings=held_views,
        commentary_visible=commentary_visible,
        watch_holdings={c.symbol: views[c.symbol] for c in featured if c.is_watchlist},
        evidence_digests={
            s: (
                d
                if commentary_visible
                else d.model_copy(update={"sections": d.sections.model_copy(update={"commentary": []})})
            )
            for s in [h.symbol for h in held_views] + [c.symbol for c in featured if c.is_watchlist]
            if (d := digests.get(s)) is not None
        },
        evidence_filing_changes=[e for rows in changes.values() for e in filing_evidence(rows)],
    )


def _filing_headline(digest: TickerDigest, filing_items: dict[str, list[BriefSectionItem]]) -> dict[str, str]:
    """A quiet digest's "No notable news" headline would contradict a filing item; the composer sees the item's
    headline instead (Story 8.2)."""
    items = filing_items.get(digest.symbol)
    if items and digest.materiality == 0:
        return {"headline": items[0].headline}
    return {}


def context_for(
    storage: Storage, profile: Profile, run_date: date, settings: Settings
) -> ComposeContext | None:
    """`build_context` with the mode and the commentary switch (FR44: the same for every reader) from settings, the
    filing-change summaries when the FILING_CHANGES_* switches allow this reader (Story 8.2, F30), and the
    connect-the-dots themes when the THEMES_* switches allow this reader (Story 11.1, F30)."""
    filing_changes = None
    if settings.feature_visible_to("filing_changes", profile.email):
        symbols = [h.symbol.upper() for h in storage.list_holdings([profile.user_id])]
        filing_changes = storage.get_filing_changes(run_date, symbols) if symbols else {}
    ctx = build_context(
        storage,
        profile,
        run_date,
        mode=settings.personalization_mode,
        commentary_visible=settings.commentary_section_enabled,
        filing_changes=filing_changes,
    )
    if ctx is not None and settings.feature_visible_to("themes", profile.email):
        ctx.themes = build_themes(ctx.holdings, load_shared_context(storage, run_date, settings))
    if ctx is not None:
        ctx.market_data_credit = MARKET_DATA_CREDITS.get(
            settings.market_data_provider, settings.market_data_provider
        )
    return ctx


def _reader_profile(profile: Profile, mode: PersonalizationMode) -> dict[str, Any]:
    q = profile.questionnaire
    prefs: dict[str, Any] = {
        "learning_note_enabled": learning_note_enabled(profile),
        "experience": q.experience,
        "account_types": q.account_types,
        "interests": q.interests,
        "exclusions": q.exclusions,
        "brief_length": q.brief_length,
        "tone": q.tone,
    }
    if mode == "goal_aware":
        prefs |= {
            "goals": q.goals or [],
            "specific_target": q.specific_target.model_dump() if q.specific_target else None,
            "time_horizon": q.time_horizon,
            "risk_score_1_to_5": q.risk_score,
            "reaction_to_20pct_drop": q.drawdown_reaction,
        }
    return prefs


def compose_request(ctx: ComposeContext, settings: Settings) -> LLMRequest:
    goal_aware = ctx.mode == "goal_aware"
    if goal_aware:
        holdings: list[Any] = [
            {"symbol": w.symbol, "weight_pct": w.weight_pct, "account_types": w.account_types}
            for w in ctx.weights
        ]
    else:
        holdings = sorted(w.symbol for w in ctx.weights)
    views = {h.symbol: h for h in ctx.holdings} | ctx.watch_holdings
    featured = []
    for i, c in enumerate(ctx.featured):
        view = views[c.symbol]
        entry: dict[str, Any] = {
            "rank": i + 1,
            "symbol": c.symbol,
            "on_watchlist_only": c.is_watchlist,
            "materiality": c.materiality,
            "limited_coverage": c.limited,
            "headline": c.digest.headline,
            "price_context": c.digest.price_context,
            # Commentary is an empty list while COMMENTARY_SECTION_ENABLED is false (FR44).
            "sections": {
                key: [
                    {"ref": f"{c.symbol}.{key}.{n}"} | item.model_dump(mode="json", exclude={"category"})
                    for n, item in enumerate(items)
                ]
                for key, items in view.sections.items()
            },
        }
        if goal_aware:
            entry["portfolio_weight_pct"] = c.weight_pct
        featured.append(entry)
    profile_tag = "reader_profile" if goal_aware else "format_preferences"
    user = (
        f"Brief date: {ctx.run_date.isoformat()} ({ctx.run_date.strftime('%A')})\n"
        f"Title (use exactly): {ctx.title}\n\n"
        f"<{profile_tag}>\n{dumps(_reader_profile(ctx.profile, ctx.mode))}\n</{profile_tag}>\n\n"
        f"<holdings>\n{dumps(holdings)}\n</holdings>\n\n"
        f"<featured_developments>\n{dumps(featured)}\n</featured_developments>\n\n"
        f"<quiet_holdings>{', '.join(ctx.quiet) or 'none'}</quiet_holdings>\n\n"
        f"<market_digest>\n{dumps(ctx.market.model_dump(mode='json')) if ctx.market else 'unavailable'}\n</market_digest>"
    )
    if not ctx.featured:
        user += (
            "\n\nNo holdings have notable news today: keep the brief short, and say so in the email teaser."
        )
    return LLMRequest(
        model=settings.model_composer,
        system=composer_system(ctx.mode),
        user=user,
        max_tokens=settings.max_tokens_composer,
        effort=settings.effort_composer,
        output_schema=output_schema(ComposerOutput),
        user_id=ctx.profile.user_id,
    )


def _trim(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[: limit - 3].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "..."


Rewrite = dict[str, str | None]


def _rewritten(item: BriefSectionItem, key: str, new: Rewrite) -> BriefSectionItem:
    """Wording only. Section, importance, category, and sources never change (FR18, Story 4.11 AC1). The link text can
    change on macro/sector items (never to empty), and the attribution text on commentary only if it still names the
    original source (QA S3)."""
    update: dict[str, str] = {}
    headline, summary = (new.get("headline") or "").strip(), (new.get("summary") or "").strip()
    if headline and summary:
        update |= {"headline": _trim(headline, 200), "summary": _trim(summary, 600)}
    link = (new.get("link_to_company") or "").strip()
    if link and key in ("macro", "sector"):
        update["link_to_company"] = _trim(link, 300)
    credit = (new.get("attribution") or "").strip()
    original = item.attribution.strip().lower()
    if credit and key == "commentary" and original and original in credit.lower():
        update["attribution"] = _trim(credit, 120)
    return item.model_copy(update=update) if update else item


Identity = tuple[str, int | None, tuple[str, ...]]


def item_identity(item: BriefSectionItem) -> Identity:
    """The code-owned fields no re-wording can change. They tie a ref to the same digest item (QA L3)."""
    return (item.category, item.importance, tuple(item.source_urls))


def apply_rewrites(
    holdings: Sequence[BriefHolding],
    rewrites: dict[str, Rewrite],
    expected: dict[str, Identity] | None = None,
) -> list[BriefHolding]:
    """Refs are positions (`SYMBOL.section.n`). With `expected` (the refs of the brief being revised), a rewrite is
    applied only when the item now at that position is the same item the ref named in that brief. If analyze was
    rerun between compose and review, the items can move; a ref that no longer matches is skipped, so a new
    wording never lands on a different item's sources (QA L3). The re-review then checks the whole brief."""
    out = []
    for h in holdings:
        sections = {}
        for key, items in h.sections.items():
            sections[key] = []
            for n, item in enumerate(items):
                ref = f"{h.symbol}.{key}.{n}"
                new = rewrites.get(ref)
                if new and expected is not None and expected.get(ref) != item_identity(item):
                    log.warning("rewrite: skipped %s, the item changed since the brief was composed", ref)
                    new = None
                sections[key].append(_rewritten(item, key, new) if new else item)
        out.append(h.model_copy(update={"sections": sections}))
    return out


def top_item(view: BriefHolding) -> BriefSectionItem | None:
    """Highest importance across the sections (section order breaks ties); null ratings count as 0."""
    items = [item for items in view.sections.values() for item in items]
    return max(items, key=lambda i: i.importance or 0) if items else None


def has_news(view: BriefHolding) -> bool:
    return view.coverage in ("full", "limited") and top_item(view) is not None


def _names(symbols: Sequence[str], shown: int = 3) -> str:
    if len(symbols) > shown:
        return ", ".join(symbols[:shown]) + f" and {len(symbols) - shown} more"
    return symbols[0] if len(symbols) == 1 else ", ".join(symbols[:-1]) + " and " + symbols[-1]


def news_symbols(brief: Brief) -> list[str]:
    """The holdings with an item in this brief, highest importance first (briefs before v0.5: the featured items)."""
    if brief.holdings:
        news = sorted((h for h in brief.holdings if has_news(h)), key=lambda h: -h.materiality)
        return [h.symbol for h in news]
    return list(dict.fromkeys(item.symbol for item in brief.items))


def code_intro(brief: Brief) -> str:
    """Story 4.14 AC3 / 4.15: the intro built by code. Impersonal: it names symbols, never "your holdings"."""
    symbols = news_symbols(brief)
    if not symbols:
        return "Today's brief has no new company news."
    return f"Today's brief has news on {_names(symbols)}."


def code_market_summary(market: MarketDigest | None, credit: str = "Finnhub") -> str:
    """Story 4.15 AC4: the market line built by code from the index quotes, credited to their source. "" when there
    are no quotes (the web page hides an empty market overview; the email doesn't show it)."""
    if market is None or not market.indices:
        return ""
    moves = ", ".join(f"{m.name} {m.change_pct:+.2f}%" for m in market.indices)
    return f"Latest session moves for major index funds (quote data: {credit}): {moves}."


def safe_market(market: MarketSection, ctx: ComposeContext) -> MarketSection:
    """Story 4.15 AC4: only the market digest's own URLs count; a summary citing none of them is replaced by the
    code-built, credited index line."""
    urls = [u for u in dict.fromkeys(market.source_urls) if u in ctx.market_urls]
    if not urls:
        return MarketSection(summary=code_market_summary(ctx.market, ctx.market_data_credit), source_urls=[])
    return market.model_copy(update={"source_urls": urls})


def safe_intro(brief: Brief, ctx: ComposeContext) -> Brief:
    """Story 4.15 AC4: in format_only, an empty intro or one about "your holdings" is replaced by the code intro."""
    if ctx.mode == "format_only" and (not brief.intro.strip() or PERSONAL_REFERENCE.search(brief.intro)):
        return brief.model_copy(update={"intro": code_intro(brief)})
    return brief


def code_teaser(holdings: Sequence[BriefHolding]) -> str:
    symbols = [h.symbol for h in holdings if has_news(h)]
    if not symbols:
        return "No new company news today. The full brief has the market overview."
    shown = symbols[:5]
    names = shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]
    more = f" and {len(symbols) - 5} more" if len(symbols) > 5 else ""
    return f"Something new today for {names}{more}. Your full brief has the details, section by section."


def finalize_brief(output: ComposerOutput | Brief, ctx: ComposeContext, base: Brief | None = None) -> Brief:
    """Apply everything code owns: title, holdings and their sections, order, quiet list, upcoming, deprecated
    `items`, URL hygiene, teaser and SMS length. `base` (a rewrite's input brief) keeps its earlier re-wordings."""
    rewrites: dict[str, Rewrite] = {}
    expected: dict[str, Identity] | None = None
    if base is not None:
        expected = {}
        for h in base.holdings:
            for key, items in h.sections.items():
                for n, item in enumerate(items):
                    ref = f"{h.symbol}.{key}.{n}"
                    rewrites[ref] = item.model_dump(
                        include={"headline", "summary", "link_to_company", "attribution"}
                    )
                    expected[ref] = item_identity(item)
    for rw in getattr(output, "item_rewrites", []):
        ref = rw.ref.strip()
        merged = dict(rewrites.get(ref, {}))
        merged |= {k: v for k, v in rw.model_dump(exclude={"ref"}).items() if v is not None}
        rewrites[ref] = merged
    holdings = apply_rewrites(ctx.holdings, rewrites, expected)
    views = {h.symbol: h for h in holdings} | apply_rewrites_map(ctx.watch_holdings, rewrites, expected)

    goal_notes = {n.symbol.upper(): n.text for n in getattr(output, "goal_notes", [])}
    items: list[BriefItem] = []
    for c in ctx.featured:
        view = views.get(c.symbol)
        top = top_item(view) if view else None
        if top is None or not top.source_urls:
            continue
        body = top.summary
        if c.limited and not body.startswith(LIMITED_COVERAGE_NOTE):
            body = f"{LIMITED_COVERAGE_NOTE} {body}".strip()
        items.append(
            BriefItem(
                symbol=c.symbol,
                headline=top.headline,
                body=body,
                relevance_to_goals=goal_notes.get(c.symbol, "") if ctx.mode == "goal_aware" else "",
                materiality=c.materiality,
                source_urls=list(dict.fromkeys(top.source_urls)),
                published_at=top.published_at,
                event_date=top.event_date,
            )
        )
    teaser = _trim(getattr(output, "email_teaser", "") or "", EMAIL_TEASER_MAX) or code_teaser(holdings)
    brief = Brief(
        title=ctx.title,
        intro=output.intro,
        market=safe_market(output.market, ctx),
        items=items,
        quiet_holdings=ctx.quiet
        + [COVERAGE_UNAVAILABLE_QUIET.format(symbol=s) for s in ctx.coverage_unavailable],
        upcoming=ctx.upcoming,
        learning_note=output.learning_note if ctx.learning_note_enabled else None,
        sms_text=_trim(output.sms_text, SMS_TEXT_MAX),
        email_teaser=teaser,
        holdings=holdings,
        themes=ctx.themes,
    )
    return safe_intro(brief, ctx)


def apply_rewrites_map(
    views: dict[str, BriefHolding], rewrites: dict[str, Rewrite], expected: dict[str, Identity] | None = None
) -> dict[str, BriefHolding]:
    return {h.symbol: h for h in apply_rewrites(list(views.values()), rewrites, expected)}


def _record_compose_failure(storage: Storage, ctx: ComposeContext, exc: Exception) -> None:
    """A brief row with status 'failed' and the reason, so ops can see the miss and a rerun retries it."""
    reason = "deadline_missed" if isinstance(exc, DeadlineMissedError) else "compose_error"
    log.error("compose %s for %s: %s", reason, ctx.profile.user_id, exc)
    record = storage.upsert_brief(ctx.profile.user_id, ctx.run_date, title=ctx.title, items={})
    storage.update_brief(
        record.id,
        status="failed",
        review_notes={"compose_failure": reason, "detail": getattr(exc, "detail", "") or str(exc)},
    )


def compose_custom_id(user_id: str) -> str:
    return f"compose-{user_id}"


async def compose(
    storage: Storage,
    llm: LLMClient,
    settings: Settings,
    run_date: date,
    profiles: Sequence[Profile],
    *,
    use_batch: bool = True,
    force: bool = False,
    deadline: datetime | None = None,
) -> dict[str, Brief]:
    """`deadline` is the compose stage deadline (06:15 ET in production); None for manual runs."""
    contexts: dict[str, ComposeContext] = {}
    reqs: dict[str, LLMRequest] = {}
    for profile in profiles:
        existing = storage.get_brief(profile.user_id, run_date)
        if existing and existing.status != "failed" and not force:
            log.info(
                "compose: brief exists for %s on %s (status=%s)", profile.user_id, run_date, existing.status
            )
            continue
        ctx = context_for(storage, profile, run_date, settings)
        if ctx is None:
            log.info("compose: %s has no holdings; skipping", profile.user_id)
            continue
        cid = compose_custom_id(profile.user_id)
        contexts[cid] = ctx
        reqs[cid] = compose_request(ctx, settings)

    results = await execute(
        llm,
        reqs,
        use_batch=use_batch,
        tag="compose",
        deadline=deadline,
    )
    out: dict[str, Brief] = {}
    for cid, result in results.items():
        ctx = contexts[cid]
        try:
            if isinstance(result, LLMError):
                raise result
            brief = finalize_brief(result.parse(ComposerOutput), ctx)
        except (LLMError, ValidationError) as exc:
            _record_compose_failure(storage, ctx, exc)
            continue
        storage.upsert_brief(
            ctx.profile.user_id, run_date, title=brief.title, items=brief.model_dump(mode="json")
        )
        out[ctx.profile.user_id] = brief
    if any(c.themes for c in contexts.values()):
        # Story 11.1 AC6: the theme rate (no model tokens: themes are built by code).
        log.info(
            "compose: %d of %d briefs carry a theme", sum(bool(b.themes) for b in out.values()), len(out)
        )
    return out
