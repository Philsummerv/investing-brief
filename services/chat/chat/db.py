"""Storage for the chat service: a Protocol, a Postgres implementation, and an in-memory fake for tests.

The Python services connect with the service role (DATABASE_URL), so RLS does not apply here; every
query that touches user data is therefore explicitly scoped by user_id.
"""

from __future__ import annotations

import json
import re
import threading
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any, Literal, Protocol
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from chat.usage import UsageRow

# Chat channels. Email chat was removed by PRD F8 (brief emails are no-reply); old rows may still say "email".
Channel = Literal["web", "sms"]
Role = Literal["user", "assistant"]


@dataclass
class Profile:
    user_id: str
    email: str | None = None
    email_verified: bool = False
    phone_e164: str | None = None
    phone_verified: bool = False
    timezone: str = "America/New_York"
    questionnaire: dict[str, Any] = field(default_factory=dict)
    sms_opted_out: bool = False
    email_unsubscribed: bool = False
    display_name: str | None = None


@dataclass
class Holding:
    symbol: str
    name: str | None = None
    shares: float | None = None
    weight_pct: float | None = None
    account_type: str = "taxable"


@dataclass
class Brief:
    date: date
    title: str | None
    markdown: str | None
    sms_text: str | None
    items: Any
    # Defaults are the not-yet-reviewed state, so a Brief is never viewable by accident.
    status: str = "draft"
    review_status: str = "pending"
    release_action: str | None = None


def is_brief_viewable(brief: Brief) -> bool:
    """Same rule as the web app's isBriefViewable and the deliverer (CONTRACTS #brief-release):
    ready/delivered, and either passed review or flagged and explicitly released."""
    if brief.status not in ("ready", "delivered"):
        return False
    if brief.review_status in ("passed", "rewritten"):
        return True
    return brief.review_status == "flagged" and brief.release_action == "release"


@dataclass
class TickerDigest:
    symbol: str
    date: date
    digest: dict[str, Any]


@dataclass
class StoredMessage:
    role: Role
    content: str
    created_at: datetime


@dataclass
class KbChunk:
    id: str
    source: str
    title: str
    url: str | None
    topic: str | None
    content: str
    score: float = 0.0


@dataclass
class NewKbChunk:
    source: str
    title: str
    url: str | None
    topic: str | None
    content: str
    embedding: list[float] | None = None


def local_today(profile: Profile, now: datetime | None = None) -> date:
    """The user's local calendar date (CONTRACTS: dates are local to profiles.timezone)."""
    now = now or datetime.now(UTC)
    try:
        tz = ZoneInfo(profile.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        tz = ZoneInfo("America/New_York")
    return now.astimezone(tz).date()


class Storage(Protocol):
    def get_profile(self, user_id: str) -> Profile | None: ...
    def get_profile_by_phone(self, phone_e164: str, *, verified_only: bool = True) -> Profile | None: ...
    def get_profile_by_email(self, email: str, *, verified_only: bool = True) -> Profile | None: ...

    def get_holdings(self, user_id: str) -> list[Holding]: ...
    def get_watchlist(self, user_id: str) -> list[str]: ...
    def get_brief(self, user_id: str, day: date) -> Brief | None:
        """The user's brief for `day`, only if it passed the review gate (is_brief_viewable)."""
        ...

    def get_ticker_digest(self, symbol: str, on_or_before: date) -> TickerDigest | None: ...

    def get_or_create_conversation(self, user_id: str, channel: Channel, day: date) -> str: ...
    def recent_messages(self, conversation_id: str, limit: int) -> list[StoredMessage]: ...
    def count_messages(self, conversation_id: str, role: Role) -> int: ...
    def count_user_messages_on(self, user_id: str, day: date, *, channel: Channel | None = None) -> int: ...
    def append_message(
        self,
        conversation_id: str,
        user_id: str,
        role: Role,
        content: str,
        *,
        content_blocks: Any = None,
        model: str | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> None: ...

    def insert_consent(
        self,
        user_id: str | None,
        type: str,
        consent_text: str,
        version: str,
        *,
        ip: str | None = None,
        user_agent: str | None = None,
        channel_address: str | None = None,
    ) -> None: ...
    def set_sms_opted_out(self, user_id: str, opted_out: bool) -> None: ...
    def set_email_unsubscribed(self, user_id: str, unsubscribed: bool) -> None: ...

    def kb_search_fts(
        self, query: str, *, topic: str | None, limit: int, corpus_version: str | None
    ) -> list[KbChunk]: ...
    def kb_search_vector(
        self, embedding: Sequence[float], *, topic: str | None, limit: int, corpus_version: str | None
    ) -> list[KbChunk]: ...
    def kb_replace_corpus(self, corpus_version: str, chunks: Sequence[NewKbChunk]) -> int: ...

    # docs/CONTRACTS.md#llm-usage: one row per Claude call (Story 3.13).
    def insert_llm_usage(self, row: UsageRow) -> None: ...


# consents_subject_check (migration 20260916030000): a consent without a user is allowed only for an SMS
# STOP/START from a number with no profile (CONTRACTS C14, SMS-001), and it must name that number.
NO_ACCOUNT_CONSENT_TYPES = frozenset({"sms_opt_out", "sms_opt_in"})


def check_consent_subject(user_id: str | None, type: str, channel_address: str | None) -> None:
    if user_id is None and (type not in NO_ACCOUNT_CONSENT_TYPES or not channel_address):
        raise ValueError(f"a {type} consent without a user_id needs an SMS keyword type and a channel_address")


# ---------------------------------------------------------------------------
# Postgres
# ---------------------------------------------------------------------------

_PROFILE_COLS = (
    "user_id::text, email, email_verified, phone_e164, phone_verified, timezone, questionnaire, "
    "sms_opted_out, email_unsubscribed, display_name"
)


def _profile_from_row(row: Sequence[Any]) -> Profile:
    return Profile(
        user_id=row[0],
        email=row[1],
        email_verified=row[2],
        phone_e164=row[3],
        phone_verified=row[4],
        timezone=row[5],
        questionnaire=row[6] or {},
        sms_opted_out=row[7],
        email_unsubscribed=row[8],
        display_name=row[9],
    )


def _vector_literal(embedding: Sequence[float]) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in embedding) + "]"


class PostgresStorage:
    def __init__(self, database_url: str, *, min_size: int = 1, max_size: int = 10) -> None:
        from psycopg_pool import ConnectionPool

        self._pool = ConnectionPool(
            database_url,
            min_size=min_size,
            max_size=max_size,
            open=False,
            kwargs={"autocommit": True, "prepare_threshold": None},
        )
        self._opened = False
        self._lock = threading.Lock()

    def _conn(self):
        if not self._opened:
            with self._lock:
                if not self._opened:
                    self._pool.open(wait=False)
                    self._opened = True
        return self._pool.connection()

    def close(self) -> None:
        if self._opened:
            self._pool.close()
            self._opened = False

    def _one(self, sql: str, params: Sequence[Any] = ()) -> Any:
        with self._conn() as conn:
            return conn.execute(sql, params).fetchone()

    def _all(self, sql: str, params: Sequence[Any] = ()) -> list[Any]:
        with self._conn() as conn:
            return conn.execute(sql, params).fetchall()

    def _exec(self, sql: str, params: Sequence[Any] = ()) -> None:
        with self._conn() as conn:
            conn.execute(sql, params)

    # Profiles
    def get_profile(self, user_id: str) -> Profile | None:
        row = self._one(f"select {_PROFILE_COLS} from public.profiles where user_id = %s", (user_id,))
        return _profile_from_row(row) if row else None

    def get_profile_by_phone(self, phone_e164: str, *, verified_only: bool = True) -> Profile | None:
        row = self._one(
            f"select {_PROFILE_COLS} from public.profiles where phone_e164 = %s"
            + (" and phone_verified" if verified_only else ""),
            (phone_e164,),
        )
        return _profile_from_row(row) if row else None

    def get_profile_by_email(self, email: str, *, verified_only: bool = True) -> Profile | None:
        row = self._one(
            f"select {_PROFILE_COLS} from public.profiles where lower(email) = lower(%s)"
            + (" and email_verified" if verified_only else "")
            + " order by created_at limit 1",
            (email,),
        )
        return _profile_from_row(row) if row else None

    # Portfolio & research
    def get_holdings(self, user_id: str) -> list[Holding]:
        rows = self._all(
            """
            select h.symbol, s.name, h.shares::float8, h.weight_pct::float8, h.account_type
            from public.holdings h left join public.securities s on s.symbol = h.symbol
            where h.user_id = %s
            order by h.weight_pct desc nulls last, h.symbol
            """,
            (user_id,),
        )
        return [Holding(symbol=r[0], name=r[1], shares=r[2], weight_pct=r[3], account_type=r[4]) for r in rows]

    def get_watchlist(self, user_id: str) -> list[str]:
        rows = self._all("select symbol from public.watchlist where user_id = %s order by symbol", (user_id,))
        return [r[0] for r in rows]

    def get_brief(self, user_id: str, day: date) -> Brief | None:
        # The review gate is applied in SQL so flagged or unreviewed content never leaves the database.
        row = self._one(
            """
            select date, title, markdown, sms_text, items, status, review_status, release_action
            from public.briefs
            where user_id = %s and date = %s
              and status in ('ready', 'delivered')
              and (review_status in ('passed', 'rewritten')
                   or (review_status = 'flagged' and release_action = 'release'))
            """,
            (user_id, day),
        )
        return Brief(*row) if row else None

    def get_ticker_digest(self, symbol: str, on_or_before: date) -> TickerDigest | None:
        row = self._one(
            """
            select symbol, date, digest from public.ticker_digests
            where symbol = %s and date <= %s order by date desc limit 1
            """,
            (symbol, on_or_before),
        )
        return TickerDigest(symbol=row[0], date=row[1], digest=row[2]) if row else None

    # Conversations
    def get_or_create_conversation(self, user_id: str, channel: Channel, day: date) -> str:
        # The no-op update makes RETURNING yield the existing row on conflict.
        row = self._one(
            """
            insert into public.conversations (user_id, channel, started_on) values (%s, %s, %s)
            on conflict (user_id, channel, started_on) do update set channel = excluded.channel
            returning id::text
            """,
            (user_id, channel, day),
        )
        return row[0]

    def recent_messages(self, conversation_id: str, limit: int) -> list[StoredMessage]:
        rows = self._all(
            """
            select role, content, created_at from (
              select role, content, created_at from public.messages
              where conversation_id = %s order by created_at desc limit %s
            ) t order by created_at
            """,
            (conversation_id, limit),
        )
        return [StoredMessage(role=r[0], content=r[1], created_at=r[2]) for r in rows]

    def count_messages(self, conversation_id: str, role: Role) -> int:
        row = self._one(
            "select count(*) from public.messages where conversation_id = %s and role = %s", (conversation_id, role)
        )
        return int(row[0])

    def count_user_messages_on(self, user_id: str, day: date, *, channel: Channel | None = None) -> int:
        row = self._one(
            """
            select count(*) from public.messages m
            join public.conversations c on c.id = m.conversation_id
            where m.user_id = %s and m.role = 'user' and c.started_on = %s
              and (%s::text is null or c.channel = %s)
            """,
            (user_id, day, channel, channel),
        )
        return int(row[0])

    def append_message(
        self,
        conversation_id: str,
        user_id: str,
        role: Role,
        content: str,
        *,
        content_blocks: Any = None,
        model: str | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> None:
        self._exec(
            """
            insert into public.messages
              (conversation_id, user_id, role, content, content_blocks, model, input_tokens, output_tokens)
            values (%s, %s, %s, %s, %s::jsonb, %s, %s, %s)
            """,
            (
                conversation_id,
                user_id,
                role,
                content,
                json.dumps(content_blocks) if content_blocks is not None else None,
                model,
                input_tokens,
                output_tokens,
            ),
        )

    def insert_llm_usage(self, row: UsageRow) -> None:
        self._exec(
            "insert into public.llm_usage (usage_date, stage, model, user_id, batch, input_tokens, output_tokens, "
            "cache_read_tokens, cache_write_tokens, web_search_requests, cost_usd, outcome) "
            "values (%s, %s, %s, %s, false, %s, %s, %s, %s, %s, %s, %s)",
            (
                row.usage_date, row.stage, row.model, row.user_id, row.input_tokens, row.output_tokens,
                row.cache_read_tokens, row.cache_write_tokens, row.web_search_requests, row.cost_usd, row.outcome,
            ),
        )  # fmt: skip

    # Consents & opt-outs
    def insert_consent(
        self,
        user_id: str | None,
        type: str,
        consent_text: str,
        version: str,
        *,
        ip: str | None = None,
        user_agent: str | None = None,
        channel_address: str | None = None,
    ) -> None:
        check_consent_subject(user_id, type, channel_address)
        self._exec(
            """
            insert into public.consents (user_id, type, consent_text, version, ip, user_agent, channel_address)
            values (%s, %s, %s, %s, %s, %s, %s)
            """,
            (user_id, type, consent_text, version, ip, user_agent, channel_address),
        )

    def set_sms_opted_out(self, user_id: str, opted_out: bool) -> None:
        self._exec("update public.profiles set sms_opted_out = %s where user_id = %s", (opted_out, user_id))

    def set_email_unsubscribed(self, user_id: str, unsubscribed: bool) -> None:
        self._exec("update public.profiles set email_unsubscribed = %s where user_id = %s", (unsubscribed, user_id))

    # Knowledge base
    # KB-003: with no pinned version, use the most recently ingested one (not the text-sorted maximum).
    _VERSION_FILTER = (
        "corpus_version = coalesce(%s, (select corpus_version from public.kb_chunks "
        "group by corpus_version order by max(created_at) desc limit 1))"
    )

    def kb_search_fts(self, query: str, *, topic: str | None, limit: int, corpus_version: str | None) -> list[KbChunk]:
        # plainto_tsquery ANDs every term; OR them instead so partial matches still rank.
        rows = self._all(
            f"""
            with q as (
              select nullif(replace(plainto_tsquery('english', %s)::text, '&', '|'), '')::tsquery as tsq
            )
            select id::text, source, title, url, topic, content, ts_rank_cd(fts, q.tsq) as score
            from public.kb_chunks, q
            where q.tsq is not null and fts @@ q.tsq and {self._VERSION_FILTER}
              and (%s::text is null or topic = %s)
            order by score desc limit %s
            """,
            (query, corpus_version or None, topic, topic, limit),
        )
        return [KbChunk(*r[:6], score=float(r[6])) for r in rows]

    def kb_search_vector(
        self, embedding: Sequence[float], *, topic: str | None, limit: int, corpus_version: str | None
    ) -> list[KbChunk]:
        rows = self._all(
            f"""
            select id::text, source, title, url, topic, content, 1 - (embedding <=> %s::vector) as score
            from public.kb_chunks
            where embedding is not null and {self._VERSION_FILTER}
              and (%s::text is null or topic = %s)
            order by embedding <=> %s::vector limit %s
            """,
            (
                _vector_literal(embedding),
                corpus_version or None,
                topic,
                topic,
                _vector_literal(embedding),
                limit,
            ),
        )
        return [KbChunk(*r[:6], score=float(r[6])) for r in rows]

    def kb_replace_corpus(self, corpus_version: str, chunks: Sequence[NewKbChunk]) -> int:
        with self._conn() as conn, conn.transaction():
            conn.execute("delete from public.kb_chunks where corpus_version = %s", (corpus_version,))
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    insert into public.kb_chunks (corpus_version, source, title, url, topic, content, embedding)
                    values (%s, %s, %s, %s, %s, %s, %s::vector)
                    """,
                    [
                        (
                            corpus_version,
                            c.source,
                            c.title,
                            c.url,
                            c.topic,
                            c.content,
                            _vector_literal(c.embedding) if c.embedding else None,
                        )
                        for c in chunks
                    ],
                )
        return len(chunks)


# ---------------------------------------------------------------------------
# In-memory (tests / local experiments)
# ---------------------------------------------------------------------------


@dataclass
class _MemMessage:
    conversation_id: str
    user_id: str
    role: Role
    content: str
    created_at: datetime
    content_blocks: Any = None
    model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


class InMemoryStorage:
    def __init__(self) -> None:
        self.profiles: dict[str, Profile] = {}
        self.holdings: dict[str, list[Holding]] = {}
        self.watchlists: dict[str, list[str]] = {}
        self.briefs: dict[tuple[str, date], Brief] = {}
        self.digests: dict[tuple[str, date], dict[str, Any]] = {}
        self.conversations: dict[tuple[str, str, date], str] = {}
        self.messages: list[_MemMessage] = []
        self.consents: list[dict[str, Any]] = []
        self.kb: list[tuple[str, NewKbChunk]] = []
        self.kb_ingested_seq: dict[str, int] = {}  # stands in for max(created_at) per corpus_version
        self.llm_usage: list[UsageRow] = []
        self._lock = threading.Lock()

    def add_profile(self, profile: Profile) -> Profile:
        self.profiles[profile.user_id] = profile
        return profile

    def get_profile(self, user_id: str) -> Profile | None:
        return self.profiles.get(user_id)

    def get_profile_by_phone(self, phone_e164: str, *, verified_only: bool = True) -> Profile | None:
        for p in self.profiles.values():
            if p.phone_e164 == phone_e164 and (p.phone_verified or not verified_only):
                return p
        return None

    def get_profile_by_email(self, email: str, *, verified_only: bool = True) -> Profile | None:
        for p in self.profiles.values():
            if p.email and p.email.lower() == email.lower() and (p.email_verified or not verified_only):
                return p
        return None

    def get_holdings(self, user_id: str) -> list[Holding]:
        return list(self.holdings.get(user_id, []))

    def get_watchlist(self, user_id: str) -> list[str]:
        return list(self.watchlists.get(user_id, []))

    def get_brief(self, user_id: str, day: date) -> Brief | None:
        brief = self.briefs.get((user_id, day))
        return brief if brief is not None and is_brief_viewable(brief) else None

    def get_ticker_digest(self, symbol: str, on_or_before: date) -> TickerDigest | None:
        dates = [d for (s, d) in self.digests if s == symbol and d <= on_or_before]
        if not dates:
            return None
        d = max(dates)
        return TickerDigest(symbol=symbol, date=d, digest=self.digests[(symbol, d)])

    def get_or_create_conversation(self, user_id: str, channel: Channel, day: date) -> str:
        with self._lock:
            return self.conversations.setdefault((user_id, channel, day), str(uuid.uuid4()))

    def recent_messages(self, conversation_id: str, limit: int) -> list[StoredMessage]:
        msgs = [m for m in self.messages if m.conversation_id == conversation_id][-limit:]
        return [StoredMessage(role=m.role, content=m.content, created_at=m.created_at) for m in msgs]

    def count_messages(self, conversation_id: str, role: Role) -> int:
        return sum(1 for m in self.messages if m.conversation_id == conversation_id and m.role == role)

    def count_user_messages_on(self, user_id: str, day: date, *, channel: Channel | None = None) -> int:
        conv_ids = {
            cid
            for (uid, ch, d), cid in self.conversations.items()
            if uid == user_id and d == day and (channel is None or ch == channel)
        }
        return sum(1 for m in self.messages if m.conversation_id in conv_ids and m.role == "user")

    def append_message(
        self,
        conversation_id: str,
        user_id: str,
        role: Role,
        content: str,
        *,
        content_blocks: Any = None,
        model: str | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> None:
        with self._lock:
            self.messages.append(
                _MemMessage(
                    conversation_id,
                    user_id,
                    role,
                    content,
                    datetime.now(UTC),
                    content_blocks,
                    model,
                    input_tokens,
                    output_tokens,
                )
            )

    def insert_consent(
        self,
        user_id: str | None,
        type: str,
        consent_text: str,
        version: str,
        *,
        ip: str | None = None,
        user_agent: str | None = None,
        channel_address: str | None = None,
    ) -> None:
        check_consent_subject(user_id, type, channel_address)
        self.consents.append(
            {
                "user_id": user_id,
                "type": type,
                "consent_text": consent_text,
                "version": version,
                "ip": ip,
                "user_agent": user_agent,
                "channel_address": channel_address,
            }
        )

    def set_sms_opted_out(self, user_id: str, opted_out: bool) -> None:
        self.profiles[user_id].sms_opted_out = opted_out

    def set_email_unsubscribed(self, user_id: str, unsubscribed: bool) -> None:
        self.profiles[user_id].email_unsubscribed = unsubscribed

    def insert_llm_usage(self, row: UsageRow) -> None:
        with self._lock:
            self.llm_usage.append(row)

    def _kb_rows(self, topic: str | None, corpus_version: str | None) -> list[tuple[int, NewKbChunk]]:
        present = {v for v, _ in self.kb}
        version = corpus_version or max(present, key=lambda v: self.kb_ingested_seq.get(v, -1), default=None)
        return [(i, c) for i, (v, c) in enumerate(self.kb) if v == version and (topic is None or c.topic == topic)]

    def kb_search_fts(self, query: str, *, topic: str | None, limit: int, corpus_version: str | None) -> list[KbChunk]:
        terms = {t for t in _tokenize(query) if len(t) > 2}
        scored = []
        for i, c in self._kb_rows(topic, corpus_version):
            words = _tokenize(c.title + " " + c.content)
            score = sum(words.count(t) for t in terms)
            if score:
                scored.append(KbChunk(str(i), c.source, c.title, c.url, c.topic, c.content, float(score)))
        return sorted(scored, key=lambda k: -k.score)[:limit]

    def kb_search_vector(
        self, embedding: Sequence[float], *, topic: str | None, limit: int, corpus_version: str | None
    ) -> list[KbChunk]:
        scored = []
        for i, c in self._kb_rows(topic, corpus_version):
            if c.embedding:
                score = sum(a * b for a, b in zip(embedding, c.embedding, strict=False))
                scored.append(KbChunk(str(i), c.source, c.title, c.url, c.topic, c.content, score))
        return sorted(scored, key=lambda k: -k.score)[:limit]

    def kb_replace_corpus(self, corpus_version: str, chunks: Sequence[NewKbChunk]) -> int:
        self.kb = [(v, c) for v, c in self.kb if v != corpus_version] + [(corpus_version, c) for c in chunks]
        self.kb_ingested_seq[corpus_version] = max(self.kb_ingested_seq.values(), default=0) + 1
        return len(chunks)


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())
