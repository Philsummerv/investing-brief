"""2026-10-05 production fixes: macro always finishes synchronously in its own window (attempt timeout, one retry),
and sector/analyst calls use the Batches API when there is time, falling back to sync near the deadline."""

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo

import pytest

from research.agents.claude_client import BatchingLLM, ClaudeClient, LLMError, LLMRequest, LLMResult
from research.agents.macro import run_macro
from research.agents.ticker_analyst import analyze
from research.db import InMemoryStorage
from research.models import NewsItem, Quote, RawTickerData
from research.run import batched
from tests.helpers import REUTERS_URL, RUN_DATE, FakeLLM, analyst_output, make_settings

ET = ZoneInfo("America/New_York")
DEADLINE = datetime(2026, 9, 16, 5, 45, tzinfo=ET)


def req(user: str = "u") -> LLMRequest:
    return LLMRequest(model="claude-sonnet-5", system="s", user=user, max_tokens=100)


# ---------------------------------------------------------------------------
# BatchingLLM
# ---------------------------------------------------------------------------


CUTOFF = datetime(2026, 9, 16, 5, 20, tzinfo=ET)
EARLY = lambda: datetime(2026, 9, 16, 5, 0, tzinfo=ET)  # noqa: E731


async def test_concurrent_calls_share_one_batch_and_research_waits_until_the_cutoff(
    caplog: pytest.LogCaptureFixture,
) -> None:
    inner = FakeLLM(lambda r, tag: f"answer to {r.user}")
    llm = batched(inner, make_settings(batch_gather_seconds=0.01), DEADLINE, CUTOFF, EARLY)

    with caplog.at_level("INFO"):
        research = await asyncio.gather(
            llm.complete(req("a"), tag="analyst:AAPL:research"),
            llm.complete(req("b"), tag="analyst:BRK.B:research"),
        )
        structure = await llm.complete(req("c"), tag="analyst:AAPL:structure")

    assert [r.text for r in research] == ["answer to a", "answer to b"]
    assert structure.text == "answer to c"
    assert inner.batches == [
        ("analyst", ["AAPL-research", "BRK-B-research"]),
        ("analyst", ["AAPL-structure"]),
    ]
    # Research is waited for until the cutoff; structuring until deadline - BATCH_FALLBACK_MARGIN_MINUTES.
    assert inner.wait_untils == [CUTOFF, None]
    assert inner.deadlines["analyst"] == DEADLINE  # sync fallback is bounded by the stage deadline
    assert "2 calls sent as one batch; any not back by 05:20 ET run sync" in caplog.text
    assert "1 calls sent as one batch; any not back by 05:35 ET run sync" in caplog.text


async def test_past_the_cutoff_the_log_says_sync(caplog: pytest.LogCaptureFixture) -> None:
    late = lambda: datetime(2026, 9, 16, 5, 25, tzinfo=ET)  # noqa: E731
    llm = batched(
        FakeLLM(lambda r, t: "ok"), make_settings(batch_gather_seconds=0.01), DEADLINE, CUTOFF, late
    )
    with caplog.at_level("INFO"):
        await llm.complete(req(), tag="analyst:AAPL:research")
    assert "llm mode tag=analyst: 1 calls run sync (batch cutoff 05:20 ET reached)" in caplog.text


async def test_batch_errors_reach_the_caller_and_a_caller_that_gave_up_is_skipped() -> None:
    inner = FakeLLM(lambda r, tag: LLMError("refused") if r.user == "bad" else "ok")
    llm = BatchingLLM(inner, deadline=DEADLINE, gather_seconds=0.01, clock=EARLY)

    gave_up = asyncio.ensure_future(llm.complete(req("slow"), tag="analyst:X:research"))
    ok = asyncio.ensure_future(llm.complete(req("good"), tag="analyst:Y:research"))
    bad = asyncio.ensure_future(llm.complete(req("bad"), tag="analyst:Z:research"))
    gave_up.cancel()

    assert (await ok).text == "ok"
    with pytest.raises(LLMError, match="refused"):
        await bad
    assert gave_up.cancelled()


async def test_a_batch_that_cannot_start_fails_every_waiting_call() -> None:
    class NoCredentials(FakeLLM):
        async def run_batch(self, reqs, *, tag, deadline=None, wait_until=None):
            raise LLMError("no Claude credentials")

    llm = BatchingLLM(NoCredentials(lambda r, t: "x"), deadline=DEADLINE, gather_seconds=0, clock=EARLY)
    with pytest.raises(LLMError, match="no Claude credentials"):
        await llm.complete(req(), tag="sector:1:research")


async def test_claude_client_stops_waiting_at_the_research_cutoff() -> None:
    """run_batch(wait_until=...) skips the batch when the cutoff has passed, but the sync calls still run
    until the stage deadline."""
    from tests.test_claude_client import client_with, message, text

    client, messages, batches = client_with([message("end_turn", [text("ok")])])
    client._now = lambda: datetime(2026, 9, 16, 5, 21, tzinfo=ET)
    out = await client.run_batch({"a": req()}, tag="analyst", deadline=DEADLINE, wait_until=CUTOFF)
    assert out["a"].text == "ok" and batches.created is None and len(messages.requests) == 1


def test_batch_results_keep_the_web_search_urls() -> None:
    """Analyst citations need the URLs seen during research, also when the research ran in a batch."""
    message = NS(
        stop_reason="end_turn",
        model="claude-sonnet-5",
        content=[
            NS(type="web_search_tool_result", content=[NS(url="https://www.sec.gov/a")]),
            NS(type="text", text="Notes.", citations=[NS(url="https://www.cnbc.com/b")]),
        ],
        usage=NS(input_tokens=1, output_tokens=1, cache_read_input_tokens=0, cache_creation_input_tokens=0),
    )
    client = ClaudeClient(make_settings(), client=NS())
    results: dict = {}
    item = NS(custom_id="AAPL-research", result=NS(type="succeeded", message=message))
    client._take_batch_item(item, {"AAPL-research": req()}, results, [], tag="analyst")
    assert results["AAPL-research"].source_urls == ["https://www.sec.gov/a", "https://www.cnbc.com/b"]


async def test_analysts_send_their_research_and_structuring_calls_as_batches() -> None:
    def handler(r, tag):
        if tag.endswith("-research"):
            return LLMResult(
                text="Notes", stop_reason="end_turn", model="claude-sonnet-5", source_urls=[REUTERS_URL]
            )
        symbol = "AAPL" if "AAPL" in tag else "NVDA"
        return analyst_output(symbol)

    storage = InMemoryStorage()
    for symbol in ("AAPL", "NVDA"):
        storage.upsert_raw_ticker_data(
            RUN_DATE,
            RawTickerData(
                symbol=symbol,
                name=symbol,
                quote=Quote(price=100.0, prev_close=97.0, change_pct=3.1, as_of=""),
                news=[NewsItem(headline=f"{symbol} rises", source="Reuters", url=REUTERS_URL)],
            ),
        )
    inner = FakeLLM(handler)
    settings = make_settings(batch_gather_seconds=0.01)
    clock = lambda: DEADLINE - timedelta(minutes=30)  # noqa: E731

    out = await analyze(
        storage, batched(inner, settings, DEADLINE, CUTOFF, clock), settings, RUN_DATE, ["AAPL", "NVDA"],
        deadline=DEADLINE, clock=clock, concurrency=settings.analyst_batch_concurrency,
    )  # fmt: skip

    assert sorted(out) == ["AAPL", "NVDA"]
    assert inner.batches == [
        ("analyst", ["AAPL-research", "NVDA-research"]),
        ("analyst", ["AAPL-structure", "NVDA-structure"]),
    ]
    assert storage.get_ticker_digests(RUN_DATE)["AAPL"].model == "claude-opus-5"


# ---------------------------------------------------------------------------
# Macro: synchronous, attempt timeout, one retry
# ---------------------------------------------------------------------------


class IndexVendor:
    name = "fake"

    async def quote(self, symbol):
        return Quote(price=100.0, prev_close=100.0, change_pct=0.4, as_of="")


class SlowFirstAttempt(FakeLLM):
    """The first research call hangs; later calls answer at once."""

    def __init__(self, hang_seconds: float) -> None:
        super().__init__(self._answer)
        self.hang_seconds = hang_seconds
        self.research_calls = 0

    @staticmethod
    def _answer(r, tag):
        if tag == "macro:research":
            return "HEADLINE: steady"
        return {
            "headline": "Steady",
            "summary": "Flat.",
            "indices": [],
            "calendar": [],
            "themes": [],
            "sources": [],
        }

    async def complete(self, r, *, tag):
        if tag == "macro:research":
            self.research_calls += 1
            if self.research_calls == 1:
                await asyncio.sleep(self.hang_seconds)
        return await super().complete(r, tag=tag)

    async def run_batch(self, reqs, *, tag, deadline=None, wait_until=None):
        raise AssertionError("macro must not use the Batches API")


async def test_macro_attempt_is_cut_off_and_retried_once() -> None:
    settings = make_settings(macro_attempt_timeout_minutes=0.3 / 60, macro_min_retry_minutes=0.5 / 60)
    llm = SlowFirstAttempt(hang_seconds=30)
    storage = InMemoryStorage()

    digest = await run_macro(
        storage, llm, settings, RUN_DATE, market=IndexVendor(),
        deadline=datetime.now(UTC) + timedelta(seconds=5), clock=lambda: datetime.now(UTC), dispatch_margin_minutes=0,
    )  # fmt: skip

    assert digest.headline == "Steady" and llm.research_calls == 2
    assert storage.get_market_digest(RUN_DATE).model == "claude-opus-5"


async def test_macro_does_not_retry_without_enough_time_left() -> None:
    settings = make_settings(macro_attempt_timeout_minutes=0.3 / 60, macro_min_retry_minutes=10)
    llm = SlowFirstAttempt(hang_seconds=30)
    storage = InMemoryStorage()

    await run_macro(
        storage, llm, settings, RUN_DATE, market=IndexVendor(),
        deadline=datetime.now(UTC) + timedelta(seconds=5), clock=lambda: datetime.now(UTC), dispatch_margin_minutes=0,
    )  # fmt: skip

    assert llm.research_calls == 1
    assert storage.get_market_digest(RUN_DATE).model == "fallback"


async def test_macro_never_runs_past_its_deadline() -> None:
    settings = make_settings(macro_attempt_timeout_minutes=15)
    llm = SlowFirstAttempt(hang_seconds=30)
    storage = InMemoryStorage()
    started = datetime.now(UTC)

    await run_macro(
        storage, llm, settings, RUN_DATE, market=IndexVendor(),
        deadline=started + timedelta(seconds=0.5), clock=lambda: datetime.now(UTC), dispatch_margin_minutes=0,
    )  # fmt: skip

    assert datetime.now(UTC) - started < timedelta(seconds=3)
    assert storage.get_market_digest(RUN_DATE).model == "fallback"


# ---------------------------------------------------------------------------
# RESEARCH_BATCH_ENABLED
# ---------------------------------------------------------------------------


def test_research_batch_enabled_defaults_true_and_reads_env(monkeypatch: pytest.MonkeyPatch) -> None:
    from research.config import Settings

    assert Settings(_env_file=None).research_batch_enabled is True
    monkeypatch.setenv("RESEARCH_BATCH_ENABLED", "false")
    assert Settings(_env_file=None).research_batch_enabled is False


@pytest.mark.parametrize(
    ("argv", "enabled", "deadlines", "expected"),
    [
        ([], True, {"analyze": DEADLINE}, (True, "RESEARCH_BATCH_ENABLED=true")),
        ([], False, {"analyze": DEADLINE}, (False, "RESEARCH_BATCH_ENABLED=false")),
        (["--no-batch"], True, {}, (False, "--no-batch")),
        ([], True, {}, (False, "no deadlines (manual run)")),
    ],
)
def test_llm_mode_says_why(argv: list[str], enabled: bool, deadlines: dict, expected: tuple) -> None:
    from research.run import llm_mode, parse_args

    args = parse_args(["--stage", "analyze", *argv])
    assert llm_mode(args, make_settings(research_batch_enabled=enabled), deadlines) == expected


async def test_disabled_batches_make_compose_synchronous(caplog: pytest.LogCaptureFixture) -> None:
    from research.run import parse_args, run_pipeline
    from tests.helpers import good_brief, profile, seeded_storage

    llm = FakeLLM(lambda r, tag: good_brief().model_dump(mode="json") | {"email_teaser": "Hi"})
    args = parse_args(["--stage", "compose", "--date", RUN_DATE.isoformat(), "--ignore-deadlines"])
    with caplog.at_level("INFO"):
        await run_pipeline(args, make_settings(research_batch_enabled=False), seeded_storage(profile()), llm)
    assert llm.batches == []
    assert any(t.startswith("compose") for t in llm.tags())
    assert "llm mode stage=compose,review: sync only (RESEARCH_BATCH_ENABLED=false)" in caplog.text


# ---------------------------------------------------------------------------
# QA S1: don't batch without time to benefit; short drain; late starts run sync
# ---------------------------------------------------------------------------


def test_batch_skip_reason() -> None:
    from research.agents.claude_client import batch_skip_reason

    assert batch_skip_reason(None, EARLY(), 8) is None
    assert batch_skip_reason(CUTOFF, EARLY(), 8) is None  # 20 minutes to wait
    reason = batch_skip_reason(CUTOFF, datetime(2026, 9, 16, 5, 14, tzinfo=ET), 8)
    assert reason == "only 6 min until the batch cutoff 05:20 ET, under BATCH_MIN_WAIT_MINUTES"
    assert batch_skip_reason(CUTOFF, CUTOFF, 8) == "batch cutoff 05:20 ET reached"


async def test_run_batch_goes_straight_to_sync_with_less_than_the_minimum_wait() -> None:
    from tests.test_claude_client import client_with, message, text

    client, messages, batches = client_with([message("end_turn", [text("ok")])])
    client._now = lambda: datetime(2026, 9, 16, 5, 30, tzinfo=ET)  # 5 min before deadline - 10 min
    out = await client.run_batch({"a": req()}, tag="analyst", deadline=DEADLINE)
    assert out["a"].text == "ok"
    assert batches.created is None and len(messages.requests) == 1
    assert client.reports[-1].skipped_reason.startswith("only 5 min until the batch cutoff 05:35 ET")


async def test_cancelled_batch_is_drained_for_at_most_45_seconds() -> None:
    now = [datetime(2026, 9, 16, 5, 0, tzinfo=ET)]

    async def sleep(seconds: float) -> None:
        now[0] += timedelta(seconds=seconds)

    async def retrieve(batch_id):
        return NS(id=batch_id, processing_status="canceling")

    sdk = NS(messages=NS(batches=NS(retrieve=retrieve)))
    client = ClaudeClient(make_settings(), client=sdk, clock=lambda: now[0], sleep=sleep)
    start = now[0]
    await client._drain_canceled("msgbatch_1")
    assert now[0] - start == timedelta(seconds=45)


async def test_analysts_starting_at_0515_run_all_sync_so_no_structuring_batch() -> None:
    from research.run import research_llm, stage_deadlines

    inner = FakeLLM(lambda r, tag: "ok")
    settings = make_settings()
    late = lambda: datetime(2026, 9, 16, 5, 15, tzinfo=ET)  # noqa: E731
    llm, concurrency = research_llm(
        inner, settings, "analyze", RUN_DATE, stage_deadlines(settings, RUN_DATE), late, enabled=True
    )
    assert llm is inner and concurrency is None  # plain client: every call sync
    await llm.complete(req(), tag="analyst:AAPL:research")
    await llm.complete(req(), tag="analyst:AAPL:structure")
    assert inner.batches == []


async def test_sector_late_start_runs_sync_and_an_early_start_batches() -> None:
    from research.run import research_llm, stage_deadlines

    settings = make_settings()
    deadlines = stage_deadlines(settings, RUN_DATE)
    inner = FakeLLM(lambda r, tag: "ok")

    def at(hour: int, minute: int):
        return lambda: datetime(2026, 9, 16, hour, minute, tzinfo=ET)

    late, _ = research_llm(inner, settings, "sector", RUN_DATE, deadlines, at(4, 18), enabled=True)
    assert late is inner  # 7 min before the 04:25 cutoff
    early, concurrency = research_llm(inner, settings, "sector", RUN_DATE, deadlines, at(3, 45), enabled=True)
    assert isinstance(early, BatchingLLM) and concurrency == settings.analyst_batch_concurrency


async def test_structuring_flush_too_close_to_its_cutoff_logs_sync(caplog: pytest.LogCaptureFixture) -> None:
    """Sector structuring that starts at 05:00 has 5 min until 05:05: no batch."""
    llm = BatchingLLM(
        FakeLLM(lambda r, t: "ok"),
        deadline=datetime(2026, 9, 16, 5, 15, tzinfo=ET),
        gather_seconds=0,
        min_wait_minutes=8,
        clock=lambda: datetime(2026, 9, 16, 5, 0, tzinfo=ET),
    )
    with caplog.at_level("INFO"):
        await llm.complete(req(), tag="sector:3571:structure")
    assert "1 calls run sync (only 5 min until the batch cutoff 05:05 ET" in caplog.text


async def test_any_batch_exception_fails_every_waiting_call() -> None:
    class Broken(FakeLLM):
        async def run_batch(self, reqs, *, tag, deadline=None, wait_until=None):
            raise RuntimeError("boom")

    llm = BatchingLLM(Broken(lambda r, t: "x"), deadline=DEADLINE, gather_seconds=0, clock=EARLY)
    results = await asyncio.gather(
        llm.complete(req(), tag="analyst:A:research"),
        llm.complete(req(), tag="analyst:B:research"),
        return_exceptions=True,
    )
    assert all(isinstance(r, LLMError) and "RuntimeError: boom" in str(r) for r in results)


def test_batched_pause_turn_items_are_counted() -> None:
    from research.agents.claude_client import BatchReport

    message = NS(
        stop_reason="pause_turn",
        model="claude-sonnet-5",
        content=[NS(type="text", text="Searching", citations=None)],
        usage=NS(input_tokens=1, output_tokens=1, cache_read_input_tokens=0, cache_creation_input_tokens=0),
    )
    client = ClaudeClient(make_settings(), client=NS())
    report, results, retry = BatchReport(tag="analyst", items=1), {}, []
    item = NS(custom_id="AAPL-research", result=NS(type="succeeded", message=message))
    client._take_batch_item(item, {"AAPL-research": req()}, results, retry, tag="analyst", report=report)
    assert retry == ["AAPL-research"] and report.paused_reruns == 1


# ---------------------------------------------------------------------------
# run_pipeline: macro and the sector step run concurrently
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("macro_crashes", [False, True])
async def test_pipeline_runs_macro_alongside_sector_and_analysts_wait_for_it(
    monkeypatch: pytest.MonkeyPatch, macro_crashes: bool
) -> None:
    import research.run as run_module
    from research.run import parse_args, run_pipeline
    from tests.helpers import seeded_storage

    events: list[str] = []
    macro_may_finish = asyncio.Event()

    async def fake_macro(*args, **kwargs):
        events.append("macro start")
        await macro_may_finish.wait()
        events.append("macro end")
        if macro_crashes:
            raise RuntimeError("macro crashed")

    async def fake_sector(*args, **kwargs):
        events.append("sector start")
        await asyncio.sleep(0.01)
        macro_may_finish.set()  # macro is still running while the sector step works
        events.append("sector end")
        return {}

    async def fake_analyze(*args, **kwargs):
        events.append("analyze start")
        return {}

    monkeypatch.setattr(run_module, "run_macro", fake_macro)
    monkeypatch.setattr(run_module, "run_sector", fake_sector)
    monkeypatch.setattr(run_module, "analyze", fake_analyze)
    storage = seeded_storage()
    args = parse_args(["--stage", "macro,analyze", "--date", RUN_DATE.isoformat(), "--ignore-deadlines"])
    llm = FakeLLM(lambda r, t: "x")

    if macro_crashes:
        with pytest.raises(RuntimeError, match="macro crashed"):
            await run_pipeline(args, make_settings(), storage, llm)
    else:
        await run_pipeline(args, make_settings(), storage, llm)

    assert events == ["macro start", "sector start", "sector end", "macro end", "analyze start"]
    runs = {r.stage: r.status for r in storage.list_pipeline_runs(RUN_DATE)}
    assert list(runs) == ["macro", "analyze"]
    assert runs["macro"] == ("failed" if macro_crashes else "succeeded")
    assert runs["analyze"] in ("succeeded", "partial")  # the analysts still ran after the macro crash
