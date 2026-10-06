"""Story 3.7 AC2/AC3: every public chat PostgresStorage method against a real Supabase Postgres, compared with
InMemoryStorage, and the web /chat endpoint answering through PostgresStorage with a fake model.

Marked `postgres`; skipped unless DATABASE_URL is set (the CI `integration` job sets it after
`supabase start`). Creates its own users, symbols, and KB corpus, and deletes them afterwards.

Fixtures always use DATABASE_URL (admin). The storage under test uses CHAT_DATABASE_URL when it is set, so CI
runs this file a second time as the least-privilege `chat_service` login (migration 20261005010000).
"""

from __future__ import annotations

import dataclasses
import os
import uuid
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from chat.app import Services, create_app
from chat.assistant import Assistant
from chat.db import Brief, Holding, InMemoryStorage, NewKbChunk, PostgresStorage, Profile, TickerDigest
from chat.policy import DISCLAIMER_SHORT
from tests.conftest import NOW, TODAY, FakeClaude, response, text_block

DATABASE_URL = os.environ.get("DATABASE_URL")
CHAT_DATABASE_URL = os.environ.get("CHAT_DATABASE_URL") or DATABASE_URL

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(not DATABASE_URL, reason="DATABASE_URL not set (runs in the CI integration job)"),
]

DAY = date(2031, 2, 3)
SYMBOLS = ("ZCHATA", "ZCHATB")
QUESTIONNAIRE = {"version": 1, "experience": "beginner", "chat_style": "simple", "chat_focus": "dividends"}
DIM = 1024  # kb_chunks.embedding is vector(1024)


def _sql(conn: Any, sql: str, params: tuple = ()) -> list[Any]:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else []


def _create_user(conn: Any, email: str, *, confirmed: bool) -> str:
    """auth.users insert needs a valid invite (require_invite trigger); the profile row comes from a trigger."""
    token = _sql(conn, "select public.create_invite(%s::text, 1, 'pytest')", (email,))[0][0]
    user_id = str(uuid.uuid4())
    _sql(
        conn,
        "insert into auth.users (id, email, email_confirmed_at, raw_user_meta_data) "
        "values (%s, %s, case when %s then now() end, jsonb_build_object('invite_token', %s::text))",
        (user_id, email, confirmed, token),
    )
    return user_id


def _basis(i: int) -> list[float]:
    v = [0.0] * DIM
    v[i] = 1.0
    return v


@pytest.fixture(scope="module")
def env() -> Iterator[dict[str, Any]]:
    import psycopg
    from psycopg.types.json import Jsonb

    conn = psycopg.connect(DATABASE_URL, autocommit=True)
    suffix = uuid.uuid4().hex[:8]
    n = int(suffix, 16) % 10_000_000
    a_email, b_email = f"Chat-A-{suffix}@Example.com", f"chat-b-{suffix}@example.com"
    a = _create_user(conn, a_email.lower(), confirmed=True)
    b = _create_user(conn, b_email, confirmed=False)
    a_phone, b_phone = f"+1556{n:07d}", f"+1557{n:07d}"
    _sql(
        conn,
        "update public.profiles set display_name = 'Chat A', timezone = 'America/Los_Angeles', questionnaire = %s, "
        "phone_e164 = %s, phone_verified = true where user_id = %s",
        (Jsonb(QUESTIONNAIRE), a_phone, a),
    )
    _sql(conn, "update public.profiles set phone_e164 = %s, phone_verified = false where user_id = %s", (b_phone, b))
    for sym, name in zip(SYMBOLS, ("Chat A Inc.", "Chat B Corp."), strict=True):
        _sql(
            conn,
            "insert into public.securities (symbol, name, type) values (%s, %s, 'stock') "
            "on conflict (symbol) do nothing",
            (sym, name),
        )
    _sql(
        conn,
        "insert into public.holdings (user_id, symbol, shares, weight_pct, account_type) values "
        "(%s, 'ZCHATA', 3, 60, 'taxable'), (%s, 'ZCHATB', null, 40, 'ira'), (%s, 'ZCHATB', 1, null, 'roth_ira')",
        (a, a, a),
    )
    _sql(conn, "insert into public.watchlist (user_id, symbol) values (%s, 'ZCHATB'), (%s, 'ZCHATA')", (a, a))
    briefs = [  # (date, status, review_status, release_action): only DAY and DAY+2 are viewable
        (DAY, "delivered", "passed", None),
        (DAY + timedelta(days=1), "draft", "flagged", None),
        (DAY + timedelta(days=2), "ready", "flagged", "release"),
        (DAY + timedelta(days=3), "ready", "pending", None),
    ]
    items = {"items": [{"symbol": "ZCHATA", "headline": "News"}]}
    for d, status, review, action in briefs:
        _sql(
            conn,
            "insert into public.briefs (user_id, date, title, markdown, sms_text, items, status, review_status, "
            "release_action) values (%s, %s, %s, 'md', 'sms', %s, %s, %s, %s)",
            (a, d, f"Brief {d}", Jsonb(items), status, review, action),
        )
    digests = [(DAY, {"headline": "old"}), (DAY + timedelta(days=2), {"headline": "new"})]
    for d, body in digests:
        _sql(
            conn,
            "insert into public.ticker_digests (symbol, date, digest) values ('ZCHATA', %s, %s)",
            (d, Jsonb(body)),
        )

    pg = PostgresStorage(CHAT_DATABASE_URL, max_size=4)  # type: ignore[arg-type]
    # The KB ingest is an operator job that keeps the admin login (deploy.sh step "kb").
    admin = PostgresStorage(DATABASE_URL, max_size=1)  # type: ignore[arg-type]
    mem = InMemoryStorage()
    for uid in (a, b):
        prof = pg.get_profile(uid)
        assert prof is not None
        mem.add_profile(dataclasses.replace(prof))
    mem.holdings[a] = pg.get_holdings(a)
    mem.watchlists[a] = ["ZCHATA", "ZCHATB"]
    for d, status, review, action in briefs:
        mem.briefs[(a, d)] = Brief(d, f"Brief {d}", "md", "sms", items, status, review, action)
    for d, body in digests:
        mem.digests[("ZCHATA", d)] = body
    try:
        yield {"conn": conn, "pg": pg, "admin": admin, "mem": mem, "a": a, "b": b, "a_email": a_email,
               "b_email": b_email, "a_phone": a_phone, "b_phone": b_phone}  # fmt: skip
    finally:
        pg.close()
        admin.close()
        _sql(conn, "delete from public.kb_chunks where corpus_version like 'pytest-%%'")
        _sql(conn, "delete from public.ticker_digests where symbol = any(%s)", (list(SYMBOLS),))
        _sql(conn, "delete from public.consents where user_id in (%s, %s) or channel_address = %s", (a, b, b_phone))
        _sql(conn, "delete from auth.users where id in (%s, %s)", (a, b))
        _sql(conn, "delete from public.securities where symbol = any(%s)", (list(SYMBOLS),))
        conn.close()


def _p(p: Profile | None) -> dict[str, Any] | None:
    return None if p is None else dataclasses.asdict(p)


def test_profile_lookups(env) -> None:
    pg, mem = env["pg"], env["mem"]
    a = pg.get_profile(env["a"])
    assert a is not None and a.email_verified and a.phone_verified and a.questionnaire == QUESTIONNAIRE
    assert a.timezone == "America/Los_Angeles" and a.display_name == "Chat A"
    assert pg.get_profile(str(uuid.uuid4())) is None
    for uid in (env["a"], env["b"]):
        assert _p(pg.get_profile(uid)) == _p(mem.get_profile(uid))
    for phone in (env["a_phone"], env["b_phone"], "+10000000000"):
        for verified_only in (True, False):
            assert _p(pg.get_profile_by_phone(phone, verified_only=verified_only)) == _p(
                mem.get_profile_by_phone(phone, verified_only=verified_only)
            ), (phone, verified_only)
    assert pg.get_profile_by_phone(env["b_phone"]) is None  # unverified number
    for email in (env["a_email"], env["a_email"].upper(), env["b_email"], "nobody@example.com"):
        for verified_only in (True, False):
            assert _p(pg.get_profile_by_email(email, verified_only=verified_only)) == _p(
                mem.get_profile_by_email(email, verified_only=verified_only)
            ), (email, verified_only)
    assert pg.get_profile_by_email(env["a_email"].upper()).user_id == env["a"]  # case-insensitive
    assert pg.get_profile_by_email(env["b_email"]) is None  # email not confirmed in auth


def test_holdings_watchlist_brief_and_digest(env) -> None:
    pg, mem = env["pg"], env["mem"]
    a = env["a"]
    holdings = pg.get_holdings(a)
    assert holdings == mem.get_holdings(a)
    assert holdings[0] == Holding("ZCHATA", "Chat A Inc.", 3.0, 60.0, "taxable")  # weight desc, nulls last
    assert [h.account_type for h in holdings] == ["taxable", "ira", "roth_ira"]
    assert pg.get_holdings(env["b"]) == [] == mem.get_holdings(env["b"])
    assert pg.get_watchlist(a) == mem.get_watchlist(a) == ["ZCHATA", "ZCHATB"]
    for offset in range(5):
        d = DAY + timedelta(days=offset)
        assert pg.get_brief(a, d) == mem.get_brief(a, d), d
    assert [pg.get_brief(a, DAY + timedelta(days=i)) is not None for i in range(4)] == [True, False, True, False]
    for d in (DAY - timedelta(days=1), DAY, DAY + timedelta(days=1), DAY + timedelta(days=9)):
        assert pg.get_ticker_digest("ZCHATA", d) == mem.get_ticker_digest("ZCHATA", d), d
    assert pg.get_ticker_digest("ZCHATA", DAY + timedelta(days=1)) == TickerDigest("ZCHATA", DAY, {"headline": "old"})
    assert pg.get_ticker_digest("ZCHATB", DAY) is None


def test_conversations_messages_and_counts(env) -> None:
    pg, mem = env["pg"], env["mem"]
    a = env["a"]
    for store in (pg, mem):
        web = store.get_or_create_conversation(a, "web", DAY)
        assert store.get_or_create_conversation(a, "web", DAY) == web
        sms = store.get_or_create_conversation(a, "sms", DAY)
        later = store.get_or_create_conversation(a, "web", DAY + timedelta(days=1))
        assert len({web, sms, later}) == 3
        for i in range(3):
            store.append_message(web, a, "user", f"question {i}")
            store.append_message(
                web, a, "assistant", f"answer {i}", content_blocks={"status": "ok", "turns": [{"n": i}]},
                model="claude-opus-5", input_tokens=10, output_tokens=5,
            )  # fmt: skip
        store.append_message(sms, a, "user", "by text")
        store.append_message(later, a, "user", "next day")

        recent = store.recent_messages(web, 4)
        assert [(m.role, m.content) for m in recent] == [
            ("user", "question 1"), ("assistant", "answer 1"), ("user", "question 2"), ("assistant", "answer 2"),
        ]  # fmt: skip
        assert store.count_messages(web, "user") == 3 and store.count_messages(web, "assistant") == 3
        assert store.count_messages(sms, "assistant") == 0
        assert store.count_user_messages_on(a, DAY) == 4
        assert store.count_user_messages_on(a, DAY, channel="web") == 3
        assert store.count_user_messages_on(a, DAY, channel="sms") == 1
        assert store.count_user_messages_on(a, DAY + timedelta(days=1)) == 1
    row = _sql(
        env["conn"],
        "select m.content_blocks, m.model, m.input_tokens from public.messages m join public.conversations c "
        "on c.id = m.conversation_id where c.user_id = %s and c.started_on = %s and m.content = 'answer 2'",
        (a, DAY),
    )
    assert row == [({"status": "ok", "turns": [{"n": 2}]}, "claude-opus-5", 10)]


def test_consents_and_opt_out_flags(env) -> None:
    pg, mem = env["pg"], env["mem"]
    a, b_phone = env["a"], env["b_phone"]
    for store in (pg, mem):
        store.insert_consent(a, "sms_opt_out", "STOP", "v1", channel_address=env["a_phone"])
        store.insert_consent(None, "sms_opt_out", "STOP from unknown number", "v1", channel_address=b_phone)
        store.insert_consent(a, "email_unsubscribe", "unsubscribed", "v1", ip="203.0.113.9", user_agent="pytest",
                             channel_address="chat-a@example.com")  # fmt: skip
        with pytest.raises(ValueError):
            store.insert_consent(None, "email_unsubscribe", "no user", "v1", channel_address="x@example.com")
        store.set_sms_opted_out(a, True)
        store.set_email_unsubscribed(a, True)
    assert _p(pg.get_profile(a)) == _p(mem.get_profile(a))
    prof = pg.get_profile(a)
    assert prof.sms_opted_out and prof.email_unsubscribed
    rows = _sql(
        env["conn"],
        "select type, user_hash is not null, channel_address, ip from public.consents "
        "where user_id = %s or channel_address = %s order by created_at, type",
        (a, b_phone),
    )
    assert sorted(rows) == sorted([
        ("sms_opt_out", True, env["a_phone"], None),
        ("sms_opt_out", False, b_phone, None),
        ("email_unsubscribe", True, "chat-a@example.com", "203.0.113.9"),
    ])  # fmt: skip
    assert _sql(env["conn"], "select public.sms_number_opted_out(%s)", (b_phone,)) == [(True,)]
    for store in (pg, mem):
        store.set_sms_opted_out(a, False)
        store.set_email_unsubscribed(a, False)
    assert _p(pg.get_profile(a)) == _p(mem.get_profile(a))


def test_kb_replace_corpus_and_search(env) -> None:
    pg, admin, mem = env["pg"], env["admin"], env["mem"]
    version = f"pytest-{uuid.uuid4().hex[:8]}"
    chunks = [
        NewKbChunk("investor.gov", "Dividend basics", "https://www.investor.gov/div", "dividends",
                   "A dividend is a payment a company makes to shareholders from its earnings.", _basis(0)),
        NewKbChunk("finra", "What is a bond", None, "fundamentals",
                   "A bond is a loan to a company or government that pays interest.", _basis(1)),
        NewKbChunk("glossary", "Ex-dividend date", None, "dividends",
                   "Buy before the ex-dividend date to receive the next dividend payment.", None),
    ]  # fmt: skip
    for store in (admin, mem):
        assert store.kb_replace_corpus(version, chunks[:1]) == 1
        assert store.kb_replace_corpus(version, chunks) == 3  # replaces, not appends

    def titles(rows) -> set[str]:
        return {r.title for r in rows}

    for query, topic in (("dividend payment", None), ("bond interest", None), ("dividend", "dividends"),
                         ("bond", "dividends"), ("zzzz", None)):  # fmt: skip
        got = pg.kb_search_fts(query, topic=topic, limit=5, corpus_version=version)
        want = mem.kb_search_fts(query, topic=topic, limit=5, corpus_version=version)
        assert titles(got) == titles(want), (query, topic)
    # No pinned version: the newest ingested corpus (this one) is used (KB-003).
    assert titles(pg.kb_search_fts("bond", topic=None, limit=5, corpus_version=None)) == {"What is a bond"}
    for vec, topic in ((_basis(0), None), (_basis(1), None), (_basis(1), "dividends")):
        got = pg.kb_search_vector(vec, topic=topic, limit=5, corpus_version=version)
        want = mem.kb_search_vector(vec, topic=topic, limit=5, corpus_version=version)
        assert [r.title for r in got] == [r.title for r in want]
        assert [round(r.score, 5) for r in got] == [round(r.score, 5) for r in want]  # unit vectors: cosine == dot
    top = pg.kb_search_vector(_basis(1), topic=None, limit=1, corpus_version=version)[0]
    assert (top.title, top.source, top.url, top.topic) == ("What is a bond", "finra", None, "fundamentals")


def test_web_chat_endpoint_answers_through_postgres(env, settings) -> None:
    """AC3: /chat for a seeded user stores a conversation and both messages in Postgres."""
    pg = env["pg"]
    a = env["a"]
    claude = FakeClaude([response(text_block("A dividend is a share of profits paid to shareholders."))])
    services = Services(settings=settings, storage=pg, assistant=Assistant(pg, claude, settings, now=lambda: NOW))
    client = TestClient(create_app(services))

    r = client.post(
        "/chat",
        json={"user_id": a, "message": "What is a dividend?"},
        headers={"X-Service-Secret": settings.chat_service_shared_secret},
    )

    assert r.status_code == 200, r.text
    assert "A dividend is a share of profits" in r.json()["reply"]
    assert r.json()["disclaimer"] == DISCLAIMER_SHORT
    local_day = TODAY  # NOW is 07:00 in Los Angeles, still 2026-09-16
    rows = _sql(
        env["conn"],
        "select c.channel, c.started_on, m.role, m.content, m.model, m.content_blocks ->> 'status' "
        "from public.conversations c join public.messages m on m.conversation_id = c.id "
        "where c.user_id = %s and c.channel = 'web' and c.started_on = %s order by m.created_at",
        (a, local_day),
    )
    assert [(ch, d, role) for ch, d, role, *_ in rows] == [("web", local_day, "user"), ("web", local_day, "assistant")]
    assert rows[0][3] == "What is a dividend?"
    assert rows[1][4] == "claude-opus-5" and rows[1][5] == "ok"
    assert r.json()["reply"] == rows[1][3]

    unknown = client.post(
        "/chat",
        json={"user_id": str(uuid.uuid4()), "message": "hi"},
        headers={"X-Service-Secret": settings.chat_service_shared_secret},
    )
    assert unknown.status_code == 404


@pytest.mark.skipif(not os.environ.get("CHAT_DATABASE_URL"), reason="CHAT_DATABASE_URL not set")
def test_chat_login_cannot_change_the_knowledge_base(env) -> None:
    import psycopg

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        env["pg"].kb_replace_corpus("pytest-denied", [])
