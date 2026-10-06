"""Story 3.7 test seams: fake LLM, stub market data, SEC fixtures, recording senders, hidden --now.

The same full pipeline runs against Postgres in the CI `integration` job; this runs it in memory.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
import respx

from research.collect.market_data import build_provider
from research.collect.stub_provider import StubMarketDataProvider
from research.db import InMemoryStorage
from research.run import build_llm, build_senders, parse_args, run_pipeline
from research.testing import SeamNotAllowedError
from research.testing.fake_llm import FakeLLM
from research.testing.fake_senders import RecordingSenders
from tests.helpers import RUN_DATE, make_settings, profile

SEC_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "sec"
# 12:00 UTC is 08:00 in New York, after the 07:00 delivery time on RUN_DATE.
NOW = "2026-09-16T12:00:00+00:00"


def seam_settings(**overrides):
    return make_settings(
        market_data_provider="stub",
        research_fake_llm=True,
        research_fake_senders=True,
        sec_fixtures_dir=SEC_FIXTURES,
        **overrides,
    )


def founder_storage() -> InMemoryStorage:
    prof = profile(delivery_channel="email", phone_e164=None, phone_verified=False)
    return InMemoryStorage.from_dict(
        {
            "profiles": [prof.model_dump(mode="json")],
            "securities": [
                {"symbol": "AAPL", "name": "Apple Inc.", "type": "stock", "cik": "0000320193"},
                {"symbol": "MSFT", "name": "Microsoft Corporation", "type": "stock", "cik": "0000789019"},
                {"symbol": "VTI", "name": "Vanguard Total Stock Market ETF", "type": "etf"},
            ],
            "holdings": [
                {"user_id": prof.user_id, "symbol": s, "shares": n}
                for s, n in (("AAPL", 10), ("MSFT", 5), ("VTI", 20))
            ],
        }
    )


@pytest.mark.respx(assert_all_called=False)
async def test_full_pipeline_with_seams_uses_no_network(respx_mock: respx.MockRouter) -> None:
    # respx with no routes: any HTTP request raises, so this proves the seams make no network calls.
    settings = seam_settings()
    storage = founder_storage()
    args = parse_args(
        ["--stage", "collect,analyze,macro,compose,review,deliver", "--date", RUN_DATE.isoformat(),
         "--no-batch", "--ignore-deadlines", "--now", NOW]
    )  # fmt: skip
    llm = build_llm(settings)
    assert isinstance(llm, FakeLLM)

    code = await run_pipeline(args, settings, storage, llm, now=args.now)

    assert code == 0
    assert not respx_mock.calls
    assert "analyst:AAPL:research" in llm.calls and "analyst:MSFT:research" not in llm.calls
    raw = storage.get_raw_ticker_data(RUN_DATE)
    assert raw["AAPL"].filings and raw["AAPL"].errors == []  # from SEC_FIXTURES_DIR
    assert raw["MSFT"].filings == [] and raw["MSFT"].errors == []  # no fixture file: no filings
    record = storage.get_brief(profile().user_id, RUN_DATE)
    assert record is not None
    assert (record.status, record.review_status) == ("delivered", "passed")
    assert [i["symbol"] for i in record.items["items"]] == ["AAPL"]
    # Story 4.13: the analyst's event date reaches the stored brief, copied by code.
    assert record.items["items"][0]["event_date"] == {
        "value": "2026-09-15",
        "precision": "day",
        "kind": "announced",
    }
    deliveries = storage.list_deliveries(record.id)
    assert [(d.channel, d.status) for d in deliveries] == [("email", "sent")]
    assert deliveries[0].provider_id.startswith("fake-email-")
    runs = storage.list_pipeline_runs(RUN_DATE)
    assert [r.stage for r in runs] == ["collect", "macro", "analyze", "compose", "review", "deliver"]
    assert {r.status for r in runs} == {"succeeded"}
    assert runs[-1].counts == {"sent": 1, "skipped": 0, "delivery_failed": 0}


def test_now_is_hidden_and_needs_an_offset(capsys) -> None:
    assert parse_args(["--now", NOW]).now == datetime(2026, 9, 16, 12, tzinfo=UTC)
    assert parse_args([]).now is None
    with pytest.raises(SystemExit):
        parse_args(["--now", "2026-09-16T12:00:00"])
    capsys.readouterr()
    with pytest.raises(SystemExit):
        parse_args(["--help"])
    assert "--now" not in capsys.readouterr().out


async def test_seams_selected_by_settings() -> None:
    settings = seam_settings()
    assert isinstance(build_provider(settings, None), StubMarketDataProvider)  # type: ignore[arg-type]
    assert isinstance(build_senders(settings, None), RecordingSenders)  # type: ignore[arg-type]
    real = make_settings()
    assert not isinstance(build_llm(real), FakeLLM)
    assert not isinstance(build_senders(real, None), RecordingSenders)  # type: ignore[arg-type]


async def test_seams_refuse_to_run_in_cloud_run(monkeypatch) -> None:
    monkeypatch.setenv("CLOUD_RUN_EXECUTION", "investing-brief-abc12")
    settings = seam_settings()
    with pytest.raises(SeamNotAllowedError, match="RESEARCH_FAKE_LLM"):
        build_llm(settings)
    with pytest.raises(SeamNotAllowedError, match="RESEARCH_FAKE_SENDERS"):
        build_senders(settings, None)  # type: ignore[arg-type]
    with pytest.raises(SeamNotAllowedError, match="MARKET_DATA_PROVIDER"):
        build_provider(settings, None)  # type: ignore[arg-type]
    from research.collect.edgar import sec_fixtures_dir

    with pytest.raises(SeamNotAllowedError, match="SEC_FIXTURES_DIR"):
        sec_fixtures_dir(settings)
