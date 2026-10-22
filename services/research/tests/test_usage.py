"""Story 3.6 AC1: price table, cost math, and one llm_usage row per Claude call (sync, batch, failures)."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace as NS

import anthropic
import httpx
import pytest

from research import run as run_module
from research.agents.claude_client import (
    ClaudeClient,
    DeadlineMissedError,
    LLMError,
    LLMRequest,
    RefusalError,
)
from research.config import MODEL_PRICES, UNKNOWN_MODEL_PRICE
from research.db import InMemoryStorage
from research.ops.usage import (
    MemoryUsageRecorder,
    StorageUsageRecorder,
    UsageRow,
    cost_usd,
    price_for,
    stage_from_tag,
)
from tests.helpers import make_settings
from tests.test_claude_client import FakeBatches, _Stream, text

M = 1_000_000


# ---------------------------------------------------------------------------
# Price table and cost
# ---------------------------------------------------------------------------
def test_price_table_covers_the_models_we_run() -> None:
    expected = {
        "claude-sonnet-5": ("2", "10"),
        "claude-opus-5": ("5", "25"),
        "claude-opus-5-5": ("4", "20"),
        "claude-haiku-4-5": ("1", "5"),
    }
    for model, (inp, out) in expected.items():
        assert (MODEL_PRICES[model].input, MODEL_PRICES[model].output) == (Decimal(inp), Decimal(out))
    # Cache: reads 0.1x input (0.05x on Opus 5.5), 5-minute writes 1.25x input.
    assert MODEL_PRICES["claude-opus-5"].cache_read == Decimal("0.50")
    assert MODEL_PRICES["claude-opus-5-5"].cache_read == Decimal("0.20")
    assert MODEL_PRICES["claude-sonnet-5"].cache_write == Decimal("2.50")


def test_cost_math_sync_and_batch() -> None:
    assert cost_usd("claude-opus-5", M, M) == Decimal("30.000000")
    assert cost_usd("claude-opus-5", M, M, batch=True) == Decimal("15.000000")
    assert cost_usd("claude-sonnet-5", 1000, 2000) == Decimal("0.022000")
    assert cost_usd("claude-sonnet-5", 1000, 2000, batch=True) == Decimal("0.011000")
    # Cache reads and 5-minute writes, halved for batch too.
    assert cost_usd("claude-opus-5", cache_read_tokens=M) == Decimal("0.500000")
    assert cost_usd("claude-opus-5", cache_write_tokens=M) == Decimal("6.250000")
    assert cost_usd("claude-opus-5", cache_write_tokens=M, batch=True) == Decimal("3.125000")
    # Web search is $10 per 1,000 and is not discounted for batch.
    assert cost_usd("claude-opus-5", web_search_requests=3) == Decimal("0.030000")
    assert cost_usd("claude-opus-5", web_search_requests=3, batch=True) == Decimal("0.030000")
    # A typical analyst research call: 20k in (half cached), 3k out, 4 searches.
    assert cost_usd("claude-sonnet-5", 10_000, 3_000, 10_000, 0, 4) == Decimal("0.092000")


def test_unknown_model_costs_at_the_most_expensive_rate_and_warns(caplog) -> None:
    assert price_for("claude-sonnet-5-20261001") == MODEL_PRICES["claude-sonnet-5"]  # suffixed id
    assert price_for("claude-opus-5-5") == MODEL_PRICES["claude-opus-5-5"]  # not the opus-5 prefix
    with caplog.at_level(logging.WARNING, logger="research.ops.usage"):
        assert price_for("claude-mystery-9") == UNKNOWN_MODEL_PRICE
        assert cost_usd("claude-mystery-9", M, M) == Decimal("30.000000")
    assert UNKNOWN_MODEL_PRICE.output == max(p.output for p in MODEL_PRICES.values())
    assert "claude-mystery-9" in caplog.text


@pytest.mark.parametrize(
    ("tag", "stage"),
    [
        ("analyst:AAPL:research", "analyze"),
        ("analyst:AAPL:structure", "analyze"),
        ("macro:research", "macro"),
        ("compose:compose-u1", "compose"),
        ("compose:compose-u1:sync", "compose"),
        ("review:review-u1", "review"),
        ("re-review:review-u1", "review"),
        ("final-review:review-u1", "review"),
        ("rewrite:rewrite-u1", "rewrite"),
        ("t", "other"),
    ],
)
def test_stage_from_tag(tag: str, stage: str) -> None:
    assert stage_from_tag(tag) == stage


def test_storage_recorder_never_raises(caplog) -> None:
    class Broken:
        def insert_llm_usage(self, row):
            raise RuntimeError("db down")

    row = UsageRow(
        usage_date=date(2026, 9, 16), stage="compose", model="claude-opus-5", cost_usd=Decimal("1")
    )
    StorageUsageRecorder(Broken()).record(row)
    assert "llm_usage write failed" in caplog.text

    mem = InMemoryStorage()
    StorageUsageRecorder(mem).record(row)
    StorageUsageRecorder(mem).record(UsageRow(date(2026, 9, 17), "macro", "claude-opus-5", Decimal("2")))
    assert mem.llm_spend_on(date(2026, 9, 16)) == Decimal("1")
    assert mem.llm_spend_on(date(2026, 9, 18)) == Decimal("0")


# ---------------------------------------------------------------------------
# ClaudeClient writes one row per call
# ---------------------------------------------------------------------------
def usage(i=10, o=5, cache_read=0, cache_write=0, searches=0):
    return NS(
        input_tokens=i,
        output_tokens=o,
        cache_read_input_tokens=cache_read,
        cache_creation_input_tokens=cache_write,
        server_tool_use=NS(web_search_requests=searches) if searches else None,
        iterations=None,
    )


def message(stop_reason, content=(), model="claude-sonnet-5", u=None, stop_details=None):
    return NS(
        stop_reason=stop_reason,
        content=list(content),
        model=model,
        usage=u or usage(),
        stop_details=stop_details,
    )


class ScriptedMessages:
    """Each item is a message to return or an exception to raise from the stream."""

    def __init__(self, script):
        self.script = list(script)

    def stream(self, **kwargs):
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return _Stream(item)


# 2026-09-17 02:00 UTC is still 2026-09-16 in New York: the spend counts against the ET day.
LATE_EVENING_ET = datetime(2026, 9, 17, 2, 0, tzinfo=UTC)


def recording_client(script=(), batch_results=()):
    rec = MemoryUsageRecorder()
    sdk = NS(beta=NS(messages=ScriptedMessages(script)), messages=NS(batches=FakeBatches(batch_results)))
    client = ClaudeClient(make_settings(), client=sdk, clock=lambda: LATE_EVENING_ET, recorder=rec)
    return client, rec


def req(**kw):
    base = {"model": "claude-sonnet-5", "system": "S", "user": "u", "max_tokens": 1000}
    base.update(kw)
    return LLMRequest(**base)


async def test_sync_call_writes_one_row_with_symbol_stage_cache_and_searches() -> None:
    u1 = usage(i=5_000, o=1_000, cache_read=2_000, cache_write=1_000, searches=2)
    u2 = usage(i=6_000, o=500, searches=1)
    client, rec = recording_client(
        [message("pause_turn", [text("a")], u=u1), message("end_turn", [text("b")], u=u2)]
    )
    result = await client.complete(req(symbol="AAPL"), tag="analyst:AAPL:research")

    [row] = rec.rows  # pause_turn continuations are one logical call, one row
    assert (row.usage_date, row.stage, row.symbol, row.user_id, row.batch, row.outcome) == (
        date(2026, 9, 16), "analyze", "AAPL", None, False, "ok",
    )  # fmt: skip
    assert (row.input_tokens, row.output_tokens, row.cache_read_tokens, row.cache_write_tokens) == (
        11_000, 1_500, 2_000, 1_000,
    )  # fmt: skip
    assert row.web_search_requests == 3 and result.web_search_requests == 3
    assert row.cost_usd == cost_usd("claude-sonnet-5", 11_000, 1_500, 2_000, 1_000, 3)
    assert row.model == "claude-sonnet-5"


async def test_refusal_and_truncation_are_recorded_too() -> None:
    refusal = message("refusal", stop_details=NS(category="cyber", explanation=""))
    client, rec = recording_client([refusal])
    with pytest.raises(RefusalError):
        await client.complete(req(user_id="u-1"), tag="compose:compose-u-1")
    assert [(r.outcome, r.stage, r.user_id) for r in rec.rows] == [("refused", "compose", "u-1")]

    client, rec = recording_client([message("max_tokens", [text("{")]), message("end_turn", [text("{}")])])
    await client.complete(req(max_tokens=8000), tag="review:review-u-1")
    assert [r.outcome for r in rec.rows] == ["truncated", "ok"]  # the retry is its own call


async def test_fallback_model_is_the_one_costed() -> None:
    client, rec = recording_client([message("end_turn", [text("x")], model="claude-opus-4-8")])
    await client.complete(req(model="claude-sonnet-5"), tag="macro:research")
    assert rec.rows[0].model == "claude-opus-4-8"
    assert rec.rows[0].cost_usd == cost_usd("claude-opus-4-8", 10, 5)


async def test_failure_after_billed_continuation_is_recorded_but_not_a_failure_before_any_tokens() -> None:
    api_error = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))
    client, rec = recording_client([message("pause_turn", [text("a")], u=usage(i=700, o=30)), api_error])
    with pytest.raises(LLMError):
        await client.complete(req(), tag="macro:research")
    [row] = rec.rows
    assert (row.outcome, row.input_tokens, row.output_tokens) == ("error", 700, 30)

    client, rec = recording_client([api_error])
    with pytest.raises(LLMError):
        await client.complete(req(), tag="macro:research")
    assert rec.rows == []  # nothing was billed


async def test_batch_items_are_rows_at_half_price_and_sync_retries_are_full_price() -> None:
    ok = NS(custom_id="compose-a", result=NS(type="succeeded", message=message("end_turn", [text("A")])))
    refused = NS(
        custom_id="compose-b",
        result=NS(
            type="succeeded", message=message("refusal", stop_details=NS(category=None, explanation=""))
        ),
    )
    expired = NS(custom_id="compose-c", result=NS(type="expired"))
    client, rec = recording_client(
        script=[message("end_turn", [text("B")]), message("end_turn", [text("C")])],
        batch_results=[ok, refused, expired],
    )
    reqs = {"compose-a": req(user_id="a"), "compose-b": req(user_id="b"), "compose-c": req(user_id="c")}

    await client.run_batch(reqs, tag="compose")

    rows = sorted((r.user_id, r.batch, r.outcome) for r in rec.rows)
    # a: batch ok; b: batch refusal (billed) + sync retry; c: expired (not billed) + sync retry.
    assert rows == [("a", True, "ok"), ("b", False, "ok"), ("b", True, "refused"), ("c", False, "ok")]
    batch_row = next(r for r in rec.rows if r.user_id == "a")
    assert batch_row.cost_usd == cost_usd("claude-sonnet-5", 10, 5, batch=True)
    assert all(r.stage == "compose" for r in rec.rows)


async def test_no_recorder_means_no_rows_and_no_errors() -> None:
    sdk = NS(beta=NS(messages=ScriptedMessages([message("end_turn", [text("x")])])), messages=None)
    result = await ClaudeClient(make_settings(), client=sdk).complete(req(), tag="t")
    assert result.text == "x"


# ---------------------------------------------------------------------------
# Story 3.13: billed but previously unrecorded paths
# ---------------------------------------------------------------------------
class _PartialStream(_Stream):
    """A stream that got as far as `snapshot`, then hangs (`error=None`) or fails with `error`."""

    def __init__(self, snapshot, error=None):
        super().__init__(None)
        self._snapshot, self._error = snapshot, error

    @property
    def current_message_snapshot(self):
        if self._snapshot is None:
            raise AssertionError  # what the SDK does before `message_start`
        return self._snapshot

    async def get_final_message(self):
        if self._error is not None:
            raise self._error
        await asyncio.sleep(3600)


class _PartialMessages:
    def __init__(self, stream):
        self._stream = stream

    def stream(self, **kwargs):
        return self._stream


def partial_client(stream):
    rec = MemoryUsageRecorder()
    sdk = NS(beta=NS(messages=_PartialMessages(stream)), messages=None)
    return ClaudeClient(make_settings(), client=sdk, recorder=rec), rec


async def test_call_cancelled_at_the_deadline_records_the_usage_streamed_so_far() -> None:
    snapshot = NS(model="claude-opus-5", usage=usage(i=40_000, o=1_200, searches=4))
    client, rec = partial_client(_PartialStream(snapshot))
    deadline = datetime.now(UTC) + timedelta(milliseconds=50)

    with pytest.raises(DeadlineMissedError):
        await client.complete(req(), tag="macro:research", deadline=deadline)

    [row] = rec.rows
    assert (row.stage, row.model, row.outcome, row.batch) == ("macro", "claude-opus-5", "error", False)
    assert (row.input_tokens, row.output_tokens, row.web_search_requests) == (40_000, 1_200, 4)
    assert row.cost_usd == cost_usd("claude-opus-5", 40_000, 1_200, 0, 0, 4)


async def test_mid_stream_error_records_partial_usage_but_nothing_before_message_start() -> None:
    api_error = anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))
    client, rec = partial_client(
        _PartialStream(NS(model="claude-sonnet-5", usage=usage(i=900, o=12)), api_error)
    )
    with pytest.raises(LLMError):
        await client.complete(req(), tag="sector:3674:research")
    assert [(r.stage, r.outcome, r.input_tokens, r.output_tokens) for r in rec.rows] == [
        ("sector", "error", 900, 12)
    ]

    client, rec = partial_client(_PartialStream(None, api_error))
    with pytest.raises(LLMError):
        await client.complete(req(), tag="sector:3674:research")
    assert rec.rows == []


class CancellableBatches(FakeBatches):
    """`in_progress` until cancelled, then `canceling` until `finish()`, then `ended` with the results."""

    def __init__(self, results):
        super().__init__(results)
        self.cancelled = self.finished = False

    async def retrieve(self, batch_id):
        self.polls += 1
        status = "ended" if self.finished else "canceling" if self.cancelled else "in_progress"
        return NS(
            id=batch_id, processing_status=status, request_counts=NS(processing=1, succeeded=1, errored=0)
        )

    async def cancel(self, batch_id):
        self.cancelled = True

    def finish(self):
        self.finished = True


def clocked_client(script, batches):
    now = [datetime(2026, 10, 8, 8, 0, tzinfo=UTC)]

    async def sleep(seconds):
        now[0] += timedelta(seconds=seconds)

    rec = MemoryUsageRecorder()
    sdk = NS(beta=NS(messages=ScriptedMessages(script)), messages=NS(batches=batches))
    settings = make_settings(batch_poll_initial_seconds=60.0)  # the fake clock only moves when polling sleeps
    client = ClaudeClient(settings, client=sdk, clock=lambda: now[0], sleep=sleep, recorder=rec)
    return client, rec, now


async def test_items_that_succeeded_in_a_batch_cancelled_at_the_cutoff_are_recorded_by_settle() -> None:
    done = NS(
        custom_id="AAPL-research", result=NS(type="succeeded", message=message("end_turn", [text("A")]))
    )
    cancelled = NS(custom_id="MSFT-research", result=NS(type="canceled"))
    batches = CancellableBatches([done, cancelled])
    client, rec, now = clocked_client(
        [message("end_turn", [text("a")]), message("end_turn", [text("m")])], batches
    )
    reqs = {"AAPL-research": req(symbol="AAPL"), "MSFT-research": req(symbol="MSFT")}

    results = await client.run_batch(reqs, tag="analyst", wait_until=now[0] + timedelta(minutes=20))

    assert batches.cancelled and all(not isinstance(r, LLMError) for r in results.values())
    assert sorted((r.symbol, r.batch) for r in rec.rows) == [("AAPL", False), ("MSFT", False)]  # sync re-runs

    batches.finish()
    assert await client.settle_batches(600) == 1
    late = [r for r in rec.rows if r.batch]
    assert [(r.symbol, r.stage, r.outcome) for r in late] == [("AAPL", "analyze", "ok")]
    assert late[0].cost_usd == cost_usd("claude-sonnet-5", 10, 5, batch=True)
    assert await client.settle_batches(600) == 0  # settled once


async def test_settle_gives_up_after_its_wait_and_a_fully_read_batch_needs_no_settling(caplog) -> None:
    batches = CancellableBatches([])
    client, rec, now = clocked_client([message("end_turn", [text("a")])], batches)
    await client.run_batch({"AAPL-research": req()}, tag="analyst", wait_until=now[0] + timedelta(minutes=20))

    start = now[0]
    assert await client.settle_batches(120) == 0
    assert now[0] - start <= timedelta(seconds=150)
    assert "billed but not recorded" in caplog.text

    ok = NS(custom_id="compose-a", result=NS(type="succeeded", message=message("end_turn", [text("A")])))
    client, rec = recording_client(batch_results=[ok])
    await client.run_batch({"compose-a": req(user_id="a")}, tag="compose")
    assert await client.settle_batches(600) == 0 and len(rec.rows) == 1


def test_dry_run_ledger_goes_to_postgres_only_with_real_claude_and_a_database(monkeypatch) -> None:
    opened = []
    monkeypatch.setattr(run_module, "PostgresStorage", lambda url: opened.append(url) or "pg")
    db = {"database_url": "postgresql://x"}

    assert run_module.open_dry_run_ledger(run_module.parse_args(["--dry-run"]), make_settings(**db)) == "pg"
    assert run_module.open_dry_run_ledger(run_module.parse_args([]), make_settings(**db)) is None
    fixtures = run_module.parse_args(["--dry-run", "--fixtures", "f.json"])
    assert run_module.open_dry_run_ledger(fixtures, make_settings(**db)) is None
    fake = make_settings(**db, research_fake_llm=True)
    assert run_module.open_dry_run_ledger(run_module.parse_args(["--dry-run"]), fake) is None
    assert opened == ["postgresql://x"]


def test_settle_wait_never_runs_past_the_jobs_last_deadline_plus_grace() -> None:
    settings = make_settings(batch_settle_max_seconds=600.0, batch_settle_grace_minutes=2.0)
    deadline = datetime(
        2026, 10, 8, 9, 45, tzinfo=UTC
    )  # 05:45 ET, the analyze deadline; the job dies at 05:50
    wait = run_module.settle_wait_seconds

    assert (
        wait(settings, [deadline - timedelta(hours=1), deadline], deadline - timedelta(minutes=30)) == 600.0
    )
    assert wait(settings, [deadline], deadline) == 120.0  # finished at the deadline: 2 minutes, not 10
    assert (
        wait(settings, [deadline], deadline + timedelta(minutes=4)) == 0.0
    )  # already past: don't wait at all
    assert wait(settings, [], deadline + timedelta(hours=3)) == 600.0  # manual run, no deadlines
    assert wait(make_settings(batch_settle_max_seconds=0.0), [deadline], deadline - timedelta(hours=1)) == 0.0


async def test_settle_llm_usage_passes_the_wait_and_skips_clients_without_batches() -> None:
    seen = []

    class SettlingLLM:
        async def settle_batches(self, max_wait_seconds):
            seen.append(max_wait_seconds)
            return 0

    await run_module.settle_llm_usage(SettlingLLM(), 42.0)
    await run_module.settle_llm_usage(object(), 42.0)  # a client without batches: nothing to settle
    assert seen == [42.0]


async def test_dry_run_rows_reach_both_the_snapshot_budget_gate_and_postgres() -> None:
    from research.ops.budget import BudgetGate

    snapshot, postgres = InMemoryStorage(), InMemoryStorage()
    rec = StorageUsageRecorder(run_module.TeeLedger(snapshot, postgres))
    sdk = NS(
        beta=NS(messages=ScriptedMessages([message("end_turn", [text("x")], u=usage(i=10**6, o=10**6))]))
    )
    client = ClaudeClient(make_settings(), client=sdk, clock=lambda: LATE_EVENING_ET, recorder=rec)
    await client.complete(req(), tag="analyst:AAPL:research")

    day = date(2026, 9, 16)
    assert snapshot.llm_spend_on(day) == postgres.llm_spend_on(day) == Decimal("12.000000")
    gate = BudgetGate(snapshot, make_settings(llm_daily_budget_usd=10.0), clock=lambda: LATE_EVENING_ET)
    assert await gate.check() == "over"  # the dry run's own gate still caps it


def test_tee_ledger_writes_the_other_store_when_one_fails() -> None:
    class Broken:
        def insert_llm_usage(self, row):
            raise RuntimeError("db down")

    mem = InMemoryStorage()
    row = UsageRow(date(2026, 9, 16), "analyze", "claude-sonnet-5", Decimal("1"))
    with pytest.raises(RuntimeError):
        run_module.TeeLedger(Broken(), mem).insert_llm_usage(row)
    assert mem.llm_spend_on(date(2026, 9, 16)) == Decimal("1")


async def test_a_hung_settle_is_stopped_with_a_warning(monkeypatch, caplog) -> None:
    class HungLLM:
        async def settle_batches(self, max_wait_seconds):
            await asyncio.sleep(3600)

    monkeypatch.setattr(run_module, "SETTLE_OVERRUN_SECONDS", 0.05)
    await asyncio.wait_for(run_module.settle_llm_usage(HungLLM(), 0.0), timeout=5)
    assert "settling unread batches stopped" in caplog.text


async def test_settle_requests_are_short_and_not_retried() -> None:
    done = NS(
        custom_id="AAPL-research", result=NS(type="succeeded", message=message("end_turn", [text("A")]))
    )
    batches = CancellableBatches([done])
    client, rec, now = clocked_client([message("end_turn", [text("a")])], batches)
    await client.run_batch({"AAPL-research": req()}, tag="analyst", wait_until=now[0] + timedelta(minutes=20))

    options = []
    sdk = client._client
    sdk.with_options = lambda **kw: options.append(kw) or sdk
    batches.finish()
    assert await client.settle_batches(600) == 1
    assert options == [{"timeout": 30.0, "max_retries": 0}]
