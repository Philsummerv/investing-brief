"""Stage 5: policy review. Regex pre-check, then a structured LLM pass/fail; one rewrite, then flag.

Flagged briefs stay in status 'draft' and are never delivered.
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
from research.agents.composer import ComposeContext, composer_system, context_for, finalize_brief
from research.agents.digest_utils import domain_allowed, dumps
from research.config import SOURCE_DOMAINS, PersonalizationMode, Settings
from research.db import Storage
from research.deliver.render import render_brief, unsubscribe_token
from research.models import (
    EMAIL_TEASER_MAX,
    SMS_TEXT_MAX,
    Brief,
    BriefRecord,
    BriefTheme,
    ComposerOutput,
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

    # Story 11.1 AC4: a theme is built by code from a fixed template, so a rewrite can't re-word it. A failed theme is
    # removed by code; when every violation names the themes, the brief is re-reviewed without them and no rewrite call
    # is made. A violation that only quotes a theme's words still gets the normal rewrite (QA THM-009).
    themes_removed: set[str] = set()
    for uid, outcome in failed.items():
        if briefs[uid].themes and any(is_theme_violation(v, briefs[uid].themes) for v in outcome.violations):
            contexts[uid].themes = []
            themes_removed.add(uid)
    rewritten: dict[str, Brief] = {
        uid: briefs[uid].model_copy(update={"themes": []})
        for uid in themes_removed
        if all(names_theme(v) for v in failed[uid].violations)
    }
    rewrite_reqs = {
        f"rewrite-{uid}": rewrite_request(briefs[uid], outcome.violations, contexts[uid], settings)
        for uid, outcome in failed.items()
        if uid not in rewritten
    }
    for cid, result in (
        await execute(llm, rewrite_reqs, use_batch=use_batch, deadline=deadline, tag="rewrite")
    ).items():
        uid = cid.removeprefix("rewrite-")
        notes = {"first": failed[uid].notes()}
        try:
            if isinstance(result, LLMError):
                raise result
            rewritten[uid] = finalize_brief(result.parse(ComposerOutput), contexts[uid], base=briefs[uid])
        except (LLMError, ValidationError) as exc:
            notes["rewrite_error"] = str(exc)
            if isinstance(exc, DeadlineMissedError):
                status[uid] = _leave_pending(storage, recs[uid], notes)
            else:
                _flag(storage, recs[uid], notes)
                status[uid] = "flagged"

    second = await review_round(
        rewritten, contexts, llm, settings, use_batch=use_batch, deadline=deadline, tag="re-review"
    )
    # AC4: a theme that still fails after the rewrite is removed and the rest of the brief re-reviewed once more. A
    # theme is never the reason a brief that is otherwise clean is held.
    retry: dict[str, Brief] = {}
    for uid, outcome in second.items():
        if (
            outcome.passed is False
            and rewritten[uid].themes
            and all(names_theme(v) for v in outcome.violations)
        ):
            contexts[uid].themes = []
            retry[uid] = rewritten[uid].model_copy(update={"themes": []})
    third = (
        await review_round(
            retry, contexts, llm, settings, use_batch=use_batch, deadline=deadline, tag="theme-review"
        )
        if retry
        else {}
    )
    for uid, outcome in second.items():
        notes = {"first": failed[uid].notes(), "second": outcome.notes()}
        if uid in third:
            notes["third"] = third[uid].notes()
            outcome, rewritten[uid] = third[uid], retry[uid]
            themes_removed.add(uid)
        if uid in themes_removed:
            notes["themes_removed"] = True
        if outcome.passed:
            status[uid] = _mark_ready(
                storage, recs[uid], rewritten[uid], by_user[uid], settings, "rewritten", notes
            )
        elif outcome.passed is None:
            status[uid] = _leave_pending(storage, recs[uid], notes)
        else:
            notes["rejected_rewrite"] = rewritten[uid].model_dump(mode="json")
            _flag(storage, recs[uid], notes)
            status[uid] = "flagged"
    return status
