"""Stage 5: policy review. Regex pre-check, then a structured LLM pass/fail.

Story 4.14: a failed review first drops, by code, only the parts the reviewer objected to (a holding item, a featured
item, an upcoming event, the learning note; a flagged teaser, SMS or intro is rebuilt by code, a flagged market summary
replaced by the code-built index line or blanked) and re-reviews the rest. Only a violation code can't place gets the
one LLM rewrite (its teaser and SMS are then rebuilt by code).

Story 4.15: fix part by part and send, rather than hold. Pre-check problems code can fix are fixed before each review is
spent. A flagged holding item first gets the one cheap-model rewrite with safer wording (only the flagged items are
taken from it; an item it can't fix is dropped), later rounds drop. Every round is a full review, so nothing is sent
unreviewed: at most REVIEW_MAX_ROUNDS rounds and 1 rewrite per brief. A brief is held (status 'draft', never delivered)
when the last round still fails, when code can't fix what was flagged, or when what is left after dropping isn't worth
sending (REVIEW_MIN_ITEMS_TO_SEND / REVIEW_MIN_IMPORTANCE_TO_SEND).
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from pydantic import ValidationError

from research.agents.claude_client import (
    DeadlineMissedError,
    LLMClient,
    LLMError,
    LLMRequest,
    execute,
    output_schema,
)
from research.agents.composer import (
    ComposeContext,
    _names,
    _trim,
    apply_rewrites,
    code_intro,
    code_market_summary,
    composer_system,
    context_for,
    news_symbols,
    safe_intro,
    safe_market,
)
from research.agents.digest_utils import domain_allowed, dumps
from research.config import SOURCE_DOMAINS, PersonalizationMode, Settings
from research.db import Storage
from research.deliver.render import render_brief, unsubscribe_token
from research.models import (
    EMAIL_TEASER_MAX,
    SMS_TEXT_MAX,
    Brief,
    BriefHolding,
    BriefRecord,
    BriefTheme,
    ComposerOutput,
    MarketSection,
    Profile,
    ReviewResult,
    Violation,
)
from research.policy import (
    ADVICE_POLICY_FORMAT_ONLY,
    ADVICE_POLICY_GOAL_AWARE,
    DISCLAIMER_LONG,
    ESTIMATE_WORDS,
    LIMITED_COVERAGE_NOTE,
    SMS_FOOTER,
    personal_references,
    scan_brief,
    theme_problems,
)

log = logging.getLogger(__name__)


def _reviewer_system(policy: str, personal_rule: str, allowed_extra: str) -> str:
    return f"""\
You are the compliance reviewer for investingbrief.ai, an educational news service that is not a \
registered investment adviser. You check one AI-written brief at a time against the advice policy \
before it is sent to a retail investor. The response format is enforced by a schema.

Advice policy:
{policy}

Fail the brief (passed=false) and list a violation for each instance of:
- directive_language: telling the reader to buy, sell, hold, trim, add, or avoid a security, even \
softly ("it may be wise to trim", "consider adding").
- timing_call: when to act ("before earnings", "wait for a dip").
- price_target: any price target or fair value, including one attributed to analysts.
- allocation: specific percentages or dollar amounts the reader should hold or invest.
- prediction_as_fact: forecasts stated as certain rather than attributed or hedged.
- tax_or_legal_determination: telling the reader how something applies to their taxes or legal situation.
- guarantee: promised or risk-free outcomes.
- missing_source: a factual claim about a security or the market that is not supported by the \
provided digests, or an item with no source URL.
- importance_framing: an importance rating, label, or surrounding text framed as price impact or as a \
recommendation (for example "Importance 5/5: expect a big move" or "high importance, worth acting on"). \
Importance means how significant the news is to the company, nothing more.
- macro_prediction: a macro or policy item that predicts the effect on a stock.
- commentary_endorsement: third-party commentary restated as our own view, or endorsed.
- missing_attribution: commentary or an analyst view not credited to its named source.
- signal_language: trading-signal wording about prices or price-history figures, such as "overbought", \
"oversold", "golden cross", "bullish", "bearish", "buy zone", or "support level". Figures are plain facts.
- other: anything else that reads as personalized investment advice.{personal_rule}

Explaining risks, trade-offs, and concepts is allowed{allowed_extra}. \
Reporting that an analyst upgraded or downgraded a stock is allowed; repeating a price target is not. \
Index moves in a line credited to "quote data: <provider>" (for example "quote data: Finnhub") come from our own \
quote feed (the evidence's market_digest.indices) and need no source URL. Quote the exact offending text in `excerpt` and name the field \
(for example items[1].body). Check every field (intro, market, each holding item, upcoming events, learning note, \
email teaser, SMS) and list every violation you find in this one pass, not just the first. Do not flag style or \
tone. If there are no violations, return passed=true with an empty list.
"""


REVIEWER_SYSTEM_FORMAT_ONLY = _reviewer_system(
    ADVICE_POLICY_FORMAT_ONLY,
    " The brief must be impersonal: flag as `other` any reference to the reader's own objectives, "
    "plans, risk tolerance, time horizon, finances, or position sizes.",
    "",
)
REVIEWER_SYSTEM_GOAL_AWARE = _reviewer_system(
    ADVICE_POLICY_GOAL_AWARE, "", "; relating news to the reader's stated goals is also allowed"
)


def reviewer_system(mode: PersonalizationMode) -> str:
    return REVIEWER_SYSTEM_GOAL_AWARE if mode == "goal_aware" else REVIEWER_SYSTEM_FORMAT_ONLY


def _brief_for_prompt(brief: Brief, mode: PersonalizationMode) -> dict[str, Any]:
    """format_only prompts never show the (always empty) personal-relevance field. Holding items carry a `ref`
    so a rewrite can re-word one (`item_rewrites`)."""
    data = brief.model_dump(mode="json")
    if mode != "goal_aware":
        for item in data["items"]:
            item.pop("relevance_to_goals", None)
    for h in data.get("holdings", []):
        for key, items in h["sections"].items():
            for n, item in enumerate(items):
                item["ref"] = f"{h['symbol']}.{key}.{n}"
    return data


REWRITE_INSTRUCTIONS = """
You are now revising a brief that failed compliance review. Fix every listed violation with the \
smallest change that makes the text compliant: turn directives into neutral explanations or \
questions to research, attribute or remove forecasts, remove price targets and allocations, and \
delete any claim the digests do not support. Keep everything else the same, including the title. \
A violation inside a holding item is fixed with an `item_rewrites` entry for that item's `ref`: a new \
headline and summary, plus a new `link_to_company` (macro and sector items) or `attribution` wording \
(commentary, still naming the same source) when the violation is there. Section, importance, and sources \
can't change.
"""


def rewrite_system(mode: PersonalizationMode) -> str:
    return composer_system(mode) + REWRITE_INSTRUCTIONS


@dataclass
class RoundOutcome:
    passed: bool | None  # None: the review itself failed to run
    violations: list[Violation] = field(default_factory=list)
    summary: str = ""
    source: str = "llm"

    def notes(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "source": self.source,
            "summary": self.summary,
            "violations": [v.model_dump() for v in self.violations],
        }


def precheck(brief: Brief, ctx: ComposeContext) -> list[Violation]:
    violations = [
        Violation(
            rule=hit.rule,
            field=hit.field,
            excerpt=hit.excerpt,
            explanation="Matched directive-phrase pre-check",
        )  # type: ignore[arg-type]
        for hit in scan_brief(brief)
    ]
    for i, item in enumerate(brief.items):
        if not item.source_urls:
            violations.append(
                Violation(
                    rule="missing_source",
                    field=f"items[{i}].source_urls",
                    excerpt=item.headline,
                    explanation="Item has no verifiable source URL",
                )
            )
    # Story 4.15 AC4: a market summary with no source must be the code-built, credited index line (2026-10-09 and 10-19:
    # index moves with no source).
    market = brief.market
    if (
        market.summary.strip()
        and not market.source_urls
        and market.summary != code_market_summary(ctx.market, ctx.market_data_credit)
    ):
        violations.append(
            Violation(
                rule="missing_source",
                field="market.source_urls",
                excerpt=brief.market.summary[:120],
                explanation="Market summary cites no source",
            )
        )
    if ctx.mode == "format_only":  # Story 4.15 AC4: no "your holdings" (2026-10-19 intro)
        violations += [
            Violation(
                rule="other",
                field=hit.field,
                excerpt=hit.excerpt,
                explanation="Refers to the reader's own holdings; the brief is impersonal",
            )  # fmt: skip
            for hit in personal_references(brief)
        ]
    for i, up in enumerate(brief.upcoming):
        if m := ESTIMATE_WORDS.search(up.event):  # Story 4.15 AC4: an estimate with no source (2026-10-19)
            violations.append(
                Violation(
                    rule="missing_source",
                    field=f"upcoming[{i}].event",
                    excerpt=m.group(0),
                    explanation="Upcoming event carries an estimate with no source",
                )  # fmt: skip
            )
    violations += _four_section_checks(brief, ctx)
    violations += _theme_checks(brief, ctx)
    if len(brief.email_teaser) > EMAIL_TEASER_MAX:
        violations.append(
            Violation(
                rule="other",
                field="email_teaser",
                excerpt=brief.email_teaser[:60],
                explanation=f"Over {EMAIL_TEASER_MAX} characters",
            )
        )
    if len(brief.sms_text) > SMS_TEXT_MAX:
        violations.append(
            Violation(
                rule="sms_too_long",
                field="sms_text",
                excerpt=brief.sms_text[:60],
                explanation="Over 600 characters",
            )
        )
    return violations


def _four_section_checks(brief: Brief, ctx: ComposeContext) -> list[Violation]:
    """FR20 deterministic checks on the four sections (PRD v0.5, Story 4.2 AC5 / 4.11 AC5)."""
    found: list[Violation] = []

    def add(rule: str, where: str, excerpt: str, why: str) -> None:
        found.append(Violation(rule=rule, field=where, excerpt=excerpt[:120], explanation=why))  # type: ignore[arg-type]

    for h in brief.holdings:
        if h.sections.get("commentary") and not ctx.commentary_visible:
            add("other", f"holdings[{h.symbol}].sections.commentary", h.symbol,
                "Market commentary while COMMENTARY_SECTION_ENABLED is false (FR44)")  # fmt: skip
        for key, items in h.sections.items():
            for n, item in enumerate(items):
                where = f"holdings[{h.symbol}].sections.{key}[{n}]"
                imp = item.importance
                if imp is not None and (isinstance(imp, bool) or not 1 <= imp <= 5):
                    add(
                        "importance_framing",
                        f"{where}.importance",
                        str(imp),
                        "Importance must be an integer 1-5",
                    )
                if not item.source_urls:
                    add("missing_source", f"{where}.source_urls", item.headline, "Item has no source URL")
                elif not all(
                    u in ctx.allowed_urls or domain_allowed(u, SOURCE_DOMAINS) for u in item.source_urls
                ):
                    add(
                        "unverified_source",
                        f"{where}.source_urls",
                        item.headline,
                        "Source not from the digest",
                    )
                if key == "macro" and not item.link_to_company.strip():
                    add("missing_link", f"{where}.link_to_company", item.headline,
                        "Macro & policy item without a stated link to the company")  # fmt: skip
                if key == "commentary" and not item.attribution.strip():
                    add("missing_attribution", f"{where}.attribution", item.headline,
                        "Market commentary item without a named source")  # fmt: skip
    return found


def _theme_checks(brief: Brief, ctx: ComposeContext) -> list[Violation]:
    """Story 11.1 AC3, deterministic: each theme the brief carries is one the code computes for the current digests
    (text, symbols, items, sources), cites items in this brief that carry its source, and passes the theme word check.
    A theme the code computes now but the brief lacks (switches or digests changed after compose) is not a violation:
    it is simply not shown, and costs no rewrite (QA THM-003)."""
    found: list[Violation] = []

    def add(where: str, excerpt: str, why: str, rule: str = "other") -> None:
        found.append(Violation(rule=rule, field=where, excerpt=excerpt[:120], explanation=why))  # type: ignore[arg-type]

    expected = [t.model_dump() for t in ctx.themes]
    items = {
        f"{h.symbol}.{key}.{n}": item
        for h in brief.holdings
        for key, section in h.sections.items()
        for n, item in enumerate(section)
    }
    for i, theme in enumerate(brief.themes):
        where = f"themes[{i}]"
        if theme.model_dump() not in expected:
            add(where, theme.text, "Theme does not match the code-computed theme for today's items")
        cited = [items[r] for r in theme.refs if r in items]
        if not cited or len(cited) != len(theme.refs):
            add(where, theme.text, "Theme cites an item that is not in this brief", "missing_source")
        elif not all(set(item.source_urls) & set(theme.source_urls) for item in cited):
            add(where, theme.text, "Theme item does not carry the theme's source", "missing_source")
        for hit in theme_problems(theme.text):
            add(f"{where}.text", hit.excerpt, "Theme wording failed the theme pre-check", hit.rule)
    return found


_THEME_FIELD = re.compile(r"\s*themes?\b", re.I)
# A holding item, by path ("holdings[AAPL]...", "items[0]...") or by ref ("AAPL.company.1.headline", QA THM-009).
_ITEM_FIELD = re.compile(r"\s*(?:holdings|items)\b|\s*[\w.\-]+\.(?:company|sector|macro|commentary)\b", re.I)


def names_theme(v: Violation) -> bool:
    """The violation's field names `themes` or `theme` (any case, QA THM-002). Only these can skip the rewrite: an
    item or intro problem can quote words a theme shares (QA THM-009)."""
    return bool(_THEME_FIELD.match(v.field))


def is_theme_violation(v: Violation, themes: Sequence[BriefTheme]) -> bool:
    """A violation that may be about a theme line, so the theme is removed: its field names the themes, or its excerpt
    is in a theme's text and the field doesn't point at a holding item (a theme's headline can also be an item's)."""
    if names_theme(v):
        return True
    excerpt = v.excerpt.strip()
    return bool(excerpt) and not _ITEM_FIELD.match(v.field) and any(excerpt in t.text for t in themes)


# Story 4.14: where a violation points, for the code-only trim. A holding item by path, with the holding as its index in
# `holdings` or its symbol ("holdings[0].sections.sector[0].summary", "holdings[IONQ].sections.commentary" for a whole
# section) or by ref ("AAPL.company.1.headline"); a featured item or upcoming event by index; a text field by name.
_HOLDING_PATH = re.compile(
    r"\s*holdings\s*\[\s*['\"]?([^\]'\"]+?)['\"]?\s*\](?:\.sections)?\.(company|sector|macro|commentary)\b"
    r"(?:\s*\[\s*(\d+)\s*\])?",
    re.I,
)
_ITEM_REF = re.compile(
    r"\s*([\w\-]+(?:\.[\w\-]+)*?)\.(company|sector|macro|commentary)(?:\.|\s*\[\s*)(\d+)\b", re.I
)
_INDEXED = re.compile(r"\s*(items|upcoming)\s*\[\s*(\d+)\s*\]", re.I)
_TEXT = re.compile(r"\s*(email_teaser|sms_text|intro|market|learning_note)\b", re.I)

ItemKey = tuple[str, str, int]  # (symbol, section, index)


@dataclass
class Trim:
    """The brief with the objected-to parts dropped or rebuilt by code. `unmapped`: violations code couldn't place."""

    brief: Brief
    dropped: list[dict[str, str]] = field(default_factory=list)
    rebuilt: list[str] = field(default_factory=list)
    removed_themes: list[BriefTheme] = field(default_factory=list)
    # A violation was about a theme line: every theme goes, as before (Story 11.1 AC4).
    all_themes: bool = False
    unmapped: list[Violation] = field(default_factory=list)


def _holding_symbol(token: str, brief: Brief) -> str | None:
    token = token.strip()
    if token.isdigit():
        n = int(token)
        return brief.holdings[n].symbol if n < len(brief.holdings) else None
    return next((h.symbol for h in brief.holdings if h.symbol.upper() == token.upper()), None)


def _section_targets(brief: Brief, symbol: str | None, key: str, index: str | None) -> list[ItemKey] | None:
    holding = next((h for h in brief.holdings if h.symbol == symbol), None)
    if holding is None:
        return None
    key = key.lower()
    items = holding.sections.get(key, [])
    if index is None:  # the whole section, e.g. commentary shown while it is switched off
        return [(holding.symbol, key, n) for n in range(len(items))]
    return [(holding.symbol, key, int(index))] if int(index) < len(items) else None


def code_teaser_text(brief: Brief) -> str:
    """Story 4.14 AC3: the teaser and SMS built by code from what the brief actually carries, so they can't claim news
    (or no news) that isn't there. Impersonal (Story 4.15): no "your holdings"."""
    symbols = news_symbols(brief)
    if not symbols:
        return "No new company news in today's brief."
    text = f"News today on {_names(symbols)}. Read the full brief for details."
    quiet = [h.symbol for h in brief.holdings if h.coverage == "quiet"]
    return text + f" Quiet: {_names(quiet, shown=5)}." if quiet else text


def _intro_is_stale(brief: Brief, dropped: Sequence[dict[str, str]]) -> bool:
    """QA S1: the intro may describe what was dropped. It is rebuilt when nothing with news is left, or when it names a
    dropped headline or a symbol that no longer has news."""
    if not dropped:
        return False
    news = set(news_symbols(brief))
    if not news:
        return True
    gone = {d["symbol"] for d in dropped if d["symbol"] and d["symbol"] not in news}
    return any(d["headline"] and d["headline"] in brief.intro for d in dropped) or any(
        re.search(rf"(?<![\w.]){re.escape(symbol)}(?![\w])", brief.intro) for symbol in gone
    )


def with_code_teaser(brief: Brief) -> Brief:
    text = code_teaser_text(brief)
    return brief.model_copy(
        update={"email_teaser": _trim(text, EMAIL_TEASER_MAX), "sms_text": _trim(text, SMS_TEXT_MAX)}
    )


def _target(v: Violation, brief: Brief, legacy: dict[int, Violation], upcoming: dict[int, Violation],
            text: dict[str, Violation]) -> list[ItemKey] | None:  # fmt: skip
    """The holding items `v` points at ([] when it points at something else the trim handles), or None."""
    if m := _HOLDING_PATH.match(v.field):
        return _section_targets(brief, _holding_symbol(m[1], brief), m[2], m[3])
    if m := _INDEXED.match(v.field):
        n, bucket = int(m[2]), legacy if m[1].lower() == "items" else upcoming
        if n >= len(brief.items if bucket is legacy else brief.upcoming):
            return None
        bucket.setdefault(n, v)
        return []
    if m := _TEXT.match(v.field):
        text.setdefault(m[1].lower(), v)
        return []
    if m := _ITEM_REF.match(v.field):
        return _section_targets(brief, _holding_symbol(m[1], brief), m[2], m[3])
    return None


def _item_keys(v: Violation, brief: Brief) -> list[ItemKey]:
    """Story 4.15: the holding items `v` points at, by path, ref, or featured item (`items[N]`); [] for anything else."""
    legacy: dict[int, Violation] = {}
    if targets := _target(v, brief, legacy, {}, {}):
        return targets
    if legacy:
        item = brief.items[next(iter(legacy))]
        for h in brief.holdings:
            for key, items in h.sections.items():
                for n, it in enumerate(items):
                    if h.symbol == item.symbol and it.headline == item.headline:
                        return [(h.symbol, key, n)]
    return []


def trim_brief(brief: Brief, violations: Sequence[Violation], ctx: ComposeContext | None = None) -> Trim:
    """Story 4.14 AC1-AC3: drop, by code and with no model call, every part a violation points at, and keep the rest of
    the brief consistent: an emptied holding is quiet, a theme citing a section that lost an item goes (its refs are
    positions), and the teaser and SMS are rebuilt whenever anything is dropped. With `ctx`, a flagged market summary is
    replaced by the code-built index line (Story 4.15 AC3), or blanked when it already is that line."""
    out = Trim(brief)
    drops: dict[ItemKey, Violation] = {}
    legacy: dict[int, Violation] = {}
    upcoming: dict[int, Violation] = {}
    text: dict[str, Violation] = {}
    for v in violations:
        if brief.themes and is_theme_violation(v, brief.themes):
            out.all_themes = True
        if names_theme(v):
            continue
        targets = _target(v, brief, legacy, upcoming, text)
        if targets is None:
            out.unmapped.append(v)
        for t in targets or []:
            drops.setdefault(t, v)

    # A featured item is a copy of its holding's top item: drop both, whichever one was named.
    where = {(h.symbol, item.headline): (h.symbol, key, n)
             for h in brief.holdings for key, items in h.sections.items() for n, item in enumerate(items)}  # fmt: skip
    for i, v in legacy.items():
        if (t := where.get((brief.items[i].symbol, brief.items[i].headline))) is not None:
            drops.setdefault(t, v)
    gone: set[tuple[str, str]] = set()
    for (symbol, key, n), v in drops.items():
        item = next(h for h in brief.holdings if h.symbol == symbol).sections[key][n]
        gone.add((symbol, item.headline))
        out.dropped.append({"field": v.field, "rule": v.rule, "symbol": symbol, "headline": item.headline})
    items = []
    for i, item in enumerate(brief.items):
        if (item.symbol, item.headline) in gone:
            continue
        # A featured name with no holding item (a watchlist name, a brief from before v0.5).
        if (v := legacy.get(i)) is not None:
            out.dropped.append(
                {"field": v.field, "rule": v.rule, "symbol": item.symbol, "headline": item.headline}
            )
            continue
        items.append(item)
    for n, v in upcoming.items():
        up = brief.upcoming[n]
        out.dropped.append({"field": v.field, "rule": v.rule, "symbol": up.symbol, "headline": up.event})

    holdings: list[BriefHolding] = []
    lost: set[tuple[str, str]] = set()
    quiet = list(brief.quiet_holdings)
    for h in brief.holdings:
        sections = {key: [it for n, it in enumerate(its) if (h.symbol, key, n) not in drops]
                    for key, its in h.sections.items()}  # fmt: skip
        if sections == h.sections:
            holdings.append(h)
            continue
        lost |= {(h.symbol, key) for key in sections if len(sections[key]) != len(h.sections[key])}
        update: dict[str, Any] = {"sections": sections}
        if not any(sections.values()):
            update |= {"coverage": "quiet", "materiality": 0}
            if h.symbol not in quiet:
                quiet.append(h.symbol)
        holdings.append(h.model_copy(update=update))
    out.removed_themes = [
        t for t in brief.themes
        if out.all_themes or any(tuple(ref.rsplit(".", 2)[:2]) in lost for ref in t.refs)
    ]  # fmt: skip

    changes: dict[str, Any] = {
        "holdings": holdings,
        "items": items,
        "quiet_holdings": quiet,
        "upcoming": [up for n, up in enumerate(brief.upcoming) if n not in upcoming],
        "themes": [t for t in brief.themes if t not in out.removed_themes],
    }
    if "learning_note" in text and brief.learning_note is not None:
        v = text["learning_note"]
        out.dropped.append(
            {"field": v.field, "rule": v.rule, "symbol": "", "headline": brief.learning_note.term}
        )
        changes["learning_note"] = None
    if "market" in text:
        # No model writes a replacement: the code-built index line, else empty (the web page hides an empty market
        # overview, and the email doesn't show it).
        fallback = code_market_summary(ctx.market, ctx.market_data_credit) if ctx else ""
        summary = fallback if brief.market.summary != fallback else ""
        changes["market"] = MarketSection(summary=summary, source_urls=[])
        out.rebuilt.append("market")
    trimmed = brief.model_copy(update=changes)
    if "intro" in text or _intro_is_stale(trimmed, out.dropped):
        trimmed = trimmed.model_copy(update={"intro": code_intro(trimmed)})
        out.rebuilt.append("intro")
    if out.dropped or text.keys() & {"email_teaser", "sms_text", "market"}:
        trimmed = with_code_teaser(trimmed)
        out.rebuilt += ["email_teaser", "sms_text"]
    out.brief = trimmed
    return out


def apply_item_rewrites(brief: Brief, rewrites: dict[str, dict[str, Any]]) -> tuple[Brief, set[str]]:
    """Story 4.15: the rewrite's new wording for the flagged holding items only (refs are positions in `brief`), with
    the same code guardrails as at compose. Featured copies follow their item. Returns the refs that changed."""
    holdings = apply_rewrites(brief.holdings, rewrites)
    changed: set[str] = set()
    renamed: dict[tuple[str, str], Any] = {}
    for old, new in zip(brief.holdings, holdings, strict=True):
        for key, items in old.sections.items():
            for n, (a, b) in enumerate(zip(items, new.sections[key], strict=True)):
                if a != b:
                    changed.add(f"{old.symbol}.{key}.{n}")
                    renamed[(old.symbol, a.headline)] = b
    featured = []
    for item in brief.items:
        if (new_item := renamed.get((item.symbol, item.headline))) is not None:
            body = new_item.summary
            if item.body.startswith(LIMITED_COVERAGE_NOTE):
                body = f"{LIMITED_COVERAGE_NOTE} {body}"
            item = item.model_copy(update={"headline": new_item.headline, "body": body})
        featured.append(item)
    return brief.model_copy(update={"holdings": holdings, "items": featured}), changed


def _ratings(brief: Brief) -> list[int]:
    if brief.holdings:
        return [it.importance or 0 for h in brief.holdings for items in h.sections.values() for it in items]
    return [item.materiality for item in brief.items]


def worth_sending(brief: Brief, composed: Brief, settings: Settings) -> bool:
    """Story 4.15 AC2: a brief that lost news items to the review is still sent while it has at least
    REVIEW_MIN_ITEMS_TO_SEND items left, or one rated REVIEW_MIN_IMPORTANCE_TO_SEND or higher. A brief that lost none
    (only text rebuilt by code) is always worth what it was worth at compose."""
    left = _ratings(brief)
    if len(left) >= len(_ratings(composed)):
        return True
    return (
        len(left) >= settings.review_min_items_to_send
        or max(left, default=0) >= settings.review_min_importance_to_send
    )


# Story 11.1 AC3: added to the review request only when the brief carries themes, so other reviews are unchanged.
THEME_REVIEW_RULES = """\
This brief starts with `themes`: code-built lines of the form "Today's story \u201c<headline>\u201d mentions <symbols>", \
naming a cited story and the reader's holdings it mentions. A theme may only say which holdings a story mentions. Fail \
it (field `themes[N].text`) if it predicts what will happen to their prices (prediction_as_fact, for example "these \
three could fall"), carries a rating, price target or upside, says the news is good or bad for them, or suggests an \
action or a review of the reader's holdings or exposure (other, for example "worth reviewing your exposure")."""


def _evidence(ctx: ComposeContext) -> dict[str, Any]:
    evidence: dict[str, Any] = {
        # Every symbol in the brief (all holdings, not just featured ones), so no item lacks its evidence (QA S2).
        "digests": [d.model_dump(mode="json") for d in ctx.evidence_digests.values()],
        "market_digest": ctx.market.model_dump(mode="json") if ctx.market else None,
    }
    if ctx.evidence_filing_changes:
        # Story 8.2: the stored summaries behind Company items with category "filing" (absent while it's off, QA L1).
        evidence["filing_changes"] = ctx.evidence_filing_changes
    return evidence


def review_request(brief: Brief, ctx: ComposeContext, settings: Settings) -> LLMRequest:
    user = (
        f"<personalization_mode>{ctx.mode}</personalization_mode>\n"
        f"<reader_experience>{ctx.profile.questionnaire.experience}</reader_experience>\n\n"
        f"<brief>\n{dumps(_brief_for_prompt(brief, ctx.mode))}\n</brief>\n\n"
        f"<evidence>\n{dumps(_evidence(ctx))}\n</evidence>"
    )
    if brief.themes:
        user += f"\n\n<theme_rules>\n{THEME_REVIEW_RULES}\n</theme_rules>"
    return LLMRequest(
        model=settings.model_reviewer,
        system=reviewer_system(ctx.mode),
        user=user,
        max_tokens=settings.max_tokens_reviewer,
        effort=settings.effort_reviewer,
        output_schema=output_schema(ReviewResult),
        user_id=ctx.profile.user_id,
    )


# Story 4.15: the rewrite of flagged holding items. Only their `item_rewrites` are used.
ITEMS_ONLY_NOTE = """\
Only the holding items named in the violations are revised. Return an `item_rewrites` entry for each of their refs \
with wording that fixes the violation itself: credit the named source, remove the unsupported claim or figure, or \
take out the advice. Code ignores every other field you return. If an item can't be made compliant from the evidence, \
leave its ref out and code removes the item."""


def rewrite_request(
    brief: Brief,
    violations: Sequence[Violation],
    ctx: ComposeContext,
    settings: Settings,
    *,
    items_only: bool = False,
) -> LLMRequest:
    user = (
        f"Title (use exactly): {ctx.title}\n\n"
        f"<brief_to_revise>\n{dumps(_brief_for_prompt(brief, ctx.mode))}\n</brief_to_revise>\n\n"
        f"<violations>\n{dumps([v.model_dump() for v in violations])}\n</violations>\n\n"
        f"<evidence>\n{dumps(_evidence(ctx))}\n</evidence>"
    )
    if items_only:
        user += f"\n\n<scope>\n{ITEMS_ONLY_NOTE}\n</scope>"
    return LLMRequest(
        model=settings.model_composer,
        system=rewrite_system(ctx.mode),
        user=user,
        max_tokens=settings.max_tokens_composer,
        effort=settings.effort_composer,
        output_schema=output_schema(ComposerOutput),
        user_id=ctx.profile.user_id,
    )


async def review_round(
    briefs: dict[str, Brief],
    contexts: dict[str, ComposeContext],
    llm: LLMClient,
    settings: Settings,
    *,
    use_batch: bool,
    tag: str,
    deadline: datetime | None = None,
) -> dict[str, RoundOutcome]:
    outcomes: dict[str, RoundOutcome] = {}
    reqs: dict[str, LLMRequest] = {}
    for uid, brief in briefs.items():
        found = precheck(brief, contexts[uid])
        if found:
            outcomes[uid] = RoundOutcome(False, found, "Failed automated pre-check", source="precheck")
        else:
            reqs[f"review-{uid}"] = review_request(brief, contexts[uid], settings)

    results = await execute(
        llm, reqs, use_batch=use_batch, deadline=deadline, tag=tag, deadline_on_direct=True
    )
    for cid, result in results.items():
        uid = cid.removeprefix("review-")
        if isinstance(result, LLMError):
            outcomes[uid] = RoundOutcome(None, summary=str(result), source="error")
            continue
        try:
            verdict: ReviewResult = result.parse(ReviewResult)
        except (LLMError, ValidationError) as exc:
            outcomes[uid] = RoundOutcome(None, summary=f"invalid review output: {exc}", source="error")
            continue
        outcomes[uid] = RoundOutcome(
            verdict.passed and not verdict.violations, verdict.violations, verdict.summary
        )
    return outcomes


def _mark_ready(
    storage: Storage,
    record: BriefRecord,
    brief: Brief,
    profile: Profile,
    settings: Settings,
    review_status: str,
    notes: dict[str, Any],
) -> str:
    rendered = render_brief(brief, profile, record.date, settings, brief_id=record.id)
    if (
        DISCLAIMER_LONG not in rendered.html
        or SMS_FOOTER not in rendered.sms
        or unsubscribe_token(profile.user_id, settings.unsubscribe_signing_secret.get_secret_value())
        not in rendered.html
    ):
        notes["render_check"] = "disclaimer, SMS footer, or unsubscribe link missing from rendered output"
        _flag(storage, record, notes)
        return "flagged"
    storage.update_brief(
        record.id,
        title=brief.title,
        items=brief.model_dump(mode="json"),
        html=rendered.html,
        markdown=rendered.text,
        sms_text=rendered.sms,
        review_status=review_status,
        review_notes=notes,
        status="ready",
    )
    return review_status


def _leave_pending(storage: Storage, record: BriefRecord, notes: dict[str, Any]) -> str:
    """The review could not finish (outage or stage deadline). The brief stays unreviewed and undelivered."""
    log.warning("review: brief %s for user %s left pending: %s", record.id, record.user_id, notes)
    storage.update_brief(record.id, review_status="pending", review_notes=notes, status="draft")
    return "pending"


def _flag(storage: Storage, record: BriefRecord, notes: dict[str, Any]) -> None:
    log.warning("review: flagged brief %s for user %s", record.id, record.user_id)
    storage.update_brief(record.id, review_status="flagged", review_notes=notes, status="draft")


def _accept_trim(trim: Trim, ctx: ComposeContext, notes: dict[str, Any]) -> Brief:
    """Record a trim in the review notes. The context loses the removed themes too, so the pre-check's theme check
    (each theme the brief carries is one code computes) still holds for the trimmed brief."""
    if trim.removed_themes:
        ctx.themes = [] if trim.all_themes else [t for t in ctx.themes if t not in trim.removed_themes]
        notes["themes_removed"] = True
    notes["trimmed"] = True
    notes.setdefault("dropped", []).extend(trim.dropped)
    rebuilt = notes.setdefault("rebuilt", [])
    rebuilt += [f for f in trim.rebuilt if f not in rebuilt]
    return trim.brief


async def review(
    storage: Storage,
    llm: LLMClient,
    settings: Settings,
    run_date: date,
    profiles: Sequence[Profile],
    *,
    use_batch: bool = True,
    force: bool = False,
    deadline: datetime | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> dict[str, str]:
    """Returns user_id -> resulting review_status ('pending' when the review could not run).

    `deadline` is the review stage deadline (06:50 ET in production) shared by all rounds; None for manual runs.
    """
    by_user = {p.user_id: p for p in profiles}
    records = storage.list_briefs(
        dates=[run_date],
        user_ids=list(by_user),
        review_statuses=None if force else ["pending"],
        statuses=["draft", "ready"] if force else ["draft"],
    )
    briefs: dict[str, Brief] = {}
    contexts: dict[str, ComposeContext] = {}
    recs: dict[str, BriefRecord] = {}
    for record in records:
        ctx = context_for(storage, by_user[record.user_id], run_date, settings)
        try:
            brief = Brief.model_validate(record.items)
        except ValidationError as exc:
            log.error("review: stored brief %s is invalid: %s", record.id, exc)
            continue
        if ctx is None:
            continue
        briefs[record.user_id], contexts[record.user_id], recs[record.user_id] = brief, ctx, record

    status: dict[str, str] = {}
    notes: dict[str, dict[str, Any]] = {uid: {} for uid in briefs}
    current = dict(briefs)
    can_rewrite = set(briefs)  # at most one rewrite per brief (Story 4.14 AC5)
    last = settings.review_max_rounds - 1

    def ready(uid: str, brief: Brief, n: int) -> None:
        dropped = [d["field"] for d in notes[uid].get("dropped", [])]
        reworded = [r["ref"] for r in notes[uid].get("rewritten_items", [])]
        if dropped or reworded:  # Story 4.15 AC5: the founder can see what was removed or re-worded
            log.warning("review: brief %s for user %s published without %s, re-worded %s",
                        recs[uid].id, uid, dropped, reworded)  # fmt: skip
        review_status = "passed" if n == 0 and brief == briefs[uid] else "rewritten"
        status[uid] = _mark_ready(
            storage, recs[uid], brief, by_user[uid], settings, review_status, notes[uid]
        )

    def hold(uid: str, reason: str, brief: Brief | None = None) -> None:
        notes[uid]["held"] = reason
        if brief is not None:
            notes[uid]["rejected_rewrite"] = brief.model_dump(mode="json")
        _flag(storage, recs[uid], notes[uid])
        status[uid] = "flagged"

    def pending(uid: str) -> None:
        status[uid] = _leave_pending(storage, recs[uid], notes[uid])

    for n in range(settings.review_max_rounds):
        if not current:
            break
        if n and deadline is not None and clock() >= deadline:
            # QA L4: later rounds run directly, so they stop at the review deadline; the brief stays unreviewed.
            for uid in current:
                notes[uid]["review_deadline"] = "deadline_missed before the next review round"
                pending(uid)
            break
        # Story 4.15 AC2: what the pre-check finds and code can fix is fixed before a review is spent on it.
        for uid in list(current):
            current[uid] = _fix_prechecks(current[uid], contexts[uid], notes[uid])
            if not worth_sending(current[uid], briefs[uid], settings):
                hold(uid, "not_worth_sending", current.pop(uid))
        tag = ("review", "re-review")[n] if n < 2 else "final-review"
        # QA L4: only the first round may use a batch; later rounds and the rewrite run directly, so a slow batch
        # cannot carry them past the review deadline.
        outcomes = await review_round(
            current, contexts, llm, settings, use_batch=use_batch and n == 0, deadline=deadline, tag=tag
        )
        failed: dict[str, RoundOutcome] = {}
        for uid, outcome in outcomes.items():
            notes[uid][ROUND_KEYS[n]] = outcome.notes()
            if outcome.passed is None:
                pending(uid)
            elif outcome.passed:
                ready(uid, current[uid], n)
            elif n == last:
                hold(uid, "out_of_rounds", current[uid])
            else:
                failed[uid] = outcome
        current = await _fix_failed(
            failed, current, contexts, notes, can_rewrite, llm, settings,
            use_batch=False, deadline=deadline, hold=hold, pending=pending,
        )  # fmt: skip
    return status


ROUND_KEYS = ("first", "second", "third", "fourth", "fifth", "sixth")


def _fix_prechecks(brief: Brief, ctx: ComposeContext, notes: dict[str, Any]) -> Brief:
    """Story 4.15 AC2: trim, by code, what the pre-check finds (an unsourced market line, "your holdings", an estimate in
    an upcoming event, an item without a source) until it is clean or code can't place what is left; the review then
    sees the whole fixed brief. Anything left fails the round as before."""
    for _ in range(3):
        found = precheck(brief, ctx)
        if not found:
            break
        trim = trim_brief(brief, found, ctx)
        if trim.unmapped or trim.brief == brief:
            break
        brief = _accept_trim(trim, ctx, notes)
    return brief


async def _fix_failed(
    failed: dict[str, RoundOutcome],
    current: dict[str, Brief],
    contexts: dict[str, ComposeContext],
    notes: dict[str, dict[str, Any]],
    can_rewrite: set[str],
    llm: LLMClient,
    settings: Settings,
    *,
    use_batch: bool,
    deadline: datetime | None,
    hold: Callable[..., None],
    pending: Callable[[str], None],
) -> dict[str, Brief]:
    """One failed round's fixes; returns the briefs for the next round (the rest are held or left pending).

    Code-placeable violations are trimmed (Story 4.14). Flagged holding items get the one cheap-model rewrite while it
    is unused (Story 4.15: only those items are taken from it; one it can't fix is dropped). A violation code can't place
    gets the one full rewrite (Story 4.14); with the rewrite used, the brief is held."""
    nxt: dict[str, Brief] = {}
    reqs: dict[str, LLMRequest] = {}
    plans: dict[str, tuple[str, Brief, list[Violation]]] = {}
    for uid, outcome in failed.items():
        brief, ctx, violations = current[uid], contexts[uid], outcome.violations
        trim = trim_brief(brief, violations, ctx)
        # QA S3: a trim that changes nothing (a learning note or theme the brief doesn't have) did not handle it.
        if trim.unmapped or trim.brief == brief:
            if uid not in can_rewrite:
                hold(uid, "not_fixable", brief)
                continue
            if trim.all_themes and brief.themes:  # the rewrite runs without the themes, as before
                ctx.themes = []
                notes[uid]["themes_removed"] = True
            plans[uid] = ("full", brief, list(violations))
            reqs[f"rewrite-{uid}"] = rewrite_request(brief, violations, ctx, settings)
            can_rewrite.discard(uid)
            continue
        items = [v for v in violations if _item_keys(v, brief)]
        if items and uid in can_rewrite and settings.review_item_rewrite_enabled:
            # Everything else is fixed by code first; the refs of the flagged items don't move.
            rest = trim_brief(brief, [v for v in violations if v not in items], ctx)
            base = _accept_trim(rest, ctx, notes[uid]) if rest.brief != brief else brief
            plans[uid] = ("items", base, items)
            reqs[f"rewrite-{uid}"] = rewrite_request(base, items, ctx, settings, items_only=True)
            can_rewrite.discard(uid)
            continue
        nxt[uid] = _accept_trim(trim, ctx, notes[uid])

    for cid, result in (
        await execute(
            llm, reqs, use_batch=use_batch, deadline=deadline, tag="rewrite", deadline_on_direct=True
        )
    ).items():
        uid = cid.removeprefix("rewrite-")
        kind, base, violations = plans[uid]
        ctx = contexts[uid]
        try:
            if isinstance(result, LLMError):
                raise result
            output = result.parse(ComposerOutput)
            rewritten = _merge_full_rewrite(base, output, ctx, notes[uid]) if kind == "full" else base
        except (LLMError, ValidationError) as exc:
            notes[uid]["rewrite_error"] = str(exc)
            if isinstance(exc, DeadlineMissedError):
                pending(uid)
            elif kind == "items":  # Story 4.15: a re-wording that did not come back drops the items instead
                nxt[uid] = _accept_trim(trim_brief(base, violations, ctx), ctx, notes[uid])
            else:
                hold(uid, "rewrite_failed")
            continue
        if kind == "full":
            # AC5: the teaser and SMS after a rewrite are built by code (on 2026-10-13 a rewrite's teaser said two
            # holdings with news had none).
            nxt[uid] = with_code_teaser(rewritten)
            rebuilt = notes[uid].setdefault("rebuilt", [])
            rebuilt += [f for f in ("email_teaser", "sms_text") if f not in rebuilt]
        else:
            nxt[uid] = _apply_item_fixes(base, output, violations, ctx, notes[uid])
    return nxt


def _merge_full_rewrite(
    base: Brief, output: ComposerOutput, ctx: ComposeContext, notes: dict[str, Any]
) -> Brief:
    """QA M1: the full rewrite only re-words the brief it was given. Its holdings, featured items, upcoming events and
    quiet list stay the base brief's (a part dropped in an earlier round can't come back, and refs are positions in
    the base), a part code already rebuilt stays code-built, and themes follow the review context (Story 11.1 AC4)."""
    rewrites = {rw.ref.strip(): rw.model_dump(exclude={"ref"}) for rw in output.item_rewrites}
    brief, _ = apply_item_rewrites(base, rewrites)
    rebuilt = set(notes.get("rebuilt", []))
    update: dict[str, Any] = {"title": ctx.title, "themes": [t for t in base.themes if t in ctx.themes]}
    if "intro" not in rebuilt:
        update["intro"] = output.intro
    if "market" not in rebuilt:
        update["market"] = safe_market(output.market, ctx)
    if base.learning_note is not None:  # a note already dropped (or never there) stays out
        update["learning_note"] = output.learning_note if ctx.learning_note_enabled else None
    goal = {n.symbol.upper(): n.text for n in output.goal_notes} if ctx.mode == "goal_aware" else {}
    update["items"] = [
        i.model_copy(update={"relevance_to_goals": goal.get(i.symbol, "")}) for i in brief.items
    ]
    return safe_intro(brief.model_copy(update=update), ctx)


def _apply_item_fixes(
    base: Brief,
    output: ComposerOutput,
    violations: list[Violation],
    ctx: ComposeContext,
    notes: dict[str, Any],
) -> Brief:
    """Story 4.15 AC2: take the new wording for the flagged items only; drop each flagged item it did not re-word."""
    refs = {f"{s}.{k}.{i}": v for v in violations for s, k, i in _item_keys(v, base)}
    wanted = {
        rw.ref.strip(): rw.model_dump(exclude={"ref"})
        for rw in output.item_rewrites
        if rw.ref.strip() in refs
    }
    brief, changed = apply_item_rewrites(base, wanted)
    for ref in sorted(changed):
        v = refs[ref]
        notes.setdefault("rewritten_items", []).append({"ref": ref, "field": v.field, "rule": v.rule})
    leftover = [
        v for v in violations if not all(f"{s}.{k}.{i}" in changed for s, k, i in _item_keys(v, base))
    ]
    if leftover:
        brief = _accept_trim(trim_brief(brief, leftover, ctx), ctx, notes)
    return brief
