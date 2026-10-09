"""run.py orchestration: PIPELINE_ENABLED, market-closed days, pipeline_runs rows, deadlines, shared provider."""

import logging
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from research import run as run_module
from research.collect.market_data import build_provider
from research.config import Settings
from research.pipeline_runs import StageRun
from research.run import parse_args, run_pipeline, stage_deadlines
from tests.helpers import RUN_DATE, FakeLLM, digest, good_brief, make_settings, profile, seeded_storage

ET = ZoneInfo("America/New_York")
SATURDAY = "2026-09-19"


def boom(req, tag):
    raise AssertionError(f"LLM must not be called ({tag})")


def args(*extra: str):
    return parse_args(["--date", RUN_DATE.isoformat(), *extra])


async def test_pipeline_disabled_writes_skipped_rows_and_exits_zero() -> None:
    storage = seeded_storage()
    code = await run_pipeline(args(), make_settings(pipeline_enabled=False), storage, FakeLLM(boom))
    assert code == 0
    runs = storage.list_pipeline_runs(RUN_DATE)
    assert [r.stage for r in runs] == ["collect", "macro", "analyze", "compose", "review", "deliver"]
    assert {r.status for r in runs} == {"skipped"}
    assert runs[0].error == "PIPELINE_ENABLED=false"


async def test_market_closed_skips_research_stages(caplog: pytest.LogCaptureFixture) -> None:
    storage = seeded_storage()
    caplog.set_level(logging.INFO)
    a = parse_args(["--date", SATURDAY, "--stage", "collect,analyze,macro,compose,review"])
    assert await run_pipeline(a, make_settings(), storage, FakeLLM(boom)) == 0
    assert "market closed" in caplog.text
    runs = storage.list_pipeline_runs(date.fromisoformat(SATURDAY))
    assert [(r.stage, r.status, r.error) for r in runs] == [
        (stage, "skipped", "market closed") for stage in ("collect", "macro", "analyze", "compose", "review")
    ]


async def test_market_closed_ignores_weekend_recap_but_deliver_still_runs(tmp_path) -> None:
    storage = seeded_storage(profile(weekend_recap=True))
    a = parse_args(["--date", SATURDAY, "--stage", "compose,deliver", "--dry-run", "--out", str(tmp_path)])
    assert await run_pipeline(a, make_settings(), storage, FakeLLM(boom)) == 0
    runs = {r.stage: r for r in storage.list_pipeline_runs(date.fromisoformat(SATURDAY))}
    assert runs["compose"].status == "skipped"
    assert runs["deliver"].status == "succeeded"


async def test_stage_rows_record_counts_and_enforced_deadlines() -> None:
    storage = seeded_storage()
    llm = FakeLLM(
        lambda req, tag: (
            {"passed": True, "violations": [], "summary": "ok"}
            if tag.startswith("review")
            else good_brief().model_dump(mode="json")
        )
    )
    clock = lambda: datetime(2026, 9, 16, 5, 50, tzinfo=ET)  # noqa: E731
    settings = make_settings(deadline_compose_et="06:05")

    code = await run_pipeline(args("--stage", "compose,review"), settings, storage, llm, clock=clock)

    assert code == 0
    assert llm.deadlines["compose"] == datetime(2026, 9, 16, 6, 5, tzinfo=ET)
    assert llm.deadlines["review"] == datetime(2026, 9, 16, 6, 50, tzinfo=ET)
    runs = {r.stage: r for r in storage.list_pipeline_runs(RUN_DATE)}
    assert runs["compose"].status == "succeeded"
    assert runs["compose"].counts == {"users": 1, "composed": 1, "failed": 0}
    assert runs["compose"].deadline_at == datetime(2026, 9, 16, 6, 5, tzinfo=ET)
    assert runs["review"].counts == {"users": 1, "passed": 1, "rewritten": 0, "flagged": 0, "unreviewed": 0}
    assert runs["review"].deadline_missed is False and runs["review"].trigger == "manual"


@pytest.mark.parametrize("flag", ["--ignore-deadlines", "--no-batch", "--dry-run"])
async def test_manual_flags_disable_deadlines(flag: str, tmp_path) -> None:
    storage = seeded_storage()
    llm = FakeLLM(lambda req, tag: good_brief().model_dump(mode="json"))
    await run_pipeline(
        args("--stage", "compose", flag, "--out", str(tmp_path)), make_settings(), storage, llm
    )
    if flag == "--no-batch":
        assert llm.batches == []
    else:
        assert llm.deadlines["compose"] is None
    assert storage.list_pipeline_runs(RUN_DATE)[0].deadline_at is None


async def test_crashing_stage_is_recorded_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    async def explode(*a, **kw):
        raise RuntimeError("db went away")

    monkeypatch.setattr(run_module, "compose", explode)
    storage = seeded_storage()
    with pytest.raises(RuntimeError):
        await run_pipeline(args("--stage", "compose"), make_settings(), storage, FakeLLM(boom))
    (row,) = storage.list_pipeline_runs(RUN_DATE)
    assert row.status == "failed" and row.error == "RuntimeError: db went away" and row.finished_at


def test_stage_finishing_after_deadline_is_partial() -> None:
    storage = seeded_storage()
    times = iter([datetime(2026, 9, 16, 6, 10, tzinfo=ET), datetime(2026, 9, 16, 6, 16, tzinfo=ET)])
    with StageRun(
        storage,
        RUN_DATE,
        "compose",
        deadline=datetime(2026, 9, 16, 6, 15, tzinfo=ET),
        clock=lambda: next(times),
    ) as run:
        run.counts = {"users": 1}
    (row,) = storage.list_pipeline_runs(RUN_DATE)
    assert (row.status, row.deadline_missed) == ("partial", True)


async def test_collect_and_macro_share_one_rate_limited_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    built = []
    seen = {}

    def spy_build(settings, http):
        provider = build_provider(settings, http)
        built.append(provider)
        return provider

    async def fake_collect(storage, settings, run_date, symbols, **kw):
        seen["collect"] = kw["market"]
        return {}

    async def fake_macro(storage, llm, settings, run_date, **kw):
        seen["macro"] = kw["market"]

    monkeypatch.setattr(run_module, "build_provider", spy_build)
    monkeypatch.setattr(run_module, "collect", fake_collect)
    monkeypatch.setattr(run_module, "run_macro", fake_macro)
    settings = make_settings(finnhub_min_interval_seconds=1.05)

    await run_pipeline(
        args("--stage", "collect,macro", "--ignore-deadlines"), settings, seeded_storage(), FakeLLM(boom)
    )

    assert len(built) == 1
    assert seen["collect"] is seen["macro"] is built[0]
    assert built[0]._limiter._min_interval == 1.05


def test_deadline_settings_and_env_names(monkeypatch: pytest.MonkeyPatch) -> None:
    defaults = Settings(_env_file=None)
    assert (defaults.deadline_collect_et, defaults.deadline_analyze_et) == (time(3, 45), time(5, 45))
    assert (defaults.deadline_compose_et, defaults.deadline_review_et) == (time(6, 15), time(6, 50))
    assert defaults.batch_fallback_margin_minutes == 10
    assert defaults.finnhub_min_interval_seconds == 1.05 and defaults.pipeline_enabled is True
    assert not hasattr(defaults, "batch_timeout_seconds")

    monkeypatch.setenv("DEADLINE_COMPOSE_ET", "06:05")
    monkeypatch.setenv("PIPELINE_ENABLED", "false")
    monkeypatch.setenv("BATCH_FALLBACK_MARGIN_MINUTES", "5")
    overridden = Settings(_env_file=None)
    assert overridden.deadline_compose_et == time(6, 5)
    assert overridden.pipeline_enabled is False and overridden.batch_fallback_margin_minutes == 5

    deadlines = stage_deadlines(defaults, RUN_DATE)
    assert deadlines["analyze"] == datetime(2026, 9, 16, 5, 45, tzinfo=ET)
    # QA S1: soft deadlines inside the analyze window. Macro runs alongside the sector step since 2026-10-05, so
    # both end at the same time; Story 3.12 moved it to 04:35 with the earlier schedule.
    assert deadlines["macro"] == datetime(2026, 9, 16, 4, 35, tzinfo=ET)
    assert deadlines["sector"] == datetime(2026, 9, 16, 4, 35, tzinfo=ET)
    monkeypatch.setenv("DEADLINE_MACRO_ET", "05:00")
    monkeypatch.setenv("DEADLINE_SECTOR_ET", "05:10")
    soft = stage_deadlines(Settings(_env_file=None), RUN_DATE)
    assert (soft["macro"].time(), soft["sector"].time()) == (time(5, 0), time(5, 10))
    assert deadlines["collect"].astimezone(UTC) == datetime(2026, 9, 16, 7, 45, tzinfo=UTC)


def test_analyze_counts_split_degraded_by_shape_and_flag_deadline() -> None:
    storage = seeded_storage()  # AAPL analyzed by the model, MSFT quiet
    for symbol, tag in (("JNJ", "fallback:limited:error"), ("O", "fallback:unavailable:deadline")):
        storage.upsert_ticker_digest(
            RUN_DATE, digest(symbol, 1), model=tag, input_tokens=None, output_tokens=None
        )

    counts, deadline_hit = run_module._analyze_counts(storage, RUN_DATE, ["AAPL", "MSFT", "JNJ", "O", "VTI"])

    assert counts == {
        "symbols": 5, "quiet": 1, "analyzed": 1, "limited": 1, "unavailable": 1, "degraded": 2, "failed": 1,
    }  # fmt: skip
    assert deadline_hit
