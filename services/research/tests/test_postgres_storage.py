"""Story 3.7 AC2: every public PostgresStorage method against a real Supabase Postgres, compared with
InMemoryStorage for the same inputs.

Marked `postgres`; skipped unless DATABASE_URL is set (the CI `integration` job sets it after
`supabase start`). Uses its own users, symbols (ZTEST*), and a far-future date, and deletes them afterwards.
"""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest

from research.db import InMemoryStorage, PostgresStorage, StoredFilingChange
from research.models import (
    BriefRecord,
    DeliveryRecord,
    FilingChangeSummary,
    FilingRef,
    Quote,
    RawTickerData,
    SectorDigest,
    SharedItem,
    Source,
)
from research.ops.budget import BudgetGate
from research.ops.usage import UsageRow, cost_usd
from tests.helpers import digest, make_settings, market_digest

DATABASE_URL = os.environ.get("DATABASE_URL")

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(not DATABASE_URL, reason="DATABASE_URL not set (runs in the CI integration job)"),
]

DAY = date(2031, 1, 6)  # far from any real run date; rows for it are deleted afterwards
DAY2 = DAY + timedelta(days=1)
SYMBOLS = ("ZTESTA", "ZTESTB", "ZTESTC")
SECURITIES = [
    {"symbol": "ZTESTA", "name": "Test A Inc.", "type": "stock", "exchange": "Nasdaq", "cik": "0000000001"},
    {"symbol": "ZTESTB", "name": "Test B Corp.", "type": "stock", "exchange": "NYSE", "cik": None},
    {"symbol": "ZTESTC", "name": "Test C ETF", "type": "etf", "exchange": "NYSE Arca", "cik": None},
]


def _sql(conn: Any, sql: str, params: tuple = ()) -> list[Any]:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else []


def _create_user(conn: Any, email: str) -> str:
    """auth.users insert needs a valid invite (require_invite trigger); the profile row comes from a trigger."""
    token = _sql(conn, "select public.create_invite(%s::text, 1, 'pytest')", (email,))[0][0]
    user_id = str(uuid.uuid4())
    _sql(
        conn,
        "insert into auth.users (id, email, email_confirmed_at, raw_user_meta_data) "
        "values (%s, %s, now(), jsonb_build_object('invite_token', %s::text))",
        (user_id, email, token),
    )
    return user_id


PROFILE_UPDATES: dict[str, Any] = {
    "display_name": "Pat Postgres",
    "timezone": "America/Chicago",
    "delivery_channel": "both",
    "delivery_time": "06:30",
    "weekend_recap": True,
    "onboarding_done": True,
    "questionnaire": {"version": 1, "experience": "intermediate", "brief_length": "short"},
}


@pytest.fixture(scope="module")
def env() -> Iterator[dict[str, Any]]:
    import psycopg
    from psycopg.types.json import Jsonb

    conn = psycopg.connect(DATABASE_URL, autocommit=True)
    suffix = uuid.uuid4().hex[:8]
    onboarded = _create_user(conn, f"pg-a-{suffix}@example.com")
    pending = _create_user(conn, f"pg-b-{suffix}@example.com")
    phone = f"+1555{int(suffix, 16) % 10_000_000:07d}"
    _sql(
        conn,
        "update public.profiles set display_name = %s, timezone = %s, delivery_channel = %s, "
        "delivery_time = %s, weekend_recap = %s, onboarding_done = %s, questionnaire = %s, phone_e164 = %s, "
        "phone_verified = true where user_id = %s",
        (*[PROFILE_UPDATES[k] for k in ("display_name", "timezone", "delivery_channel", "delivery_time",
                                        "weekend_recap", "onboarding_done")],
         Jsonb(PROFILE_UPDATES["questionnaire"]), phone, onboarded),
    )  # fmt: skip
    for sec in SECURITIES:
        _sql(
            conn,
            "insert into public.securities (symbol, name, type, exchange, cik) values (%s, %s, %s, %s, %s) "
            "on conflict (symbol) do update set name = excluded.name, type = excluded.type, "
            "exchange = excluded.exchange, cik = excluded.cik",
            (sec["symbol"], sec["name"], sec["type"], sec["exchange"], sec["cik"]),
        )
    holdings = [
        {
            "user_id": onboarded,
            "symbol": "ZTESTA",
            "shares": 10.5,
            "weight_pct": None,
            "account_type": "taxable",
        },
        {
            "user_id": onboarded,
            "symbol": "ZTESTA",
            "shares": 2.0,
            "weight_pct": None,
            "account_type": "roth_ira",
        },
        {
            "user_id": onboarded,
            "symbol": "ZTESTC",
            "shares": None,
            "weight_pct": 40.0,
            "account_type": "401k",
        },
        {
            "user_id": pending,
            "symbol": "ZTESTB",
            "shares": 1.0,
            "weight_pct": None,
            "account_type": "taxable",
        },
    ]
    for h in holdings:
        _sql(
            conn,
            "insert into public.holdings (user_id, symbol, shares, weight_pct, account_type) values (%s, %s, %s, %s, %s)",
            (h["user_id"], h["symbol"], h["shares"], h["weight_pct"], h["account_type"]),
        )
    watchlist = [{"user_id": onboarded, "symbol": "ZTESTB"}]
    _sql(conn, "insert into public.watchlist (user_id, symbol) values (%s, %s)", (onboarded, "ZTESTB"))
    # SMS-001: the latest SMS consent event for this number is an opt-out.
    _sql(
        conn,
        "insert into public.consents (user_id, type, consent_text, version, channel_address) "
        "values (null, 'sms_opt_out', 'STOP', 'test', %s)",
        (f"{phone}9"[:15],),
    )
    opted_out_number = f"{phone}9"[:15]

    pg = PostgresStorage(DATABASE_URL)  # type: ignore[arg-type]
    mem = InMemoryStorage.from_dict(
        {
            "profiles": [row.model_dump(mode="json") for row in pg.list_profiles([onboarded, pending],
                                                                                 onboarded_only=False)],
            "securities": SECURITIES,
            "holdings": holdings,
            "watchlist": watchlist,
        }
    )  # fmt: skip
    mem.opted_out_numbers.add(opted_out_number)
    try:
        yield {
            "conn": conn,
            "pg": pg,
            "mem": mem,
            "onboarded": onboarded,
            "pending": pending,
            "phone": phone,
            "opted_out_number": opted_out_number,
        }
    finally:
        pg.close()
        for table, column in (("raw_ticker_data", "date"), ("ticker_digests", "date"), ("market_digests", "date"),
                              ("sector_digests", "date"),
                              ("pipeline_runs", "run_date"), ("llm_usage", "usage_date"),
                              ("ops_alerts", "alert_date")):  # fmt: skip
            _sql(conn, f"delete from public.{table} where {column} in (%s, %s)", (DAY, DAY2))
        _sql(conn, "delete from public.filing_changes where symbol = any(%s)", (list(SYMBOLS),))
        _sql(conn, "delete from public.consents where channel_address = %s", (opted_out_number,))
        _sql(conn, "delete from auth.users where id in (%s, %s)", (onboarded, pending))
        _sql(conn, "delete from public.securities where symbol = any(%s)", (list(SYMBOLS),))
        conn.close()


def both(env: dict[str, Any]) -> tuple[PostgresStorage, InMemoryStorage]:
    return env["pg"], env["mem"]


def _key(rows: list[Any]) -> list[Any]:
    return sorted(json.dumps(r.model_dump(mode="json"), sort_keys=True) for r in rows)


def test_profiles_match_and_hold_the_stored_values(env) -> None:
    pg, mem = both(env)
    ids = [env["onboarded"], env["pending"]]
    assert _key(pg.list_profiles(ids)) == _key(mem.list_profiles(ids))
    assert _key(pg.list_profiles(ids, onboarded_only=False)) == _key(
        mem.list_profiles(ids, onboarded_only=False)
    )
    [p] = pg.list_profiles(ids)
    assert p.user_id == env["onboarded"]
    assert (p.timezone, p.delivery_channel, p.delivery_time.isoformat()) == (
        "America/Chicago",
        "both",
        "06:30:00",
    )
    assert p.weekend_recap and p.onboarding_done and p.phone_verified and p.phone_e164 == env["phone"]
    assert p.email_verified and p.email and p.email.startswith("pg-a-")  # synced from auth.users by trigger
    assert (p.questionnaire.experience, p.questionnaire.brief_length) == ("intermediate", "short")
    assert pg.list_profiles([]) == []
    everyone = {x.user_id for x in pg.list_profiles(None, onboarded_only=False)}
    assert set(ids) <= everyone


def test_holdings_watchlist_and_securities_match(env) -> None:
    pg, mem = both(env)
    ids = [env["onboarded"], env["pending"]]
    assert _key(pg.list_holdings(ids)) == _key(mem.list_holdings(ids))
    assert len(pg.list_holdings([env["onboarded"]])) == 3
    assert {(h.shares, h.weight_pct) for h in pg.list_holdings([env["onboarded"]])} == {
        (10.5, None), (2.0, None), (None, 40.0),
    }  # fmt: skip
    assert _key(pg.list_watchlist(ids)) == _key(mem.list_watchlist(ids))
    wanted = ["ZTESTA", "ZTESTC", "NOPE_NOT_A_SYMBOL"]
    assert {k: v.model_dump() for k, v in pg.get_securities(wanted).items()} == {
        k: v.model_dump() for k, v in mem.get_securities(wanted).items()
    }
    assert pg.get_securities(iter(["ZTESTB"]))["ZTESTB"].cik is None  # any iterable, not just lists


def test_raw_ticker_data_upsert_and_get(env) -> None:
    pg, mem = both(env)
    for store in (pg, mem):
        store.upsert_raw_ticker_data(DAY, RawTickerData(symbol="ZTESTA", name="first"))
        store.upsert_raw_ticker_data(
            DAY,
            RawTickerData(
                symbol="ZTESTA",
                name="Test A Inc.",
                quote=Quote(price=10.0, prev_close=9.5, change_pct=5.26, as_of="2031-01-06T13:00:00+00:00"),
                errors=["news: HTTP 500"],
            ),
        )
        store.upsert_raw_ticker_data(DAY, RawTickerData(symbol="ZTESTB"))
        store.upsert_raw_ticker_data(DAY2, RawTickerData(symbol="ZTESTB", name="next day"))
    for symbols in (None, ["ZTESTA"], {"ZTESTB", "ZTESTC"}, []):
        got = {k: v.model_dump() for k, v in pg.get_raw_ticker_data(DAY, symbols).items()}
        want = {k: v.model_dump() for k, v in mem.get_raw_ticker_data(DAY, symbols).items()}
        if symbols is None:  # other rows may exist for DAY only if a previous run crashed; compare ours
            got = {k: v for k, v in got.items() if k in SYMBOLS}
        assert got == want
    assert pg.get_raw_ticker_data(DAY, ["ZTESTA"])["ZTESTA"].quote.price == 10.0  # upsert replaced the row


def test_ticker_and_market_digests_upsert_and_get(env) -> None:
    pg, mem = both(env)
    for store in (pg, mem):
        store.upsert_ticker_digest(DAY, digest("ZTESTA", 1), model="old", input_tokens=1, output_tokens=1)
        store.upsert_ticker_digest(
            DAY, digest("ZTESTA", 3), model="claude-opus-5", input_tokens=10, output_tokens=5
        )
        store.upsert_ticker_digest(
            DAY, digest("ZTESTB", 0), model=None, input_tokens=None, output_tokens=None
        )
        store.upsert_market_digest(DAY, market_digest(), model="fallback")
        store.upsert_market_digest(DAY, market_digest(), model="claude-opus-5")

    def dump(d: dict) -> dict:
        return {k: (v.digest.model_dump(), v.model) for k, v in d.items() if k in SYMBOLS}

    for symbols in (None, ["ZTESTA"], ["ZTESTB", "ZTESTC"]):
        assert dump(pg.get_ticker_digests(DAY, symbols)) == dump(mem.get_ticker_digests(DAY, symbols))
    assert pg.get_ticker_digests(DAY, ["ZTESTA"])["ZTESTA"].digest.materiality == 3
    got, want = pg.get_market_digest(DAY), mem.get_market_digest(DAY)
    assert got is not None and want is not None
    assert (got.digest.model_dump(), got.model) == (want.digest.model_dump(), want.model)
    assert pg.get_market_digest(DAY2 + timedelta(days=30)) is None


def test_ticker_digest_history_matches(env) -> None:
    """Story 3.12: the repeat filter's memory, start <= date < end, oldest first."""
    pg, mem = both(env)
    for store in (pg, mem):
        store.upsert_ticker_digest(DAY2, digest("ZTESTA", 2), model="m", input_tokens=1, output_tokens=1)
        store.upsert_ticker_digest(DAY, digest("ZTESTA", 3), model="m", input_tokens=1, output_tokens=1)
        store.upsert_ticker_digest(DAY, digest("ZTESTB", 1), model="m", input_tokens=1, output_tokens=1)

    def dump(h: dict) -> dict:
        return {s: [(d, g.model_dump()) for d, g in rows] for s, rows in h.items()}

    first, last = min(DAY, DAY2), max(DAY, DAY2)
    for symbols, end in ((["ZTESTA"], last + timedelta(days=1)), (["ZTESTA", "ZTESTB"], last)):
        got = pg.get_ticker_digest_history(symbols, first, end)
        assert dump(got) == dump(mem.get_ticker_digest_history(symbols, first, end))
    assert [
        d for d, _ in pg.get_ticker_digest_history(["ZTESTA"], first, last + timedelta(days=1))["ZTESTA"]
    ] == [
        first,
        last,
    ]


def test_sector_digests_upsert_and_get(env) -> None:
    """Story 3.9: shared sector items per SIC industry and day (migration 20261001010000_four_sections.sql)."""
    pg, mem = both(env)
    first = SectorDigest(sic_code="3674", sic_description="Semiconductors")
    second = SectorDigest(
        sic_code="3674",
        sic_description="Semiconductors",
        items=[SharedItem(headline="Chip supply eases", summary="s", category="sector", source_ids=[0])],
        sources=[Source(id=0, title="t", url="https://www.reuters.com/x", publisher="Reuters")],
    )
    for store in (pg, mem):
        store.upsert_sector_digest(DAY, first, model="fallback")
        store.upsert_sector_digest(DAY, second, model="claude-opus-5")

    def dump(d: dict) -> dict:
        return {k: (v.digest.model_dump(), v.model) for k, v in d.items()}

    assert dump(pg.get_sector_digests(DAY)) == dump(mem.get_sector_digests(DAY))
    assert pg.get_sector_digests(DAY)["3674"].digest.items[0].headline == "Chip supply eases"
    assert pg.get_sector_digests(DAY2 + timedelta(days=30)) == {}


def test_llm_usage_accepts_the_sector_stage(env) -> None:
    day = DAY + timedelta(days=3)  # its own date: other tests assert exact totals for DAY and DAY2
    try:
        env["pg"].insert_llm_usage(
            UsageRow(usage_date=day, stage="sector", model="claude-sonnet-5", cost_usd=Decimal("0.01"))
        )
        sql = "select count(*) from public.llm_usage where usage_date = %s and stage = 'sector'"
        assert _sql(env["conn"], sql, (day,))[0][0] == 1
    finally:
        _sql(env["conn"], "delete from public.llm_usage where usage_date = %s", (day,))


def _brief_view(r: BriefRecord | None) -> dict[str, Any] | None:
    return None if r is None else r.model_dump(mode="json", exclude={"id", "created_at"})


def _delivery_view(r: DeliveryRecord) -> dict[str, Any]:
    return r.model_dump(mode="json", exclude={"id", "brief_id", "created_at"})


def test_brief_lifecycle_and_deliveries(env) -> None:
    pg, mem = both(env)
    uid, other = env["onboarded"], env["pending"]
    ids: dict[str, dict[str, str]] = {}
    for name, store in (("pg", pg), ("mem", mem)):
        first = store.upsert_brief(uid, DAY, title="Draft 1", items={"title": "Draft 1", "items": []})
        store.update_brief(
            first.id, html="<p>x</p>", markdown="x", sms_text="x", review_status="flagged",
            review_notes={"passed": False}, status="draft",
        )  # fmt: skip
        again = store.upsert_brief(uid, DAY, title="Draft 2", items={"title": "Draft 2", "items": [1]})
        assert again.id == first.id  # same (user, date) row
        second_day = store.upsert_brief(uid, DAY2, title="Day 2", items={})
        other_user = store.upsert_brief(other, DAY, title="Other", items={})
        ids[name] = {"day1": first.id, "day2": second_day.id, "other": other_user.id}

    # Postgres resets the review fields on a compose upsert; the in-memory store must match.
    assert _brief_view(pg.get_brief(uid, DAY)) == _brief_view(mem.get_brief(uid, DAY))
    got = pg.get_brief(uid, DAY)
    assert got is not None and got.title == "Draft 2" and got.html is None and got.review_status == "pending"
    assert pg.get_brief(uid, DAY2 + timedelta(days=1)) is None

    for store, i in ((pg, ids["pg"]), (mem, ids["mem"])):
        store.update_brief(
            i["day1"], review_status="passed", status="ready", review_notes={"summary": "ok"},
            items={"title": "Final", "items": []}, title="Final",
        )  # fmt: skip
        store.update_brief(i["day2"], status="skipped", review_notes=None)
    with pytest.raises(ValueError):
        pg.update_brief(ids["pg"]["day1"], user_id=other)
    pg.update_brief(ids["pg"]["day1"])  # no fields: no-op

    def listed(store, **kw) -> list[Any]:
        rows = [r for r in store.list_briefs(**kw) if r.user_id in (uid, other)]
        return sorted((_brief_view(r) for r in rows), key=lambda d: (d["user_id"], d["date"]))

    for kw in (
        {"dates": [DAY]},
        {"dates": [DAY, DAY2], "user_ids": [uid]},
        {"dates": [DAY], "statuses": ["ready"]},
        {"dates": [DAY, DAY2], "review_statuses": ["pending"], "statuses": ["draft", "skipped"]},
        {"user_ids": [other]},
        {"dates": []},
    ):
        assert listed(pg, **kw) == listed(mem, **kw), kw
    assert [r.title for r in pg.list_briefs(dates=[DAY], statuses=["ready"], user_ids=[uid])] == ["Final"]

    for store, i in ((pg, ids["pg"]), (mem, ids["mem"])):
        assert store.has_sent_email(uid) is False
        store.insert_delivery(
            brief_id=i["day1"],
            user_id=uid,
            channel="email",
            status="failed",
            provider_id=None,
            error="HTTP 500",
        )
        assert store.has_sent_email(uid) is False  # a failed attempt doesn't count
        rec = store.insert_delivery(
            brief_id=i["day1"], user_id=uid, channel="email", status="sent", provider_id="re_123", error=None
        )
        assert rec.brief_id == i["day1"] and rec.created_at is not None
        assert store.has_sent_email(uid) is True
    assert [_delivery_view(d) for d in pg.list_deliveries(ids["pg"]["day1"])] == [
        _delivery_view(d) for d in mem.list_deliveries(ids["mem"]["day1"])
    ]
    assert [d.status for d in pg.list_deliveries(ids["pg"]["day1"])] == ["failed", "sent"]  # oldest first
    assert pg.list_deliveries(ids["pg"]["day2"]) == []


def test_sms_number_opted_out(env) -> None:
    pg, mem = both(env)
    for number in (env["opted_out_number"], env["phone"], "+19999999999"):
        assert pg.sms_number_opted_out(number) == mem.sms_number_opted_out(number), number
    assert pg.sms_number_opted_out(env["opted_out_number"]) is True


def test_advisory_lock_blocks_a_second_connection(env) -> None:
    pg, mem = both(env)
    key = f"deliver:{uuid.uuid4()}"
    other = PostgresStorage(DATABASE_URL)  # type: ignore[arg-type]
    try:
        for store, second in ((pg, other), (mem, mem)):
            assert store.acquire_lock(key) is True
            assert second.acquire_lock(key) is False
            store.release_lock(key)
            assert second.acquire_lock(key) is True
            second.release_lock(key)
    finally:
        other.close()


def test_pipeline_runs_start_finish_list(env) -> None:
    pg, mem = both(env)
    t0 = datetime(2031, 1, 6, 9, 0, tzinfo=UTC)
    for store in (pg, mem):
        collect = store.start_pipeline_run(
            run_date=DAY, stage="collect", trigger="manual", execution_id=None,
            deadline_at=t0 + timedelta(minutes=45), started_at=t0,
        )  # fmt: skip
        analyze = store.start_pipeline_run(
            run_date=DAY, stage="analyze", trigger="scheduler", execution_id="exec-1",
            deadline_at=None, started_at=t0 + timedelta(minutes=1),
        )  # fmt: skip
        store.finish_pipeline_run(
            collect, status="partial", counts={"symbols": 3, "failed": 1}, deadline_missed=True,
            error=None, finished_at=t0 + timedelta(minutes=50),
        )  # fmt: skip
        store.finish_pipeline_run(
            analyze, status="failed", counts={}, deadline_missed=False, error="RuntimeError: boom",
            finished_at=t0 + timedelta(minutes=2),
        )  # fmt: skip

    def view(store) -> list[dict[str, Any]]:
        out = []
        for r in store.list_pipeline_runs(DAY):
            d = dict(vars(r))
            d.pop("id")
            out.append(d)
        return out

    assert view(pg) == view(mem)
    assert [r.stage for r in pg.list_pipeline_runs(DAY)] == ["collect", "analyze"]  # ordered by started_at
    assert pg.list_pipeline_runs(DAY2 + timedelta(days=60)) == []


def test_snapshot_from_postgres_copies_the_run_date(env) -> None:
    """--dry-run without --fixtures snapshots Postgres into memory (run.open_storage)."""
    pg, _ = both(env)
    pg.upsert_raw_ticker_data(DAY, RawTickerData(symbol="ZTESTC", name="snap"))
    snap = InMemoryStorage.snapshot_from(pg, DAY, [env["onboarded"]])
    assert list(snap.profiles) == [env["onboarded"]]
    assert {h.symbol for h in snap.holdings} == {"ZTESTA", "ZTESTC"}
    assert set(snap.securities) == {"ZTESTA", "ZTESTB", "ZTESTC"}
    assert "ZTESTC" in snap.get_raw_ticker_data(DAY)


def test_llm_usage_ledger_and_spend(env) -> None:
    """Story 3.6: rows land in public.llm_usage (check constraints, uuid FK) and sum per ET date."""
    pg, mem = both(env)
    rows = [
        UsageRow(DAY, "analyze", "claude-sonnet-5", cost_usd("claude-sonnet-5", 10_000, 3_000, 10_000, 0, 4),
                 symbol="ZTESTA", input_tokens=10_000, output_tokens=3_000, cache_read_tokens=10_000,
                 web_search_requests=4),
        UsageRow(DAY, "compose", "claude-opus-5", cost_usd("claude-opus-5", 5_000, 2_000, batch=True),
                 user_id=env["onboarded"], batch=True, input_tokens=5_000, output_tokens=2_000),
        UsageRow(DAY, "review", "claude-opus-5", Decimal("0.000123"), user_id=env["onboarded"], outcome="refused"),
        UsageRow(DAY, "rewrite", "claude-opus-5", Decimal("0.01"), outcome="truncated"),
        UsageRow(DAY2, "macro", "claude-opus-5", Decimal("1.5"), outcome="error"),
    ]  # fmt: skip
    for store in (pg, mem):
        for row in rows:
            store.insert_llm_usage(row)

    for day in (DAY, DAY2, DAY2 + timedelta(days=30)):
        assert pg.llm_spend_on(day) == mem.llm_spend_on(day)
    assert pg.llm_spend_on(DAY) == Decimal("0.092000") + Decimal("0.037500") + Decimal("0.010123")
    assert pg.llm_spend_on(DAY2 + timedelta(days=30)) == Decimal(0)

    # The view the admin page and the daily summary read (Stories 4.7 and 6.1).
    view = _sql(
        env["conn"],
        "select stage, model, calls, input_tokens, output_tokens, web_search_requests, cost_usd "
        "from public.llm_spend_daily where usage_date = %s order by stage",
        (DAY,),
    )
    assert [(r[0], r[2]) for r in view] == [("analyze", 1), ("compose", 1), ("review", 1), ("rewrite", 1)]
    assert view[0][3:6] == (10_000, 3_000, 4)
    total = _sql(
        env["conn"], "select sum(cost_usd) from public.llm_spend_daily where usage_date = %s", (DAY,)
    )
    assert total[0][0] == pg.llm_spend_on(DAY)


def test_ops_alerts_dedupe_and_sent_at(env) -> None:
    pg, mem = both(env)
    sent = datetime(2031, 1, 6, 10, 0, tzinfo=UTC)
    for store in (pg, mem):
        first = store.insert_ops_alert(alert_date=DAY, kind="budget_80", dedupe_key=DAY.isoformat(),
                                       detail={"spent_usd": "8.00"})  # fmt: skip
        assert first is not None
        assert (
            store.insert_ops_alert(alert_date=DAY, kind="budget_80", dedupe_key=DAY.isoformat(), detail={})
            is None
        )
        store.mark_ops_alert_sent(first, sent)
    [row] = _sql(
        env["conn"],
        "select kind, detail, sent_at from public.ops_alerts where alert_date = %s and kind = 'budget_80'",
        (DAY,),
    )
    assert row[0] == "budget_80" and row[1] == {"spent_usd": "8.00"} and row[2] == sent


async def test_budget_gate_reads_postgres_spend(env) -> None:
    pg, _ = both(env)
    pg.insert_llm_usage(UsageRow(DAY2, "compose", "claude-opus-5", Decimal("12.5")))
    noon_et = datetime(2031, 1, 7, 17, 0, tzinfo=UTC)

    gate = BudgetGate(
        pg, make_settings(llm_daily_budget_usd=10.0, admin_alert_email=""), clock=lambda: noon_et
    )
    assert await gate.check() == "over"
    kinds = _sql(
        env["conn"], "select kind from public.ops_alerts where alert_date = %s order by kind", (DAY2,)
    )
    assert [k[0] for k in kinds] == ["budget_100", "budget_80"]


def _filing_summary(symbol: str) -> FilingChangeSummary:
    filing = FilingRef(form="10-Q", accession="0000000001-31-000002", filed_at="2031-01-03",
                       url="https://www.sec.gov/Archives/edgar/data/1/000000000131000002/a.htm")  # fmt: skip
    prior = filing.model_copy(update={"accession": "0000000001-30-000001", "filed_at": "2030-01-04"})
    return FilingChangeSummary(
        symbol=symbol, form="10-Q", filing=filing, prior=prior, headline="New 10-Q: 1 risk factor added",
        overview="Added a risk factor about tariffs.", importance=3, changes=[], sections_compared=["risk_factors"],
    )  # fmt: skip


def test_filing_changes_upsert_keys_and_get(env) -> None:
    """Story 8.2 (migration 20261009000000_filing_changes.sql): one row per (symbol, accession); only "ready" rows for
    the brief date come back."""
    pg, mem = both(env)
    ready = StoredFilingChange(
        "ZTESTA", "10-Q", "0000000001-31-000002", date(2031, 1, 3), "failed", prior_accession="0000000001-30-000001",
        brief_date=DAY, error="first try failed",
    )  # fmt: skip
    other = StoredFilingChange(
        "ZTESTB", "10-K", "0000000002-31-000001", date(2031, 1, 3), "no_prior", brief_date=DAY
    )
    for store in (pg, mem):
        first_id = store.upsert_filing_change(ready)
        # A rerun replaces the row (same id): now ready, with its summary and tokens.
        again = StoredFilingChange(
            **{**vars(ready), "status": "ready", "summary": _filing_summary("ZTESTA"), "error": None,
               "model": "claude-sonnet-5", "input_tokens": 1200, "output_tokens": 300}
        )  # fmt: skip
        assert store.upsert_filing_change(again) == first_id
        store.upsert_filing_change(other)
        assert store.filing_change_keys(["ZTESTA", "ZTESTB", "ZTESTC"]) == {
            ("ZTESTA", "0000000001-31-000002"),
            ("ZTESTB", "0000000002-31-000001"),
        }

    def view(store) -> dict[str, list[dict[str, Any]]]:
        return {
            s: [
                {**vars(r), "id": None, "summary": r.summary.model_dump() if r.summary else None}
                for r in rows
            ]
            for s, rows in store.get_filing_changes(DAY, ["ZTESTA", "ZTESTB"]).items()
        }

    assert view(pg) == view(mem)
    assert list(view(pg)) == ["ZTESTA"]  # "no_prior" rows never reach a brief
    assert pg.get_filing_changes(DAY2, ["ZTESTA"]) == {}


def test_ledgers_accept_the_filings_stage(env) -> None:
    day = DAY + timedelta(days=4)
    try:
        env["pg"].insert_llm_usage(
            UsageRow(
                usage_date=day,
                stage="filings",
                model="claude-sonnet-5",
                cost_usd=Decimal("0.05"),
                symbol="ZTESTA",
            )
        )
        run_id = env["pg"].start_pipeline_run(
            run_date=day, stage="filings", trigger="manual", execution_id=None, deadline_at=None,
            started_at=datetime(2031, 1, 10, 9, 0, tzinfo=UTC),
        )  # fmt: skip
        assert run_id
        sql = "select count(*) from public.llm_usage where usage_date = %s and stage = 'filings'"
        assert _sql(env["conn"], sql, (day,))[0][0] == 1
    finally:
        _sql(env["conn"], "delete from public.llm_usage where usage_date = %s", (day,))
        _sql(env["conn"], "delete from public.pipeline_runs where run_date = %s", (day,))
