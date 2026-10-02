"""Stage 4: one personalized brief per user, ranked by materiality x position weight."""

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
from research.calendar_utils import brief_title
from research.config import PersonalizationMode, Settings
from research.db import Storage
from research.models import (
    SMS_TEXT_MAX,
    Brief,
    BriefUpcoming,
    Holding,
    MarketDigest,
    Profile,
    TickerDigest,
)
from research.policy import (
    ADVICE_POLICY_FORMAT_ONLY,
    ADVICE_POLICY_GOAL_AWARE,
    COVERAGE_UNAVAILABLE_QUIET,
    LIMITED_COVERAGE_NOTE,
)

log = logging.getLogger(__name__)

MAX_ITEMS = {"short": 3, "standard": 6}
MAX_WATCHLIST_ITEMS = 2
WATCHLIST_MIN_MATERIALITY = 3
UPCOMING_DAYS = 14
MAX_UPCOMING = 6
SMS_TARGET_CHARS = 200

_COMMON_FIELD_RULES = f"""\
- `title`: use the exact title given in the request.
- `market.summary`: 1-3 sentences drawn from the market digest; `market.source_urls` from its sources.
- `quiet_holdings` and `upcoming`: return empty lists; code fills them in.
- `learning_note`: null when the request's `learning_note_enabled` is false. Otherwise one term from \
today's brief explained simply: always include one for beginners, include one for intermediate readers \
when a term deserves it, and use null for advanced readers unless a concept is genuinely unusual.
- Featured entries with `limited_coverage: true` have only collected facts (filings, headlines, price \
move) and no analyst explanation. Keep those items to the collected facts and add no interpretation.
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
You write Investing Brief, a morning research brief about the securities a US retail investor follows. \
The brief is impersonal and educational: it explains what happened to those securities and the \
market, and why this kind of news can matter to long-term investors in general. It never tells the \
reader what to do and never refers to their personal circumstances, finances, or position sizes.

Each request gives you the reader's format preferences (experience, interests, exclusions, length, \
tone), the symbols they follow, research digests for symbols with news ranked by materiality, a list \
of quiet symbols, and the day's market digest. The response format is enforced by a JSON schema.

Field rules:
{_COMMON_FIELD_RULES}\
- `intro`: 1-2 sentences of general educational context for today's most important development.
- `items`: one per featured development, in the order given (ranked by materiality). `headline` is \
one neutral line. `body` explains what happened and why this kind of news can matter to long-term \
investors in general. Leave the per-item personal relevance field empty. `materiality` copies the \
digest's score. `source_urls` lists the URLs from that digest's sources that support the item.

{_writing_rules(ADVICE_POLICY_FORMAT_ONLY)}"""

COMPOSER_SYSTEM_GOAL_AWARE = f"""\
You write Investing Brief, a personalized morning research brief for a US retail investor. The \
brief is educational: it explains what happened to the reader's holdings and the market, and why \
it may matter given the goals the reader told us. It never tells them what to do.

Each request gives you the reader's questionnaire answers, their holdings with portfolio weights, \
ranked research digests for holdings with news, a list of quiet holdings, and the day's market digest. \
The response format is enforced by a JSON schema.

Field rules:
{_COMMON_FIELD_RULES}\
- `intro`: 1-2 sentences connecting today's most important development to the reader's stated goals.
- `items`: one per featured development, in the order given (it is already ranked by materiality \
times position size). `headline` is one neutral line. `body` explains what happened and why it may \
matter. `relevance_to_goals` relates it to the reader's stated goals, time horizon, or interests in \
one or two sentences (for example what an income-focused investor might want to understand about a \
dividend change) without suggesting any action. `materiality` copies the digest's score. \
`source_urls` lists the URLs from that digest's sources that support the item.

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
    horizon = (run_date + timedelta(days=UPCOMING_DAYS)).isoformat()
    events = {
        (u.date, s, u.event): BriefUpcoming(date=u.date, symbol=s, event=u.event)
        for s in symbols
        if (d := digests.get(s))
        for u in d.upcoming
        if run_date.isoformat() <= u.date <= horizon
    }
    return sorted(events.values(), key=lambda e: (e.date, e.symbol))[:MAX_UPCOMING]


def build_context(
    storage: Storage, profile: Profile, run_date: date, *, mode: PersonalizationMode
) -> ComposeContext | None:
    holdings = storage.list_holdings([profile.user_id])
    if not holdings:
        return None
    watchlist = [w.symbol.upper() for w in storage.list_watchlist([profile.user_id])]
    symbols = sorted({h.symbol.upper() for h in holdings} | set(watchlist))
    raw = storage.get_raw_ticker_data(run_date, symbols)
    prices = {s: (r.quote.price if r.quote else None) for s, r in raw.items()}
    stored = storage.get_ticker_digests(run_date, symbols)
    # Decisions use the model tag only, never headlines.
    unavailable = {s for s, d in stored.items() if is_unavailable(d.model)}
    limited = {s for s, d in stored.items() if is_limited(d.model)}
    digests = {s: d.digest for s, d in stored.items() if s not in unavailable}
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
    stored_market = storage.get_market_digest(run_date)
    market = stored_market.digest if stored_market else None
    market_urls = {s.url for s in market.sources} if market else set()
    allowed = {src.url for c in featured for src in c.digest.sources} | market_urls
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
    )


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
    featured = []
    for i, c in enumerate(ctx.featured):
        entry: dict[str, Any] = {
            "rank": i + 1,
            "symbol": c.symbol,
            "on_watchlist_only": c.is_watchlist,
            "materiality": c.materiality,
            "limited_coverage": c.limited,
            # Market commentary stays out until the per-user gate (FR44, Story 4.11) is in the composer.
            "digest": c.digest.model_dump(mode="json", exclude={"sections": {"commentary"}}),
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
            "\n\nNo holdings have notable news today: return an empty items list and keep the brief short."
        )
    return LLMRequest(
        model=settings.model_composer,
        system=composer_system(ctx.mode),
        user=user,
        max_tokens=settings.max_tokens_composer,
        effort=settings.effort_composer,
        output_schema=output_schema(Brief),
        user_id=ctx.profile.user_id,
    )


def _trim(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    cut = text[: limit - 3].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "..."


def finalize_brief(brief: Brief, ctx: ComposeContext) -> Brief:
    """Apply everything code owns: title, ranking order, quiet list, upcoming, URL hygiene, SMS length."""
    order = {c.symbol: i for i, c in enumerate(ctx.featured)}
    materiality = {c.symbol: c.materiality for c in ctx.featured}
    limited = {c.symbol for c in ctx.featured if c.limited}
    items = {}
    for item in brief.items:
        symbol = item.symbol.upper()
        if symbol not in order or symbol in items:
            continue
        urls = [u for u in dict.fromkeys(item.source_urls) if u in ctx.allowed_urls]
        update: dict[str, Any] = {"symbol": symbol, "materiality": materiality[symbol], "source_urls": urls}
        if ctx.mode == "format_only":
            update["relevance_to_goals"] = ""
        if symbol in limited and not item.body.startswith(LIMITED_COVERAGE_NOTE):
            update["body"] = f"{LIMITED_COVERAGE_NOTE} {item.body}".strip()
        items[symbol] = item.model_copy(update=update)
    market_urls = [u for u in dict.fromkeys(brief.market.source_urls) if u in ctx.market_urls]
    return brief.model_copy(
        update={
            "title": ctx.title,
            "items": sorted(items.values(), key=lambda it: order[it.symbol]),
            "quiet_holdings": ctx.quiet
            + [COVERAGE_UNAVAILABLE_QUIET.format(symbol=s) for s in ctx.coverage_unavailable],
            "upcoming": ctx.upcoming,
            "learning_note": brief.learning_note if ctx.learning_note_enabled else None,
            "market": brief.market.model_copy(update={"source_urls": market_urls}),
            "sms_text": _trim(brief.sms_text, SMS_TEXT_MAX),
        }
    )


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
        ctx = build_context(storage, profile, run_date, mode=settings.personalization_mode)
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
            brief = finalize_brief(result.parse(Brief), ctx)
        except (LLMError, ValidationError) as exc:
            _record_compose_failure(storage, ctx, exc)
            continue
        storage.upsert_brief(
            ctx.profile.user_id, run_date, title=brief.title, items=brief.model_dump(mode="json")
        )
        out[ctx.profile.user_id] = brief
    return out
