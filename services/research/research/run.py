"""CLI entry point: python -m research.run --stage all --date today [--dry-run]."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
from pydantic import SecretStr

from research.agents.claude_client import BatchingLLM, LazyClaudeClient, LLMClient, batch_skip_reason
from research.agents.composer import compose, context_for
from research.agents.digest_utils import is_degraded, is_limited, is_unavailable
from research.agents.filing_changes import run_filing_changes
from research.agents.macro import run_macro
from research.agents.reviewer import review
from research.agents.sector import run_sector
from research.agents.ticker_analyst import analyze
from research.calendar_utils import MARKET_TZ, is_trading_day, market_today, stage_deadline
from research.collect.collector import collect, unique_symbols
from research.collect.market_data import build_provider
from research.config import Settings, get_settings
from research.db import InMemoryStorage, PostgresStorage, Storage
from research.deliver.deliverer import HttpSenders, Senders, deliver
from research.deliver.render import render_brief
from research.models import Brief, Profile
from research.ops.alerts import raise_alert
from research.ops.budget import BudgetGate
from research.ops.usage import StorageUsageRecorder, UsageRow
from research.pipeline_runs import StageRun, record_skipped, utc_now

log = logging.getLogger("research.run")

# PRD v0.5: macro runs before analyze, so the ticker analysts can attach its shared macro items (FR16).
# Story 8.2: "filings" (what changed in new 10-K/10-Q filings) runs after the analysts, inside the analyze job; its
# summaries reach the next trading day's brief. It does nothing while both FILING_CHANGES_* switches are off.
STAGES = ("collect", "macro", "analyze", "filings", "compose", "review", "deliver")


def parse_stages(value: str) -> tuple[str, ...]:
    requested = {s.strip() for s in value.split(",") if s.strip()}
    if "all" in requested:
        return STAGES
    unknown = requested - set(STAGES)
    if unknown or not requested:
        raise argparse.ArgumentTypeError(
            f"unknown stage(s) {sorted(unknown)}; choose from {', '.join(STAGES)}, all"
        )
    return tuple(s for s in STAGES if s in requested)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m research.run",
        description="investingbrief.ai morning pipeline. Each stage reads and writes Postgres and can be rerun alone.",
    )
    parser.add_argument(
        "--stage",
        type=parse_stages,
        default=STAGES,
        help=f"comma-separated stages to run in pipeline order: {','.join(STAGES)} or all (default: all)",
    )
    parser.add_argument(
        "--date", default="today", help="run date YYYY-MM-DD, or 'today' in US/Eastern (default)"
    )
    parser.add_argument(
        "--user", action="append", dest="users", metavar="USER_ID", help="limit to a user (repeatable)"
    )
    parser.add_argument(
        "--symbols", help="comma-separated symbols to collect/analyze instead of all held symbols"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="work on an in-memory copy, write out/<user>/brief.html, brief.txt, sms.txt, digests.json; send nothing",
    )
    parser.add_argument(
        "--fixtures", type=Path, help="load an InMemoryStorage from this JSON file instead of Postgres"
    )
    parser.add_argument(
        "--no-batch", action="store_true", help="call the Messages API directly instead of Batches"
    )
    parser.add_argument(
        "--force", action="store_true", help="redo work that already exists and run on market holidays"
    )
    parser.add_argument(
        "--ignore-deadlines",
        action="store_true",
        help="don't enforce DEADLINE_*_ET (manual reruns). Implied by --dry-run and --no-batch",
    )
    parser.add_argument(
        "--out", type=Path, default=Path("out"), help="dry-run output directory (default: out)"
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    # Hidden: pin "now" (ISO 8601 with offset) so the deliver stage is due in CI (Story 3.7).
    parser.add_argument("--now", type=parse_now, default=None, help=argparse.SUPPRESS)
    return parser.parse_args(argv)


def parse_now(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise argparse.ArgumentTypeError("--now needs a UTC offset, e.g. 2026-09-16T12:00:00+00:00")
    return parsed


def build_llm(settings: Settings, storage: Storage | TeeLedger | None = None) -> LLMClient:
    """Real Claude writes an llm_usage row per call into `storage` (docs/CONTRACTS.md#llm-usage)."""
    if settings.research_fake_llm:
        from research.testing import require_test_seams_allowed
        from research.testing.fake_llm import FakeLLM

        require_test_seams_allowed("RESEARCH_FAKE_LLM")
        log.warning("RESEARCH_FAKE_LLM=1: using canned model output, not Claude")
        return FakeLLM()
    recorder = StorageUsageRecorder(storage) if storage is not None else None
    return LazyClaudeClient(settings, recorder=recorder)


# Slack on top of the settle wait for its last requests (each capped at 30 s, no retries). The wait itself ends by
# the last deadline + 2 min, and the jobs are killed 5 min after it.
SETTLE_OVERRUN_SECONDS = 60.0


def settle_wait_seconds(settings: Settings, stage_deadlines_run: Sequence[datetime], now: datetime) -> float:
    """How long the end-of-run batch settling may wait: BATCH_SETTLE_MAX_SECONDS, but never past the last deadline of
    the stages this job ran plus BATCH_SETTLE_GRACE_MINUTES, so it stays inside the Cloud Run --task-timeout
    (infra/deploy.sh gives each job 5 minutes past its last stage deadline). Manual runs have no deadlines."""
    wait = settings.batch_settle_max_seconds
    if stage_deadlines_run:
        limit = max(stage_deadlines_run) + timedelta(minutes=settings.batch_settle_grace_minutes)
        wait = min(wait, (limit - now).total_seconds())
    return max(wait, 0.0)


async def settle_llm_usage(llm: LLMClient, wait_seconds: float) -> None:
    """Story 3.13: ledger rows for batch items billed after the stage stopped reading their batch."""
    settle = getattr(llm, "settle_batches", None)
    if settle is None:
        return
    try:
        # A hard stop on top of settle's own wait, so a hung download can't outlast the Cloud Run task timeout.
        await asyncio.wait_for(settle(wait_seconds), timeout=wait_seconds + SETTLE_OVERRUN_SECONDS)
    except TimeoutError:
        log.warning("llm_usage: settling unread batches stopped after %.0fs; their late rows are missing "
                    "(docs/runbooks/cost-reconciliation.md)", wait_seconds + SETTLE_OVERRUN_SECONDS)  # fmt: skip
    except Exception:
        log.exception("llm_usage: settling unread batches failed")


class TeeLedger:
    """Dry-run ledger sink: each row goes to the in-memory snapshot, so the dry run's own BudgetGate still sees (and
    caps) its spend, and to Postgres, where the spend really counts toward today's LLM_DAILY_BUDGET_USD."""

    def __init__(self, *sinks: Storage) -> None:
        self._sinks = sinks

    def insert_llm_usage(self, row: UsageRow) -> None:
        failure: Exception | None = None
        for sink in self._sinks:
            try:
                sink.insert_llm_usage(row)
            except Exception as exc:  # still try the others; the recorder logs the first failure
                failure = failure or exc
        if failure is not None:
            raise failure


def open_dry_run_ledger(args: argparse.Namespace, settings: Settings) -> Storage | None:
    """A dry run works on an in-memory snapshot, but its Claude calls are real and billed, so their llm_usage rows
    also go to Postgres (Story 3.13). None without a real ledger to write to, or without real Claude."""
    if not args.dry_run or args.fixtures or not settings.database_url or settings.research_fake_llm:
        return None
    return PostgresStorage(settings.database_url)


def build_senders(settings: Settings, http: httpx.AsyncClient) -> Senders:
    if settings.research_fake_senders:
        from research.testing import require_test_seams_allowed
        from research.testing.fake_senders import RecordingSenders

        require_test_seams_allowed("RESEARCH_FAKE_SENDERS")
        log.warning("RESEARCH_FAKE_SENDERS=1: recording sends, not calling Resend or Twilio")
        return RecordingSenders()
    return HttpSenders(http, settings)


def resolve_date(value: str) -> date:
    return market_today() if value == "today" else date.fromisoformat(value)


def open_storage(args: argparse.Namespace, settings: Settings, run_date: date) -> Storage:
    if args.fixtures:
        return InMemoryStorage.from_fixture(args.fixtures)
    if not settings.database_url:
        raise SystemExit("DATABASE_URL is not set (or pass --fixtures)")
    pg = PostgresStorage(settings.database_url)
    if not args.dry_run:
        return pg
    try:
        return InMemoryStorage.snapshot_from(pg, run_date, args.users)
    finally:
        pg.close()


def write_dry_run_outputs(
    storage: Storage, settings: Settings, run_date: date, profiles: Sequence[Profile], out: Path
) -> None:
    for profile in profiles:
        record = storage.get_brief(profile.user_id, run_date)
        if record is None:
            log.info("dry-run: no brief for %s", profile.user_id)
            continue
        ctx = context_for(storage, profile, run_date, settings)
        brief = Brief.model_validate(record.items)
        # brief.html / brief.txt are the teaser email (FR45); the full four-section brief is under "brief" below.
        rendered = render_brief(brief, profile, run_date, settings, brief_id=record.id)
        folder = out / profile.user_id
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "brief.html").write_text(rendered.html, encoding="utf-8")
        (folder / "brief.txt").write_text(rendered.text, encoding="utf-8")
        (folder / "sms.txt").write_text(rendered.sms, encoding="utf-8")
        symbols = [w.symbol for w in ctx.weights] if ctx else []
        digests = {
            "date": run_date.isoformat(),
            "review_status": record.review_status,
            "status": record.status,
            "review_notes": record.review_notes,
            "weights": {w.symbol: w.weight_pct for w in ctx.weights} if ctx else {},
            "ticker_digests": {
                s: d.digest.model_dump(mode="json")
                for s, d in storage.get_ticker_digests(run_date, symbols).items()
            },
            "market_digest": ctx.market.model_dump(mode="json") if ctx and ctx.market else None,
            "brief": brief.model_dump(mode="json"),
        }
        (folder / "digests.json").write_text(json.dumps(digests, indent=2), encoding="utf-8")
        log.info("dry-run: wrote %s (review_status=%s)", folder, record.review_status)


def batched(
    llm: LLMClient,
    settings: Settings,
    deadline: datetime,
    research_cutoff: datetime,
    clock: Callable[[], datetime],
) -> BatchingLLM:
    """Hybrid (founder decision 2026-10-05): research calls go to the Batches API and are waited for until
    `research_cutoff`; structuring calls until `deadline - BATCH_FALLBACK_MARGIN_MINUTES`. Anything not back by
    then runs synchronously before `deadline`."""
    return BatchingLLM(
        llm,
        deadline=deadline,
        wait_until_for=lambda tag: research_cutoff if tag.endswith(":research") else None,
        gather_seconds=settings.batch_gather_seconds,
        fallback_margin_minutes=settings.batch_fallback_margin_minutes,
        min_wait_minutes=settings.batch_min_wait_minutes,
        clock=clock,
    )


def research_llm(
    llm: LLMClient,
    settings: Settings,
    stage: str,
    run_date: date,
    deadlines: dict[str, datetime],
    clock: Callable[[], datetime],
    *,
    enabled: bool,
) -> tuple[LLMClient, int | None]:
    """The client (and dispatch concurrency) for the sector or analyze stage. Batch first only if batching is on
    and at least BATCH_MIN_WAIT_MINUTES remain before the stage's research cutoff; otherwise all sync."""
    if not enabled:
        return llm, None
    cutoff = stage_deadline(
        run_date, settings.batch_cutoff_sector_et if stage == "sector" else settings.batch_cutoff_analyze_et
    )
    skip = batch_skip_reason(cutoff, clock(), settings.batch_min_wait_minutes)
    if skip is not None:
        log.info("llm mode stage=%s: sync only (%s)", stage, skip)
        return llm, None
    log.info("llm mode stage=%s: batch first; research not back by %s runs sync (RESEARCH_BATCH_ENABLED=true)",
             stage, cutoff.astimezone(MARKET_TZ).strftime("%H:%M ET"))  # fmt: skip
    return batched(llm, settings, deadlines[stage], cutoff, clock), settings.analyst_batch_concurrency


def llm_mode(
    args: argparse.Namespace, settings: Settings, deadlines: dict[str, datetime]
) -> tuple[bool, str]:
    """(use batches?, why) for the stages that can batch. Logged once per run and per stage."""
    if args.no_batch:
        return False, "--no-batch"
    if not settings.research_batch_enabled:
        return False, "RESEARCH_BATCH_ENABLED=false"
    if not deadlines:
        return False, "no deadlines (manual run)"
    return True, "RESEARCH_BATCH_ENABLED=true"


def stage_deadlines(settings: Settings, run_date: date) -> dict[str, datetime]:
    """docs/CONTRACTS.md#pipeline-schedule. Macro and the shared sector step have soft deadlines inside the analyze
    window, so the ticker analysts keep most of it; deliver has none."""
    return {
        "collect": stage_deadline(run_date, settings.deadline_collect_et),
        "macro": stage_deadline(run_date, settings.deadline_macro_et),
        "sector": stage_deadline(run_date, settings.deadline_sector_et),
        "analyze": stage_deadline(run_date, settings.deadline_analyze_et),
        # Story 8.2: inside the analyze job, after the analysts, so it shares their deadline.
        "filings": stage_deadline(run_date, settings.deadline_analyze_et),
        "compose": stage_deadline(run_date, settings.deadline_compose_et),
        "review": stage_deadline(run_date, settings.deadline_review_et),
    }


def _compose_counts(
    storage: Storage, run_date: date, profiles: Sequence[Profile]
) -> tuple[dict[str, int], bool]:
    records = storage.list_briefs(dates=[run_date], user_ids=[p.user_id for p in profiles])
    failed = [r for r in records if r.status == "failed"]
    missed = any((r.review_notes or {}).get("compose_failure") == "deadline_missed" for r in failed)
    composed = sum(1 for r in records if r.status != "failed")
    return {"users": len(profiles), "composed": composed, "failed": len(failed)}, missed


def _analyze_counts(storage: Storage, run_date: date, symbols: Sequence[str]) -> tuple[dict[str, int], bool]:
    digests = storage.get_ticker_digests(run_date, symbols)
    models = [d.model for d in digests.values()]
    limited = sum(1 for m in models if is_limited(m))
    unavailable = sum(1 for m in models if is_unavailable(m))
    counts = {
        "symbols": len(symbols),
        "quiet": sum(1 for m in models if m is None),
        "analyzed": sum(1 for m in models if m and not is_degraded(m)),
        "limited": limited,
        "unavailable": unavailable,
        "degraded": limited + unavailable,
        "failed": len(symbols) - len(digests),
    }
    return counts, any(is_degraded(m) and m.endswith(":deadline") for m in models)


async def _alert_flagged(
    storage: Storage, settings: Settings, http: httpx.AsyncClient, run_date: date, statuses: dict[str, str]
) -> None:
    """Story 4.14 AC6 / 4.15 AC5: one founder alert per brief held in full (a brief published with items dropped or
    re-worded is only logged; its review_notes list what went, and `held` says why a brief was held)."""
    for user_id in sorted(uid for uid, s in statuses.items() if s == "flagged"):
        try:
            await raise_alert(
                storage, settings, http, kind="brief_flagged", dedupe_key=f"{run_date}:{user_id}",
                alert_date=run_date, subject=f"Brief held by the safety check for user {user_id} on {run_date}",
                body="The safety check still objected after the flagged parts were fixed or dropped, or too little "
                "was left to be worth sending, so this reader gets no brief today. The reasons are in the brief's "
                "review_notes (held: out_of_rounds, not_fixable, rewrite_failed or not_worth_sending).",
                detail={"user_id": user_id},
            )  # fmt: skip
        except Exception:  # an alert never fails the review stage
            log.exception("review: could not raise the brief_flagged alert for user %s", user_id)
    # QA L4: a brief the review could not finish (an outage or the review deadline) is not sent either; say so.
    for user_id in sorted(uid for uid, s in statuses.items() if s == "pending"):
        try:
            await raise_alert(
                storage, settings, http, kind="brief_flagged", dedupe_key=f"{run_date}:{user_id}:pending",
                alert_date=run_date, subject=f"Brief not reviewed in time for user {user_id} on {run_date}",
                body="The safety review could not finish (a model outage or the review deadline), so this brief is "
                "unreviewed and won't be sent unless the review stage is run again. Details are in the brief's "
                "review_notes.",
                detail={"user_id": user_id, "review_status": "pending"},
            )  # fmt: skip
        except Exception:
            log.exception("review: could not raise the pending-brief alert for user %s", user_id)


async def run_pipeline(
    args: argparse.Namespace,
    settings: Settings,
    storage: Storage,
    llm: LLMClient,
    *,
    http: httpx.AsyncClient | None = None,
    now: datetime | None = None,
    clock: Callable[[], datetime] = utc_now,
) -> int:
    run_date = resolve_date(args.date)
    stages: tuple[str, ...] = args.stage
    if "filings" in stages and not settings.feature_active("filing_changes"):
        # Off by default (F30): no pipeline_runs row (not even "skipped"), no EDGAR call, no model call.
        log.info(
            "filings: FILING_CHANGES_ENABLED and FILING_CHANGES_FOUNDER_PREVIEW are false; not running it"
        )
        stages = tuple(s for s in stages if s != "filings")

    if not settings.pipeline_enabled:
        log.warning("PIPELINE_ENABLED=false; skipping %s", ",".join(stages))
        for stage in stages:
            record_skipped(storage, run_date, stage, "PIPELINE_ENABLED=false", clock=clock)
        return 0

    research_stages = [s for s in stages if s != "deliver"]
    if research_stages and not is_trading_day(run_date) and not args.force:
        log.info("market closed on %s; skipping %s", run_date, ",".join(research_stages))
        for stage in research_stages:
            record_skipped(storage, run_date, stage, "market closed", clock=clock)
        research_stages = []

    enforce_deadlines = not (args.ignore_deadlines or args.dry_run or args.no_batch)
    deadlines = stage_deadlines(settings, run_date) if enforce_deadlines else {}
    # Compose and review batch in manual runs too (they wait for the batch); sector and analysts only with deadlines.
    use_batch = not args.no_batch and settings.research_batch_enabled
    research_batching, batch_reason = llm_mode(args, settings, deadlines)
    profiles = storage.list_profiles(args.users)
    symbols = (
        sorted({s.strip().upper() for s in args.symbols.split(",") if s.strip()})
        if args.symbols
        else unique_symbols(storage, [p.user_id for p in profiles])
    )
    log.info(
        "run date=%s stages=%s users=%d symbols=%d dry_run=%s deadlines=%s",
        run_date, ",".join(stages), len(profiles), len(symbols), args.dry_run, enforce_deadlines,
    )  # fmt: skip

    owns_http = http is None
    http = http or httpx.AsyncClient(timeout=settings.http_timeout_seconds, follow_redirects=True)
    market = build_provider(settings, http)
    exit_code = 0
    try:
        if "collect" in research_stages:
            with StageRun(
                storage, run_date, "collect", deadline=deadlines.get("collect"), clock=clock
            ) as run:
                results = await collect(
                    storage, settings, run_date, symbols, http=http, market=market,
                    deadline=deadlines.get("collect"), clock=clock,
                )  # fmt: skip
                missed = sum(1 for r in results.values() if "collect: deadline" in r.errors)
                run.counts = {"symbols": len(symbols), "collected": len(results) - missed, "failed": missed}
                run.partial, run.deadline_missed = missed > 0, missed > 0

        async def macro_stage() -> None:
            log.info("llm mode stage=macro: sync (always; one call pair a day)")
            with StageRun(storage, run_date, "macro", deadline=deadlines.get("macro"), clock=clock) as run:
                await run_macro(
                    storage, llm, settings, run_date, force=args.force, http=http, market=market,
                    deadline=deadlines.get("macro"), clock=clock, dispatch_margin_minutes=0,
                )  # fmt: skip
                stored = storage.get_market_digest(run_date)
                degraded = stored is None or stored.model == "fallback"
                run.counts = {"degraded": 1} if degraded else {"analyzed": 1}
                run.partial = degraded

        # Macro (synchronous) runs alongside the sector step; the analysts wait for both, since they attach macro
        # and sector items (docs/CONTRACTS.md#pipeline-schedule).
        macro_task = asyncio.create_task(macro_stage()) if "macro" in research_stages else None
        if macro_task is not None:
            await asyncio.sleep(0)  # let macro start (and log its ledger row) before the sector step
        try:
            if "analyze" in research_stages:
                with StageRun(
                    storage, run_date, "analyze", deadline=deadlines.get("analyze"), clock=clock
                ) as run:
                    # Shared sector items, once per SIC industry (Story 3.9), before the analysts that attach them.
                    budget = BudgetGate(storage, settings, http=http, clock=clock)
                    if not research_batching:
                        log.info("llm mode stage=sector,analyze: sync only (%s)", batch_reason)
                    sector_llm, sector_concurrency = research_llm(
                        llm, settings, "sector", run_date, deadlines, clock, enabled=research_batching
                    )
                    await run_sector(
                        storage, sector_llm, settings, run_date,
                        storage.get_raw_ticker_data(run_date, symbols).values(),
                        force=args.force, budget=budget, deadline=deadlines.get("sector"), clock=clock,
                        dispatch_margin_minutes=0, concurrency=sector_concurrency,
                    )  # fmt: skip
                    if macro_task is not None:
                        await asyncio.gather(
                            macro_task, return_exceptions=True
                        )  # its StageRun records a failure
                    # Decided now, when the analysts actually start: a late start runs them sync from the start.
                    analyst_llm, analyst_concurrency = research_llm(
                        llm, settings, "analyze", run_date, deadlines, clock, enabled=research_batching
                    )
                    await analyze(
                        storage, analyst_llm, settings, run_date,
                        symbols, force=args.force, deadline=deadlines.get("analyze"), clock=clock, budget=budget,
                        holdings=storage.list_holdings([p.user_id for p in profiles]) if profiles else [],
                        concurrency=analyst_concurrency,
                    )  # fmt: skip
                    run.counts, run.deadline_missed = _analyze_counts(storage, run_date, symbols)
                    run.partial = run.counts["degraded"] > 0 or run.counts["failed"] > 0
        finally:
            outcome = await asyncio.gather(macro_task, return_exceptions=True) if macro_task else []
        if outcome and isinstance(outcome[0], BaseException):
            raise outcome[0]  # as before the macro step ran concurrently: a crash fails the job
        if "filings" in research_stages:
            with StageRun(
                storage, run_date, "filings", deadline=deadlines.get("filings"), clock=clock
            ) as run:
                report = await run_filing_changes(
                    storage, llm, settings, run_date, profiles, http=http,
                    budget=BudgetGate(storage, settings, http=http, clock=clock),
                    deadline=deadlines.get("filings"), clock=clock,
                )  # fmt: skip
                run.counts, run.deadline_missed = report.counts, report.deadline_missed
                run.partial = bool(report.counts.get("errors") or report.counts.get("deferred"))
        if {"compose", "review"} & set(research_stages):
            log.info("llm mode stage=compose,review: %s",
                     "batch first, sync after deadline - BATCH_FALLBACK_MARGIN_MINUTES" if use_batch
                     else "sync only (" + ("--no-batch" if args.no_batch else "RESEARCH_BATCH_ENABLED=false") + ")")  # fmt: skip
        if "compose" in research_stages:
            with StageRun(
                storage, run_date, "compose", deadline=deadlines.get("compose"), clock=clock
            ) as run:
                await compose(
                    storage, llm, settings, run_date, profiles, use_batch=use_batch, force=args.force,
                    deadline=deadlines.get("compose"),
                )  # fmt: skip
                run.counts, run.deadline_missed = _compose_counts(storage, run_date, profiles)
                run.partial = run.counts["failed"] > 0
        if "review" in research_stages:
            with StageRun(storage, run_date, "review", deadline=deadlines.get("review"), clock=clock) as run:
                statuses = await review(
                    storage, llm, settings, run_date, profiles, use_batch=use_batch, force=args.force,
                    deadline=deadlines.get("review"), clock=clock,
                )  # fmt: skip
                values = list(statuses.values())
                run.counts = {
                    "users": len(profiles),
                    "passed": values.count("passed"),
                    "rewritten": values.count("rewritten"),
                    "flagged": values.count("flagged"),
                    "unreviewed": values.count("pending"),
                }
                pending = storage.list_briefs(
                    dates=[run_date], review_statuses=["pending"], statuses=["draft"]
                )
                run.deadline_missed = any("deadline" in json.dumps(r.review_notes or {}) for r in pending)
                run.partial = run.counts["unreviewed"] > 0
                if not args.dry_run:
                    await _alert_flagged(storage, settings, http, run_date, statuses)
        if "deliver" in stages:
            with StageRun(storage, run_date, "deliver", deadline=None, clock=clock) as run:
                if args.dry_run:
                    write_dry_run_outputs(storage, settings, run_date, profiles, args.out)
                else:
                    report = await deliver(
                        storage, settings, profiles, now=now or clock(), senders=build_senders(settings, http)
                    )
                    run.counts = {
                        "sent": len(report.sent),
                        "skipped": len(report.skipped),
                        "delivery_failed": len(report.failed),
                    }
                    run.partial = bool(report.failed)
                    exit_code = 1 if report.failed else 0
    finally:
        run_deadlines = [deadlines[s] for s in research_stages if s in deadlines]
        await settle_llm_usage(llm, settle_wait_seconds(settings, run_deadlines, clock()))
        if owns_http:
            await http.aclose()
    return exit_code


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = get_settings()
    if args.dry_run and not settings.unsubscribe_signing_secret:
        settings = settings.model_copy(update={"unsubscribe_signing_secret": SecretStr("dry-run-secret")})
    if (
        not args.dry_run
        and {"review", "deliver"} & set(args.stage)
        and not settings.unsubscribe_signing_secret
    ):
        raise SystemExit("UNSUBSCRIBE_SIGNING_SECRET is required to render emails")
    run_date = resolve_date(args.date)
    storage = open_storage(args, settings, run_date)
    ledger = open_dry_run_ledger(args, settings)
    try:
        llm = build_llm(settings, TeeLedger(storage, ledger) if ledger else storage)
        return asyncio.run(run_pipeline(args, settings, storage, llm, now=args.now))
    finally:
        for opened in (storage, ledger):
            close = getattr(opened, "close", None)
            if close:
                close()


if __name__ == "__main__":
    sys.exit(main())
