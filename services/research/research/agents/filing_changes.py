"""Story 8.2: what changed in a company's filings (docs/CONTRACTS.md#filing-changes).

For each new 10-K or 10-Q of a held stock, code fetches it and the earlier filing it is compared with from SEC EDGAR,
splits both into their standard sections, and finds the changed passages (`collect/filing_sections.py`). One model
call per filing (not per user) summarizes only those passages; code checks the result and stores one shared summary.
The holding's Company section shows it on the next trading day's brief (`brief_items`).

Off by default (founder decision F30): nothing runs unless FILING_CHANGES_ENABLED or FILING_CHANGES_FOUNDER_PREVIEW is
true, and with only the preview, only the holdings of readers whose email is in ADMIN_EMAILS are covered.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
from pydantic import ValidationError

from research.agents.claude_client import LLMClient, LLMError, LLMRequest, LLMResult, output_schema
from research.agents.digest_utils import clean_event_date, dumps
from research.calendar_utils import next_trading_day
from research.collect.edgar import (
    EdgarClient,
    accession_from_url,
    filing_index,
    normalize_cik,
    prior_filing,
    sec_fixtures_dir,
)
from research.collect.filing_sections import (
    SECTION_KEYS,
    SECTION_NAMES,
    ComparedSections,
    compare_filings,
    passage_index,
)
from research.collect.http import CollectorError, stage_deadline
from research.config import Settings
from research.db import Storage, StoredFilingChange
from research.models import (
    BriefSectionItem,
    EventDate,
    FilingChange,
    FilingChangeOutput,
    FilingChangeSummary,
    FilingCitation,
    FilingRef,
    Profile,
    ReviewResult,
)
from research.ops.budget import BudgetGate
from research.policy import (
    ADVICE_POLICY_FORMAT_ONLY,
    IMPORTANCE_RUBRIC,
    JUDGMENT_WORDS,
    find_directive_phrases,
)

log = logging.getLogger(__name__)

FORMS = (
    "10-K",
    "10-Q",
)  # amendments (/A) are left out: they usually restate a few pages, not the whole filing
SKIP_TYPES = frozenset({"etf", "mutual_fund"})  # no 10-K/10-Q (AC5)
MAX_CHANGES = 12
OVERVIEW_MAX = 300
CHANGE_SUMMARY_MAX = 400

SYSTEM = f"""\
You summarize what a public company changed between two of its SEC filings, for investingbrief.ai, an educational \
news service for US retail investors. You get the changed passages of the new filing and the earlier filing it is \
compared with, already found by code and grouped by section: Risk Factors, Legal Proceedings, and Management's \
Discussion and Analysis (MD&A). The response format is enforced by a schema.

Rules:
- Describe, never judge. Say what the company added, removed, or reworded ("added a risk factor about export limits \
on chips sold to China", "no longer describes the patent case with X as pending"). Never say whether a change is good \
or bad, positive or negative, encouraging or worrying, or what it means for the stock, its price, or its outlook. \
Never predict anything.
- Name the topic of a change, not its possible effects: "added a risk factor about tariffs on imported \
components", never "tariffs could hurt margins" or "may weigh on the shares". Don't restate what the company says \
might happen, and never mention the stock, its price, or the reader's holdings.
- Use only the passages given. Don't add facts, numbers, or context that aren't in them.
- `changes`: at most {MAX_CHANGES}, most significant first. One entry per distinct change: in Risk Factors one entry \
per risk factor added, removed, or materially reworded. Group passages that belong to the same change. Skip edits \
that only reorder, renumber, reformat, or update dates and figures in the same sentence.
- Each change: `section` (where its passages are), `kind` ("added": only in the new filing; "removed": only in the \
earlier one; "changed": reworded or expanded), `summary` (1-2 plain sentences, at most {CHANGE_SUMMARY_MAX} \
characters), and `passage_ids` (the ids of the passages it summarizes; every id must be from that section).
- `overview`: 1-2 plain sentences (at most {OVERVIEW_MAX} characters) naming the main changes. No ratings, no advice.
- `importance`: an integer from 1 to 5 for how significant the changes are to the company, by this rubric. It is \
never a likely price direction, a price impact, or a call to act:
{IMPORTANCE_RUBRIC}

Content policy that applies to everything you write:
{ADVICE_POLICY_FORMAT_ONLY}
"""


# QA S1: every summary is reviewed before it is stored, against the passages it summarizes (the web page shows the
# per-change text, which the brief's own review never sees).
REVIEW_SYSTEM = f"""\
You are the compliance reviewer for investingbrief.ai, an educational news service that is not a registered \
investment adviser. You check one AI-written summary of what a company changed between two SEC filings, before it is \
shown to retail investors. You also get the changed passages it was written from. The response format is enforced by \
a schema.

Fail the summary (passed=false) and list a violation for each instance of:
- prediction_as_fact or other: any prediction or likely effect, hedged or not ("could weigh on the shares", "may \
pressure margins next year", "suggests the stock may fall", "is likely to boost sales").
- other: any judgment of whether a change is good or bad for the company, its stock, or investors ("a clear \
positive", "a cause for concern", "signals improving fundamentals", "a red flag", "reassuring").
- directive_language: anything that tells the reader to act or to look at their own position ("consider reviewing \
your position", "worth trimming").
- missing_source: any statement not supported by the passages the change cites, a change whose `kind` (added, \
removed, changed) or section doesn't match its passages, or an overview claim that no change supports.
- price_target, timing_call, allocation, guarantee: as their names say.

Describing what the company added, removed, or reworded is allowed, including naming the topic of a risk factor or a \
lawsuit. Quote the exact offending text in `excerpt` and name the field (overview or changes[i].summary). Do not flag \
style. If there are no violations, return passed=true with an empty list.

Advice policy:
{ADVICE_POLICY_FORMAT_ONLY}
"""


@dataclass(frozen=True)
class Candidate:
    symbol: str
    form: str
    accession: str
    url: str
    filed_at: str


@dataclass
class FilingChangesReport:
    """Counts for the `filings` pipeline_runs row."""

    counts: dict[str, int] = field(default_factory=dict)
    deadline_missed: bool = False

    def add(self, key: str) -> None:
        self.counts[key] = self.counts.get(key, 0) + 1


def covered_symbols(storage: Storage, settings: Settings, profiles: Sequence[Profile]) -> list[str]:
    """Held stocks of the readers who can see filing changes: every reader with FILING_CHANGES_ENABLED, otherwise only
    those in ADMIN_EMAILS (the founder preview). Watchlist names are not covered (AC4: held tickers)."""
    readers = [p.user_id for p in profiles if settings.feature_visible_to("filing_changes", p.email)]
    if not readers:
        return []
    return sorted({h.symbol.upper() for h in storage.list_holdings(readers)})


def find_candidates(
    storage: Storage, settings: Settings, run_date: date, symbols: Sequence[str]
) -> list[Candidate]:
    """New 10-K and 10-Q filings collected for `symbols` in the last FILING_CHANGES_LOOKBACK_DAYS (calendar days, the
    run date included) that have no filing_changes row yet, oldest first."""
    if not symbols:
        return []
    securities = storage.get_securities(symbols)
    done = storage.filing_change_keys(symbols)
    found: dict[tuple[str, str], Candidate] = {}
    for back in range(settings.filing_changes_lookback_days):
        day = run_date - timedelta(days=back)
        for symbol, raw in storage.get_raw_ticker_data(day, symbols).items():
            security = securities.get(symbol)
            if (security.type if security else raw.type) in SKIP_TYPES:
                continue
            for filing in raw.filings:
                accession = accession_from_url(filing.url)
                if filing.form not in FORMS or accession is None or (symbol, accession) in done:
                    continue
                found.setdefault(
                    (symbol, accession),
                    Candidate(symbol, filing.form, accession, filing.url, filing.filed_at),
                )
    return sorted(found.values(), key=lambda c: (c.filed_at, c.symbol, c.accession))


def _passages_for_prompt(compared: ComparedSections) -> dict[str, Any]:
    return {
        SECTION_NAMES[key]: {
            "section": key,
            "title_in_new_filing": diff.new_title,
            "title_in_prior_filing": diff.prior_title,
            "passages": [p.as_prompt() for p in diff.passages],
        }
        for key, diff in compared.items()
        if diff.passages
    }


def expired_candidates(
    storage: Storage, settings: Settings, run_date: date, symbols: Sequence[str]
) -> list[Candidate]:
    """QA L2: new 10-K/10-Q filings collected on the day that just left the lookback window and never got a row. They
    won't be tried again; each is logged as a WARNING and counted as "expired"."""
    if not symbols:
        return []
    day = run_date - timedelta(days=settings.filing_changes_lookback_days)
    securities = storage.get_securities(symbols)
    done = storage.filing_change_keys(symbols)
    out = []
    for symbol, raw in storage.get_raw_ticker_data(day, symbols).items():
        security = securities.get(symbol)
        if (security.type if security else raw.type) in SKIP_TYPES:
            continue
        for filing in raw.filings:
            accession = accession_from_url(filing.url)
            if filing.form in FORMS and accession is not None and (symbol, accession) not in done:
                out.append(Candidate(symbol, filing.form, accession, filing.url, filing.filed_at))
    return out


def filing_changes_request(
    symbol: str, filing: FilingRef, prior: FilingRef, compared: ComparedSections, settings: Settings,
    problems: Sequence[str] = (),
) -> LLMRequest:  # fmt: skip
    sections = _passages_for_prompt(compared)
    user = (
        f"Company: {symbol}\n"
        f"New filing: Form {filing.form} filed {filing.filed_at} (period ended {filing.report_date or 'not stated'})\n"
        f"Compared with: Form {prior.form} filed {prior.filed_at} (period ended {prior.report_date or 'not stated'})"
        f"\n\n<changed_passages>\n{dumps(sections)}\n</changed_passages>"
    )
    if problems:
        user += (
            "\n\nYour previous output was rejected for these problems. Fix every one:\n<problems>\n"
            + "\n".join(f"- {p}" for p in problems)
            + "\n</problems>"
        )
    return LLMRequest(
        model=settings.model_filing_changes,
        system=SYSTEM,
        user=user,
        max_tokens=settings.max_tokens_structure,
        effort=settings.effort_structure,
        output_schema=output_schema(FilingChangeOutput),
        symbol=symbol,
    )


def wording_problems(text: str, where: str) -> list[str]:
    """Advice phrases (the brief pre-check's list) and good/bad judgments (AC2) in model-written text."""
    hits = [f"{where}: {h.rule} ({h.excerpt!r})" for h in find_directive_phrases(text, where)]
    hits += [
        f"{where}: judges the change ({m.group(0)!r}); describe it instead"
        for m in JUDGMENT_WORDS.finditer(text)
    ]
    return hits


def check_output(output: FilingChangeOutput, compared: ComparedSections) -> list[str]:
    """Everything code checks before a summary is stored. Any problem rejects the output."""
    problems: list[str] = []
    passages = passage_index(compared)
    if isinstance(output.importance, bool) or not 1 <= output.importance <= 5:
        problems.append(f"importance must be an integer from 1 to 5 (got {output.importance!r})")
    if not output.overview.strip():
        problems.append("overview is empty")
    elif len(output.overview) > OVERVIEW_MAX:
        problems.append(f"overview is over {OVERVIEW_MAX} characters")
    problems += wording_problems(output.overview, "overview")
    if not output.changes:
        problems.append("changes is empty; list at least one change")
    if len(output.changes) > MAX_CHANGES:
        problems.append(f"more than {MAX_CHANGES} changes")
    for i, change in enumerate(output.changes):
        where = f"changes[{i}]"
        if not change.summary.strip():
            problems.append(f"{where}.summary is empty")
        elif len(change.summary) > CHANGE_SUMMARY_MAX:
            problems.append(f"{where}.summary is over {CHANGE_SUMMARY_MAX} characters")
        problems += wording_problems(change.summary, f"{where}.summary")
        if not change.passage_ids:
            problems.append(f"{where}.passage_ids must cite at least one passage")
        for pid in change.passage_ids:
            passage = passages.get(pid)
            if passage is None:
                problems.append(f"{where}.passage_ids: {pid} is not a passage id")
            elif passage.section != change.section:
                problems.append(f"{where}.passage_ids: {pid} is in {passage.section}, not {change.section}")
    return problems


def review_request(
    symbol: str, output: FilingChangeOutput, compared: ComparedSections, settings: Settings
) -> LLMRequest:
    """QA S1: the reviewer model checks the whole summary (overview and every change) against the passages."""
    user = (
        f"Company: {symbol}\n\n"
        f"<summary>\n{dumps(output.model_dump(mode='json'))}\n</summary>\n\n"
        f"<changed_passages>\n{dumps(_passages_for_prompt(compared))}\n</changed_passages>"
    )
    return LLMRequest(
        model=settings.model_reviewer,
        system=REVIEW_SYSTEM,
        user=user,
        max_tokens=settings.max_tokens_reviewer,
        effort=settings.effort_reviewer,
        output_schema=output_schema(ReviewResult),
        symbol=symbol,
    )


def review_problems(result: LLMResult) -> list[str]:
    """The reviewer's violations as problems for the rewrite; empty when it passed. An unreadable verdict raises
    LLMError, so the filing is tried again on a later run instead of being stored unreviewed."""
    try:
        verdict = result.parse(ReviewResult)
    except ValidationError as exc:
        raise LLMError(f"invalid review output: {exc}") from exc
    if verdict.passed and not verdict.violations:
        return []
    found = [f"{v.field}: {v.rule} ({v.excerpt!r}): {v.explanation}" for v in verdict.violations]
    return found or [f"review failed: {verdict.summary}"]


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def change_headline(form: str, changes: Sequence[FilingChange]) -> str:
    """Code-built, from the counts: "New 10-Q: 2 risk factors added, 1 removed; Legal Proceedings changed"."""
    parts: list[str] = []
    risks = [c for c in changes if c.section == "risk_factors"]
    if risks:
        counts = [(kind, sum(1 for c in risks if c.kind == kind)) for kind in ("added", "removed", "changed")]
        shown = [(kind, n) for kind, n in counts if n]
        first_kind, first_n = shown[0]
        words = [f"{_plural(first_n, 'risk factor')} {first_kind}"] + [f"{n} {kind}" for kind, n in shown[1:]]
        parts.append(", ".join(words))
    for key in ("legal_proceedings", "mdna"):
        if any(c.section == key for c in changes):
            parts.append(f"{'MD&A' if key == 'mdna' else SECTION_NAMES[key]} changed")
    return f"New {form}: " + "; ".join(parts)


def build_summary(
    symbol: str, filing: FilingRef, prior: FilingRef, output: FilingChangeOutput, compared: ComparedSections
) -> FilingChangeSummary:
    """Ordered by section, then as the model ranked them. Every change cites its section in both filings."""
    changes = []
    for key in SECTION_KEYS:
        diff = compared.get(key)
        if diff is None:
            continue
        for entry in output.changes:
            if entry.section != key:
                continue
            changes.append(
                FilingChange(
                    section=key,
                    kind=entry.kind,
                    summary=" ".join(entry.summary.split()),
                    cites=[
                        FilingCitation(filing="new", section_title=diff.new_title, url=filing.url),
                        FilingCitation(filing="prior", section_title=diff.prior_title, url=prior.url),
                    ],
                )
            )
    return FilingChangeSummary(
        symbol=symbol,
        form=filing.form,
        filing=filing,
        prior=prior,
        headline=change_headline(filing.form, changes),
        overview=" ".join(output.overview.split()),
        importance=output.importance,
        changes=changes,
        sections_compared=list(compared),
        sections_restructured=list(compared.skipped),
        figures_only_updates=sum(d.figures_only_updates for d in compared.values()),
        truncated=any(d.truncated for d in compared.values()),
    )


def _parse(result: LLMResult, compared: ComparedSections) -> tuple[FilingChangeOutput | None, list[str]]:
    try:
        output = result.parse(FilingChangeOutput)
    except (LLMError, ValidationError) as exc:
        return None, [f"output did not match the schema: {exc}"]
    return output, check_output(output, compared)


async def summarize(
    symbol: str,
    filing: FilingRef,
    prior: FilingRef,
    compared: ComparedSections,
    llm: LLMClient,
    settings: Settings,
) -> tuple[FilingChangeSummary | None, str | None, int, int, list[str]]:
    """(summary or None, model, input tokens, output tokens, problems). Each draft must pass code's checks and then
    the reviewer (QA S1). One rewrite with the problems listed, then give up. Tokens add up every call, reviews
    included."""
    tag = f"filings:{symbol}:{filing.accession}"
    model, tokens_in, tokens_out = None, 0, 0
    problems: list[str] = []
    for attempt in range(2):
        req = filing_changes_request(symbol, filing, prior, compared, settings, problems)
        result = await llm.complete(req, tag=tag if attempt == 0 else f"{tag}:retry")
        model = result.model
        tokens_in += result.input_tokens
        tokens_out += result.output_tokens
        output, problems = _parse(result, compared)
        if output is not None and not problems:
            verdict = await llm.complete(
                review_request(symbol, output, compared, settings), tag=f"{tag}:review{attempt + 1}"
            )
            tokens_in += verdict.input_tokens
            tokens_out += verdict.output_tokens
            problems = review_problems(verdict)
            if not problems:
                return (
                    build_summary(symbol, filing, prior, output, compared),
                    model,
                    tokens_in,
                    tokens_out,
                    [],
                )
        log.warning("filing changes %s %s: rejected output (attempt %d): %s", symbol, filing.accession,
                    attempt + 1, "; ".join(problems))  # fmt: skip
    return None, model, tokens_in, tokens_out, problems


async def process(
    candidate: Candidate,
    *,
    edgar: EdgarClient,
    llm: LLMClient,
    settings: Settings,
    cik: str | None,
    run_date: date,
) -> StoredFilingChange:
    """One filing, start to end. Network failures raise CollectorError (the filing is tried again on a later run)."""
    row = StoredFilingChange(
        symbol=candidate.symbol,
        form=candidate.form,
        accession=candidate.accession,
        filed_at=date.fromisoformat(candidate.filed_at),
        status="failed",
        brief_date=next_trading_day(run_date),
    )
    cik = cik or await edgar.cik_for(candidate.symbol)
    if cik is None:
        raise CollectorError("CIK not found")
    index = filing_index(await edgar.submissions(normalize_cik(cik)), FORMS)
    current = next((f for f in index if f.accession == candidate.accession), None)
    if current is None:
        current = FilingRef(form=candidate.form, accession=candidate.accession, filed_at=candidate.filed_at,
                            url=candidate.url)  # fmt: skip
    prior = prior_filing(index, current)
    if prior is None:
        row.status, row.error = "no_prior", "EDGAR lists no earlier filing of this form"
        return row
    row.prior_accession = prior.accession
    new_document, prior_document = await edgar.document(current.url), await edgar.document(prior.url)
    compared = await asyncio.to_thread(compare_filings, new_document, prior_document)
    if not compared:
        skipped = "; ".join(f"{SECTION_NAMES[k]}: {why}" for k, why in compared.skipped.items())
        row.status = "unparsed"
        row.error = (
            f"no comparable section ({skipped})" if skipped else "no standard section found in both filings"
        )
        return row
    if compared.skipped:
        log.info("filing changes %s %s: left out %s", candidate.symbol, candidate.accession, compared.skipped)
    if not any(d.passages for d in compared.values()):
        row.status, row.error = "no_changes", "no changed passages in the compared sections"
        return row
    summary, model, tokens_in, tokens_out, problems = await summarize(
        candidate.symbol, current, prior, compared, llm, settings
    )
    row.model, row.input_tokens, row.output_tokens = model, tokens_in, tokens_out
    if summary is None:
        row.error = "; ".join(problems)[:2000]
        return row
    row.status, row.summary = "ready", summary
    return row


async def run_filing_changes(
    storage: Storage,
    llm: LLMClient,
    settings: Settings,
    run_date: date,
    profiles: Sequence[Profile],
    *,
    http: httpx.AsyncClient,
    budget: BudgetGate | None = None,
    deadline: datetime | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> FilingChangesReport:
    """One filing at a time (SEC's rate limit is shared, and there are only a few a day). With a deadline, no new
    filing starts after deadline - BATCH_FALLBACK_MARGIN_MINUTES and a running one is cancelled at the deadline; with a
    budget gate, nothing starts once today's spend reaches LLM_DAILY_BUDGET_USD. Skipped filings are tried again on the
    next run while they are inside the lookback window."""
    report = FilingChangesReport()
    symbols = covered_symbols(storage, settings, profiles)
    candidates = find_candidates(storage, settings, run_date, symbols)
    report.counts = {"symbols": len(symbols), "filings": len(candidates)}
    for gone in expired_candidates(storage, settings, run_date, symbols):
        log.warning("filing changes %s %s %s left the %d-day lookback without a summary; it won't be tried again",
                    gone.symbol, gone.form, gone.accession, settings.filing_changes_lookback_days)  # fmt: skip
        report.add("expired")
    if not candidates:
        return report
    cutoff = deadline - timedelta(minutes=settings.batch_fallback_margin_minutes) if deadline else None
    edgar = EdgarClient(
        http, settings.sec_user_agent, min_interval=settings.sec_min_interval_seconds,
        attempts=settings.http_attempts, fixtures_dir=sec_fixtures_dir(settings),
    )  # fmt: skip
    securities = storage.get_securities(symbols)
    token = stage_deadline.set(deadline)
    try:
        for candidate in candidates:
            if cutoff is not None and clock() >= cutoff:
                log.warning("filing changes: past cutoff %s; %s %s waits for the next run", cutoff,
                            candidate.symbol, candidate.accession)  # fmt: skip
                report.add("deferred")
                report.deadline_missed = True
                continue
            if budget is not None and await budget.check() == "over":
                log.warning("filing changes: daily LLM budget reached; %s %s waits for the next run",
                            candidate.symbol, candidate.accession)  # fmt: skip
                report.add("deferred")
                continue
            security = securities.get(candidate.symbol)
            work = process(candidate, edgar=edgar, llm=llm, settings=settings, run_date=run_date,
                           cik=security.cik if security else None)  # fmt: skip
            try:
                if deadline is None:
                    row = await work
                else:
                    row = await asyncio.wait_for(work, timeout=max(0.0, (deadline - clock()).total_seconds()))
            except TimeoutError:
                log.warning(
                    "filing changes %s %s cancelled at the deadline", candidate.symbol, candidate.accession
                )
                report.add("deferred")
                report.deadline_missed = True
                continue
            except (CollectorError, LLMError) as exc:
                log.warning("filing changes %s %s: %s; trying again next run", candidate.symbol,
                            candidate.accession, exc)  # fmt: skip
                report.add("errors")
                continue
            except Exception:  # one filing must never sink the others (or the analyze job)
                log.exception("filing changes %s %s crashed; trying again next run", candidate.symbol,
                              candidate.accession)  # fmt: skip
                report.add("errors")
                continue
            storage.upsert_filing_change(row)
            report.add(row.status)
            log.info(
                "filing changes %s %s %s: %s",
                candidate.symbol,
                candidate.form,
                candidate.accession,
                row.status,
            )
    finally:
        stage_deadline.reset(token)
    return report


def brief_items(changes: Sequence[StoredFilingChange], run_date: date) -> list[BriefSectionItem]:
    """AC5: one Company item per ready summary, built by code. The composer may re-word only the headline and the
    summary; the reviewer checks it like any other item."""
    items = []
    for change in changes:
        s = change.summary
        if change.status != "ready" or s is None:
            continue
        items.append(
            BriefSectionItem(
                headline=s.headline,
                summary=s.overview,
                importance=s.importance,
                category="filing",
                source_urls=[s.filing.url, s.prior.url],
                published_at=s.filing.filed_at,
                event_date=clean_event_date(
                    EventDate(value=s.filing.filed_at, precision="day", kind="announced"), run_date
                ),
                filing_change_id=change.id or None,
            )
        )
    return items


def evidence(changes: Sequence[StoredFilingChange]) -> list[dict[str, Any]]:
    """The stored summaries behind a brief's filing items, for the reviewer and the rewriter."""
    return [c.summary.model_dump(mode="json") for c in changes if c.summary is not None]
