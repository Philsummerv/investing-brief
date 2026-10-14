"""Stage 5: policy review. Regex pre-check, then a structured LLM pass/fail.

Story 4.14: a failed review first drops, by code, only the parts the reviewer objected to (a holding item, a featured
item, an upcoming event, the learning note; a flagged teaser, SMS or intro is rebuilt by code, a flagged market summary
blanked) and re-reviews the rest. Only a violation code can't place gets the one LLM rewrite (as before, its teaser and
SMS are then rebuilt by code). A brief that still fails gets one more trim and a final review: at most 3 review rounds
and 1 rewrite per brief. Flagged briefs stay in status 'draft' and are never delivered.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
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
    _trim,
    composer_system,
    context_for,
    finalize_brief,
    has_news,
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
    SMS_FOOTER,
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
Quote the exact offending text in `excerpt` and name the field (for example items[1].body). Do not \
flag style or tone. If there are no violations, return passed=true with an empty list.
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
    if brief.market.summary.strip() and ctx.market_urls and not brief.market.source_urls:
        violations.append(
            Violation(
                rule="missing_source",
                field="market.source_urls",
                excerpt=brief.market.summary[:120],
                explanation="Market summary cites no source",
            )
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


def _names(symbols: Sequence[str], shown: int = 3) -> str:
    if len(symbols) > shown:
        return ", ".join(symbols[:shown]) + f" and {len(symbols) - shown} more"
    return symbols[0] if len(symbols) == 1 else ", ".join(symbols[:-1]) + " and " + symbols[-1]


def _news_symbols(brief: Brief) -> list[str]:
    """The holdings with an item in this brief, highest importance first (briefs before v0.5: the featured items)."""
    if brief.holdings:
        news = sorted((h for h in brief.holdings if has_news(h)), key=lambda h: -h.materiality)
        return [h.symbol for h in news]
    return list(dict.fromkeys(item.symbol for item in brief.items))


def code_teaser_text(brief: Brief) -> str:
    """Story 4.14 AC3: the teaser and SMS built by code from what the brief actually carries, so they can't claim news
    (or no news) that isn't there."""
    symbols = _news_symbols(brief)
    if not symbols:
        return "No new items for your holdings in today's brief."
    text = f"News today on {_names(symbols)}. Read the full brief for details."
    quiet = [h.symbol for h in brief.holdings if h.coverage == "quiet"]
    return text + f" Quiet: {_names(quiet, shown=5)}." if quiet else text


def code_intro(brief: Brief) -> str:
    symbols = _news_symbols(brief)
    if not symbols:
        return "Today's brief has no new items for your holdings."
    return f"Today's brief has news on {_names(symbols)}."


def _intro_is_stale(brief: Brief, dropped: Sequence[dict[str, str]]) -> bool:
    """QA S1: the intro may describe what was dropped. It is rebuilt when nothing with news is left, or when it names a
    dropped headline or a symbol that no longer has news."""
    if not dropped:
        return False
    news = set(_news_symbols(brief))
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


def trim_brief(brief: Brief, violations: Sequence[Violation]) -> Trim:
    """Story 4.14 AC1-AC3: drop, by code and with no model call, every part a violation points at, and keep the rest of
    the brief consistent: an emptied holding is quiet, a theme citing a section that lost an item goes (its refs are
    positions), and the teaser and SMS are rebuilt whenever anything is dropped."""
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
        # No model writes a replacement: the web page hides an empty market overview, and the email doesn't show it.
        changes["market"] = MarketSection(summary="", source_urls=[])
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


def rewrite_request(
    brief: Brief, violations: Sequence[Violation], ctx: ComposeContext, settings: Settings
) -> LLMRequest:
    user = (
        f"Title (use exactly): {ctx.title}\n\n"
        f"<brief_to_revise>\n{dumps(_brief_for_prompt(brief, ctx.mode))}\n</brief_to_revise>\n\n"
        f"<violations>\n{dumps([v.model_dump() for v in violations])}\n</violations>\n\n"
        f"<evidence>\n{dumps(_evidence(ctx))}\n</evidence>"
    )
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

    for cid, result in (await execute(llm, reqs, use_batch=use_batch, deadline=deadline, tag=tag)).items():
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
    first = await review_round(
        briefs, contexts, llm, settings, use_batch=use_batch, deadline=deadline, tag="review"
    )
    failed: dict[str, RoundOutcome] = {}
    for uid, outcome in first.items():
        if outcome.passed is None:
            status[uid] = _leave_pending(storage, recs[uid], {"first": outcome.notes()})
        elif outcome.passed:
            status[uid] = _mark_ready(
                storage, recs[uid], briefs[uid], by_user[uid], settings, "passed", {"first": outcome.notes()}
            )
        else:
            failed[uid] = outcome

    # Story 4.14: drop by code only what the reviewer objected to and re-review the rest, with no model call. Only a
    # brief with a violation code can't place gets the one rewrite. A theme is built by code from a fixed template, so a
    # rewrite can't re-word it: a failing theme is removed by code (Story 11.1 AC4), and a violation that only quotes a
    # theme's words removes the theme but still gets the rewrite when code can't place it (QA THM-009).
    notes: dict[str, dict[str, Any]] = {uid: {"first": outcome.notes()} for uid, outcome in failed.items()}
    candidates: dict[str, Brief] = {}
    rewrite_reqs: dict[str, LLMRequest] = {}
    for uid, outcome in failed.items():
        trim = trim_brief(briefs[uid], outcome.violations)
        # QA S3: a trim that changes nothing (a learning note or theme the brief doesn't have) did not handle it.
        if not trim.unmapped and trim.brief != briefs[uid]:
            candidates[uid] = _accept_trim(trim, contexts[uid], notes[uid])
            continue
        if trim.all_themes and briefs[uid].themes:  # the rewrite runs without the themes, as before
            contexts[uid].themes = []
            notes[uid]["themes_removed"] = True
        rewrite_reqs[f"rewrite-{uid}"] = rewrite_request(
            briefs[uid], outcome.violations, contexts[uid], settings
        )
    for cid, result in (
        await execute(llm, rewrite_reqs, use_batch=use_batch, deadline=deadline, tag="rewrite")
    ).items():
        uid = cid.removeprefix("rewrite-")
        try:
            if isinstance(result, LLMError):
                raise result
            rewritten = finalize_brief(result.parse(ComposerOutput), contexts[uid], base=briefs[uid])
        except (LLMError, ValidationError) as exc:
            notes[uid]["rewrite_error"] = str(exc)
            if isinstance(exc, DeadlineMissedError):
                status[uid] = _leave_pending(storage, recs[uid], notes[uid])
            else:
                _flag(storage, recs[uid], notes[uid])
                status[uid] = "flagged"
            continue
        # AC5: the teaser and SMS after a rewrite are built by code (on 2026-10-13 a rewrite's teaser said two
        # holdings with news had none).
        candidates[uid] = with_code_teaser(rewritten)
        notes[uid]["rebuilt"] = ["email_teaser", "sms_text"]

    def finish(uid: str, outcome: RoundOutcome, brief: Brief) -> None:
        if outcome.passed:
            if notes[uid].get("dropped"):
                fields = [d["field"] for d in notes[uid]["dropped"]]
                log.warning("review: brief %s for user %s published without %s", recs[uid].id, uid, fields)
            status[uid] = _mark_ready(
                storage, recs[uid], brief, by_user[uid], settings, "rewritten", notes[uid]
            )
        elif outcome.passed is None:
            status[uid] = _leave_pending(storage, recs[uid], notes[uid])
        else:
            notes[uid]["rejected_rewrite"] = brief.model_dump(mode="json")
            _flag(storage, recs[uid], notes[uid])
            status[uid] = "flagged"

    second = await review_round(
        candidates, contexts, llm, settings, use_batch=use_batch, deadline=deadline, tag="re-review"
    )
    # AC5: a brief that still fails gets one more trim (never a second rewrite) and a final review: 3 rounds at most.
    retry: dict[str, Brief] = {}
    for uid, outcome in second.items():
        notes[uid]["second"] = outcome.notes()
        if outcome.passed is False:
            trim = trim_brief(candidates[uid], outcome.violations)
            if not trim.unmapped and trim.brief != candidates[uid]:
                retry[uid] = _accept_trim(trim, contexts[uid], notes[uid])
                continue
        finish(uid, outcome, candidates[uid])
    third = (
        await review_round(
            retry, contexts, llm, settings, use_batch=use_batch, deadline=deadline, tag="final-review"
        )
        if retry
        else {}
    )
    for uid, outcome in third.items():
        notes[uid]["third"] = outcome.notes()
        finish(uid, outcome, retry[uid])
    return status
