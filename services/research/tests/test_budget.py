"""Story 3.6 AC2-AC4: the daily budget gate, alerts with dedupe, priority order, and budget degradation."""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx
import respx

from research.agents.composer import compose
from research.agents.digest_utils import LIMITED_MODEL_TAG, UNAVAILABLE_MODEL_TAG
from research.agents.macro import run_macro
from research.agents.ticker_analyst import RESEARCH_SYSTEM, STRUCTURE_SYSTEM, analyze, dispatch_order
from research.db import InMemoryStorage
from research.deliver.email import RESEND_URL
from research.models import Holding, NewsItem, Quote, RawTickerData
from research.ops.alerts import raise_alert
from research.ops.budget import BudgetGate
from research.ops.usage import UsageRow
from research.policy import COVERAGE_UNAVAILABLE_HEADLINE, LIMITED_COVERAGE_PREFIX
from research.run import _analyze_counts
from tests.helpers import REUTERS_URL, RUN_DATE, FakeLLM, good_brief, make_settings, profile, seeded_storage

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 9, 16, 5, 0, tzinfo=ET)
ALERT_SETTINGS = {"admin_alert_email": "founder@example.com", "llm_daily_budget_usd": 10.0}


def spend(storage: InMemoryStorage, usd: str, *, stage: str = "compose", day: date = RUN_DATE) -> None:
    storage.insert_llm_usage(
        UsageRow(usage_date=day, stage=stage, model="claude-opus-5", cost_usd=Decimal(usd))
    )  # type: ignore[arg-type]


def gate(storage: InMemoryStorage, http: httpx.AsyncClient | None = None, **settings) -> BudgetGate:
    return BudgetGate(storage, make_settings(**{**ALERT_SETTINGS, **settings}), http=http, clock=lambda: NOW)


# ---------------------------------------------------------------------------
# Gate and alerts
# ---------------------------------------------------------------------------
@respx.mock
async def test_80_percent_alerts_once_and_100_percent_returns_over() -> None:
    route = respx.post(RESEND_URL).mock(return_value=httpx.Response(200, json={"id": "em_1"}))
    storage = InMemoryStorage()
    async with httpx.AsyncClient() as http:
        g = gate(storage, http)
        spend(storage, "7.99")
        assert await g.check() == "ok" and route.call_count == 0

        spend(storage, "0.01")  # exactly 80%
        assert await g.check() == "warn"
        assert await g.check() == "warn"
        assert route.call_count == 1  # second check: no second email
        # A second process (next job) also sends nothing: ops_alerts dedupes on (kind, dedupe_key).
        assert await gate(storage, http).check() == "warn" and route.call_count == 1

        spend(storage, "2.00")  # exactly 100%
        assert await g.check() == "over"
        assert await g.check() == "over"
        assert route.call_count == 2

    alerts = storage.ops_alerts
    assert set(alerts) == {("budget_80", "2026-09-16"), ("budget_100", "2026-09-16")}
    assert all(a.sent_at is not None and a.alert_date == RUN_DATE for a in alerts.values())
    assert alerts[("budget_100", "2026-09-16")].detail["spent_usd"] == "10.00"
    sent = route.calls[1].request
    assert b"founder@example.com" in sent.content and b"LLM budget reached" in sent.content
    assert sent.headers["Idempotency-Key"] == "ops-alert-budget_100-2026-09-16"


@respx.mock
async def test_jump_straight_past_100_percent_records_both_alerts() -> None:
    route = respx.post(RESEND_URL).mock(return_value=httpx.Response(200, json={"id": "em_1"}))
    storage = InMemoryStorage()
    spend(storage, "25")
    async with httpx.AsyncClient() as http:
        assert await gate(storage, http).check() == "over"
    assert set(storage.ops_alerts) == {("budget_80", "2026-09-16"), ("budget_100", "2026-09-16")}
    assert route.call_count == 2


async def test_spend_on_other_days_does_not_count() -> None:
    storage = InMemoryStorage()
    spend(storage, "50", day=date(2026, 9, 15))
    assert await gate(storage).check() == "ok"


async def test_without_alert_email_the_alert_is_logged_and_recorded_but_not_sent(caplog) -> None:
    storage = InMemoryStorage()
    spend(storage, "9")
    with caplog.at_level(logging.WARNING):
        assert await gate(storage, None, admin_alert_email="").check() == "warn"
    [alert] = storage.ops_alerts.values()
    assert alert.kind == "budget_80" and alert.sent_at is None
    assert "ALERT kind=budget_80" in caplog.text


@respx.mock
async def test_resend_failure_leaves_sent_at_empty_and_does_not_raise(caplog) -> None:
    respx.post(RESEND_URL).mock(return_value=httpx.Response(500, text="boom"))
    storage = InMemoryStorage()
    async with httpx.AsyncClient() as http:
        created = await raise_alert(
            storage, make_settings(**ALERT_SETTINGS), http, kind="other", dedupe_key="k", alert_date=RUN_DATE,
            subject="s", body="b",
        )  # fmt: skip
        again = await raise_alert(
            storage, make_settings(**ALERT_SETTINGS), http, kind="other", dedupe_key="k", alert_date=RUN_DATE,
            subject="s", body="b",
        )  # fmt: skip
    assert (created, again) == (True, False)
    assert storage.ops_alerts[("other", "k")].sent_at is None
    assert "resend HTTP 500" in caplog.text


def test_ops_alerts_dedupe_in_memory() -> None:
    storage = InMemoryStorage()
    first = storage.insert_ops_alert(alert_date=RUN_DATE, kind="budget_80", dedupe_key="d", detail={})
    assert first is not None
    assert storage.insert_ops_alert(alert_date=RUN_DATE, kind="budget_80", dedupe_key="d", detail={}) is None
    assert (
        storage.insert_ops_alert(alert_date=RUN_DATE, kind="budget_100", dedupe_key="d", detail={})
        is not None
    )


# ---------------------------------------------------------------------------
# Priority order (D5)
# ---------------------------------------------------------------------------
NEWS = [NewsItem(headline="Company news", source="Reuters", url=REUTERS_URL)]
MOVE = Quote(price=100.0, prev_close=95.0, change_pct=5.26, as_of="")
FLAT = Quote(price=100.0, prev_close=100.0, change_pct=0.0, as_of="")


def raw(symbol: str, *, news: bool = True, quote: Quote = MOVE) -> RawTickerData:
    return RawTickerData(symbol=symbol, name=symbol, quote=quote, news=NEWS if news else [])


def holding(user: str, symbol: str, weight: float | None = None) -> Holding:
    return Holding(user_id=user, symbol=symbol, weight_pct=weight)


def test_dispatch_order_news_then_holders_then_weight_then_symbol() -> None:
    raws = [
        raw("QUIET", news=False, quote=FLAT),  # quiet: no LLM call, dispatched first
        raw("MOVEONLY", news=False),  # non-quiet only because of the price move
        raw("ONEHOLDER"),
        raw("TWOHOLDERS"),
        raw("HEAVY"),
        raw("ALSOONE"),
    ]
    holdings = [
        holding("u1", "TWOHOLDERS"), holding("u2", "TWOHOLDERS"),
        holding("u1", "ONEHOLDER", 5.0), holding("u1", "HEAVY", 60.0), holding("u1", "ALSOONE"),
        holding("u1", "MOVEONLY"), holding("u2", "MOVEONLY"), holding("u3", "MOVEONLY"),
    ]  # fmt: skip

    goal_aware = dispatch_order(raws, holdings, RUN_DATE, make_settings(personalization_mode="goal_aware"))
    assert [r.symbol for r in goal_aware] == [
        "QUIET",
        "TWOHOLDERS",
        "HEAVY",
        "ONEHOLDER",
        "ALSOONE",
        "MOVEONLY",
    ]

    # format_only skips (c) position weight: ties fall back to the symbol.
    format_only = dispatch_order(raws, holdings, RUN_DATE, make_settings(personalization_mode="format_only"))
    assert [r.symbol for r in format_only] == [
        "QUIET",
        "TWOHOLDERS",
        "ALSOONE",
        "HEAVY",
        "ONEHOLDER",
        "MOVEONLY",
    ]


# ---------------------------------------------------------------------------
# Degrade past 100%
# ---------------------------------------------------------------------------
async def test_over_budget_degrades_the_remaining_tickers_in_priority_order() -> None:
    storage = InMemoryStorage()
    for r in (raw("AAA"), raw("BBB"), raw("CCC", news=False), raw("QQQQ", news=False, quote=FLAT)):
        storage.upsert_raw_ticker_data(RUN_DATE, r)
    holdings = [holding("u1", "AAA"), holding("u1", "BBB"), holding("u2", "BBB"), holding("u1", "CCC")]
    spend(storage, "0.50", stage="macro")  # macro already ran today and counts toward the cap

    def handler(req, tag):
        # Each analyst call costs $0.30 (what ClaudeClient's recorder would write).
        symbol = re.search(r"(?:Security|Symbol): (\w+)", req.user).group(1)
        spend(storage, "0.30", stage="analyze")
        if req.system == RESEARCH_SYSTEM:
            return "notes " + REUTERS_URL
        assert req.system == STRUCTURE_SYSTEM
        return {
            "symbol": symbol, "headline": f"{symbol} news", "materiality": 2, "price_context": "",
            "developments": [{"title": "t", "what_happened": "w", "why_it_matters": "m", "category": "news",
                              "source_ids": [0]}],
            "upcoming": [],
            "sources": [{"id": 0, "title": "s", "url": REUTERS_URL, "publisher": "Reuters"}],
        }  # fmt: skip

    llm = FakeLLM(handler)
    settings = make_settings(llm_daily_budget_usd=1.0, analyst_concurrency=1)
    g = BudgetGate(storage, settings, clock=lambda: NOW)

    await analyze(
        storage, llm, settings, RUN_DATE, ["AAA", "BBB", "CCC", "QQQQ"], budget=g, holdings=holdings
    )

    # BBB (news, 2 holders) goes first and pushes spend to $1.10; AAA and CCC are then cut.
    assert llm.tags() == ["analyst:BBB:research", "analyst:BBB:structure"]
    stored = storage.get_ticker_digests(RUN_DATE)
    assert stored["BBB"].model == "claude-opus-5"
    assert stored["AAA"].model == f"{LIMITED_MODEL_TAG}:budget"
    assert stored["AAA"].digest.headline.startswith(LIMITED_COVERAGE_PREFIX)
    assert stored["CCC"].model == f"{UNAVAILABLE_MODEL_TAG}:budget"
    assert stored["CCC"].digest.headline == COVERAGE_UNAVAILABLE_HEADLINE
    assert stored["QQQQ"].model is None  # quiet tickers never needed the model
    assert {k for k, _ in storage.ops_alerts} == {"budget_80", "budget_100"}

    counts, _ = _analyze_counts(storage, RUN_DATE, ["AAA", "BBB", "CCC", "QQQQ"])
    assert (counts["analyzed"], counts["limited"], counts["unavailable"], counts["degraded"]) == (1, 1, 1, 2)


async def test_analysis_is_not_gated_without_a_budget_gate_or_under_budget() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, raw("AAA"))
    llm = FakeLLM(lambda req, tag: "notes" if req.system == RESEARCH_SYSTEM else {"symbol": "AAA", "headline": "h",
                  "materiality": 1, "price_context": "", "developments": [], "upcoming": [], "sources": []})  # fmt: skip
    settings = make_settings(llm_daily_budget_usd=1.0)
    spend(storage, "0.10")
    await analyze(
        storage, llm, settings, RUN_DATE, ["AAA"], budget=BudgetGate(storage, settings, clock=lambda: NOW)
    )
    assert len(llm.calls) == 2


class IndexVendor:
    name = "fake"

    async def quote(self, symbol):
        return Quote(price=100.0, prev_close=100.0, change_pct=0.4, as_of="")


async def test_macro_and_compose_still_run_when_over_budget() -> None:
    """Only the analyst consults the gate; the other stages keep running (and keep being counted)."""
    storage = seeded_storage()
    spend(storage, "999")

    def handler(req, tag):
        if tag == "macro:research":
            return "HEADLINE: steady"
        if tag == "macro:structure":
            return {"headline": "Steady", "summary": "Flat.", "indices": [], "calendar": [], "themes": [],
                    "sources": []}  # fmt: skip
        return good_brief().model_dump(mode="json")

    llm = FakeLLM(handler)
    settings = make_settings(llm_daily_budget_usd=1.0)
    await run_macro(storage, llm, settings, RUN_DATE, market=IndexVendor(), force=True)
    await compose(storage, llm, settings, RUN_DATE, [profile()], use_batch=False, force=True)

    assert llm.tags()[:2] == ["macro:research", "macro:structure"]
    assert any(t.startswith("compose") for t in llm.tags())
    assert storage.get_market_digest(RUN_DATE).model != "fallback"
    assert storage.get_brief(profile().user_id, RUN_DATE) is not None
