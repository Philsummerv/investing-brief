"""Storage protocol with a Postgres implementation (psycopg 3) and an in-memory one for tests/dry runs."""

from __future__ import annotations

import json
import logging
import threading
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol

from pydantic import ValidationError

from research.models import (
    BriefRecord,
    DeliveryRecord,
    FilingChangeSummary,
    Holding,
    MarketDigest,
    Profile,
    RawTickerData,
    SectorDigest,
    Security,
    TickerDigest,
    WatchlistEntry,
)
from research.ops.usage import UsageRow

BRIEF_UPDATABLE = frozenset(
    {"title", "markdown", "html", "sms_text", "items", "review_status", "review_notes", "status"}
)


log = logging.getLogger(__name__)

PipelineRunStatus = str  # running | succeeded | partial | failed | skipped


@dataclass
class PipelineRun:
    """One `pipeline_runs` row (docs/CONTRACTS.md#pipeline-runs)."""

    id: str
    run_date: date
    stage: str
    status: str = "running"
    trigger: str = "scheduler"
    execution_id: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    deadline_at: datetime | None = None
    deadline_missed: bool = False
    counts: dict[str, int] = field(default_factory=dict)
    error: str | None = None


@dataclass
class StoredDigest:
    digest: TickerDigest
    model: str | None = None


@dataclass
class StoredMarketDigest:
    digest: MarketDigest
    model: str | None = None


@dataclass
class StoredSectorDigest:
    digest: SectorDigest
    model: str | None = None


# docs/CONTRACTS.md#filing-changes. Only "ready" rows reach a brief; the others record why a filing has no summary,
# so it isn't tried again every day.
FILING_CHANGE_STATUSES = ("ready", "no_changes", "no_prior", "unparsed", "failed")


@dataclass
class StoredFilingChange:
    """One `filing_changes` row (Story 8.2)."""

    symbol: str
    form: str
    accession: str
    filed_at: date
    status: str
    id: str = ""
    prior_accession: str | None = None
    brief_date: date | None = None
    summary: FilingChangeSummary | None = None
    model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    error: str | None = None


class Storage(Protocol):
    def list_profiles(
        self, user_ids: Sequence[str] | None = None, *, onboarded_only: bool = True
    ) -> list[Profile]: ...
    def list_holdings(self, user_ids: Sequence[str]) -> list[Holding]: ...
    def list_watchlist(self, user_ids: Sequence[str]) -> list[WatchlistEntry]: ...
    def get_securities(self, symbols: Iterable[str]) -> dict[str, Security]: ...

    def upsert_raw_ticker_data(self, d: date, data: RawTickerData) -> None: ...
    def get_raw_ticker_data(
        self, d: date, symbols: Iterable[str] | None = None
    ) -> dict[str, RawTickerData]: ...
    def upsert_ticker_digest(
        self,
        d: date,
        digest: TickerDigest,
        *,
        model: str | None,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> None: ...
    def get_ticker_digests(
        self, d: date, symbols: Iterable[str] | None = None
    ) -> dict[str, StoredDigest]: ...
    def get_ticker_digest_history(
        self, symbols: Iterable[str], start: date, end: date
    ) -> dict[str, list[tuple[date, TickerDigest]]]: ...
    def upsert_market_digest(self, d: date, digest: MarketDigest, *, model: str | None) -> None: ...
    def get_market_digest(self, d: date) -> StoredMarketDigest | None: ...
    def upsert_sector_digest(self, d: date, digest: SectorDigest, *, model: str | None) -> None: ...
    def get_sector_digests(self, d: date) -> dict[str, StoredSectorDigest]: ...

    # docs/CONTRACTS.md#filing-changes (Story 8.2)
    def filing_change_keys(self, symbols: Iterable[str]) -> set[tuple[str, str]]: ...
    def upsert_filing_change(self, row: StoredFilingChange) -> str: ...
    def get_filing_changes(
        self, brief_date: date, symbols: Iterable[str]
    ) -> dict[str, list[StoredFilingChange]]: ...

    def upsert_brief(self, user_id: str, d: date, *, title: str, items: dict[str, Any]) -> BriefRecord: ...
    def get_brief(self, user_id: str, d: date) -> BriefRecord | None: ...
    def list_briefs(
        self,
        *,
        dates: Iterable[date] | None = None,
        user_ids: Iterable[str] | None = None,
        statuses: Iterable[str] | None = None,
        review_statuses: Iterable[str] | None = None,
    ) -> list[BriefRecord]: ...
    def update_brief(self, brief_id: str, **fields: Any) -> None: ...

    def insert_delivery(
        self,
        *,
        brief_id: str,
        user_id: str,
        channel: str,
        status: str,
        provider_id: str | None,
        error: str | None,
    ) -> DeliveryRecord: ...
    def list_deliveries(self, brief_id: str) -> list[DeliveryRecord]: ...
    def has_sent_email(self, user_id: str) -> bool: ...
    def sms_number_opted_out(self, phone_e164: str) -> bool: ...

    def acquire_lock(self, key: str) -> bool: ...
    def release_lock(self, key: str) -> None: ...

    def start_pipeline_run(
        self,
        *,
        run_date: date,
        stage: str,
        trigger: str,
        execution_id: str | None,
        deadline_at: datetime | None,
        started_at: datetime,
    ) -> str: ...
    def finish_pipeline_run(
        self,
        run_id: str,
        *,
        status: str,
        counts: dict[str, int],
        deadline_missed: bool,
        error: str | None,
        finished_at: datetime,
    ) -> None: ...
    def list_pipeline_runs(self, run_date: date) -> list[PipelineRun]: ...

    # docs/CONTRACTS.md#llm-usage
    def insert_llm_usage(self, row: UsageRow) -> None: ...
    def llm_spend_on(self, usage_date: date) -> Decimal: ...

    # docs/CONTRACTS.md#pipeline-runs: returns the new id, or None when (kind, dedupe_key) already exists.
    def insert_ops_alert(
        self, *, alert_date: date, kind: str, dedupe_key: str, detail: dict[str, Any]
    ) -> int | None: ...
    def mark_ops_alert_sent(self, alert_id: int, sent_at: datetime) -> None: ...


@dataclass
class OpsAlert:
    id: int
    alert_date: date
    kind: str
    dedupe_key: str
    detail: dict[str, Any]
    sent_at: datetime | None = None


def digest_history(rows: Iterable[dict[str, Any]]) -> dict[str, list[tuple[date, TickerDigest]]]:
    """`ticker_digests` rows (symbol, date, digest) by symbol. A row that no longer validates is skipped with a
    WARNING, so one bad row never costs the repeat filter the rest of its memory."""
    out: dict[str, list[tuple[date, TickerDigest]]] = {}
    for r in rows:
        try:
            digest = TickerDigest.model_validate(r["digest"])
        except (ValidationError, KeyError, TypeError) as exc:
            log.warning(
                "ticker_digests %s %s skipped for repeat memory: %s", r.get("symbol"), r.get("date"), exc
            )
            continue
        out.setdefault(r["symbol"], []).append((r["date"], digest))
    return out


def _check_brief_fields(fields: dict[str, Any]) -> None:
    unknown = set(fields) - BRIEF_UPDATABLE
    if unknown:
        raise ValueError(f"Cannot update brief fields: {sorted(unknown)}")


# ---------------------------------------------------------------------------
# In-memory
# ---------------------------------------------------------------------------
class InMemoryStorage:
    def __init__(self) -> None:
        self.profiles: dict[str, Profile] = {}
        self.securities: dict[str, Security] = {}
        self.holdings: list[Holding] = []
        self.watchlist: list[WatchlistEntry] = []
        self.raw: dict[tuple[str, date], RawTickerData] = {}
        self.digests: dict[tuple[str, date], StoredDigest] = {}
        self.market: dict[date, StoredMarketDigest] = {}
        self.sectors: dict[tuple[str, date], StoredSectorDigest] = {}
        self.filing_changes: dict[tuple[str, str], StoredFilingChange] = {}
        self.briefs: dict[str, BriefRecord] = {}
        self.deliveries: list[DeliveryRecord] = []
        self._locks: set[str] = set()
        self.pipeline_runs: list[PipelineRun] = []
        # Numbers whose latest SMS consent event (any account or none) is an opt-out (SMS-001).
        self.opted_out_numbers: set[str] = set()
        self.llm_usage: list[UsageRow] = []
        self.ops_alerts: dict[tuple[str, str], OpsAlert] = {}
        self._mutex = threading.Lock()

    @classmethod
    def from_fixture(cls, path: str | Path) -> InMemoryStorage:
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> InMemoryStorage:
        s = cls()
        for row in data.get("profiles", []):
            p = Profile.model_validate(row)
            s.profiles[p.user_id] = p
        for row in data.get("securities", []):
            sec = Security.model_validate(row)
            s.securities[sec.symbol] = sec
        s.holdings = [Holding.model_validate(r) for r in data.get("holdings", [])]
        s.watchlist = [WatchlistEntry.model_validate(r) for r in data.get("watchlist", [])]
        for row in data.get("raw_ticker_data", []):
            s.raw[(row["symbol"], date.fromisoformat(row["date"]))] = RawTickerData.model_validate(
                row["data"]
            )
        for row in data.get("ticker_digests", []):
            s.digests[(row["symbol"], date.fromisoformat(row["date"]))] = StoredDigest(
                TickerDigest.model_validate(row["digest"]), row.get("model")
            )
        for row in data.get("market_digests", []):
            s.market[date.fromisoformat(row["date"])] = StoredMarketDigest(
                MarketDigest.model_validate(row["digest"]), row.get("model")
            )
        for row in data.get("briefs", []):
            b = BriefRecord.model_validate(row)
            s.briefs[b.id] = b
        return s

    @classmethod
    def snapshot_from(cls, src: Storage, d: date, user_ids: Sequence[str] | None = None) -> InMemoryStorage:
        """Copy what one run date needs out of another store, so a dry run never writes to it."""
        s = cls()
        profiles = src.list_profiles(user_ids)
        s.profiles = {p.user_id: p for p in profiles}
        ids = list(s.profiles)
        s.holdings = src.list_holdings(ids) if ids else []
        s.watchlist = src.list_watchlist(ids) if ids else []
        symbols = {h.symbol for h in s.holdings} | {w.symbol for w in s.watchlist}
        s.securities = src.get_securities(symbols)
        s.raw = {(sym, d): raw for sym, raw in src.get_raw_ticker_data(d, symbols).items()}
        s.digests = {(sym, d): dg for sym, dg in src.get_ticker_digests(d, symbols).items()}
        market = src.get_market_digest(d)
        if market:
            s.market[d] = market
        s.sectors = {(sic, d): sd for sic, sd in src.get_sector_digests(d).items()}
        try:
            changes = src.get_filing_changes(d, symbols)
        except (
            Exception
        ) as exc:  # the table may not exist before its migration (Story 8.2); a dry run goes on
            log.warning("dry-run snapshot: filing changes not copied: %r", exc)
            changes = {}
        s.filing_changes = {(c.symbol, c.accession): c for rows in changes.values() for c in rows}
        return s

    def list_profiles(
        self, user_ids: Sequence[str] | None = None, *, onboarded_only: bool = True
    ) -> list[Profile]:
        out = [p for p in self.profiles.values() if user_ids is None or p.user_id in user_ids]
        return [p for p in out if p.onboarding_done or not onboarded_only]

    def list_holdings(self, user_ids: Sequence[str]) -> list[Holding]:
        return [h for h in self.holdings if h.user_id in user_ids]

    def list_watchlist(self, user_ids: Sequence[str]) -> list[WatchlistEntry]:
        return [w for w in self.watchlist if w.user_id in user_ids]

    def get_securities(self, symbols: Iterable[str]) -> dict[str, Security]:
        return {s: self.securities[s] for s in symbols if s in self.securities}

    def upsert_raw_ticker_data(self, d: date, data: RawTickerData) -> None:
        self.raw[(data.symbol, d)] = data

    def get_raw_ticker_data(self, d: date, symbols: Iterable[str] | None = None) -> dict[str, RawTickerData]:
        wanted = None if symbols is None else set(symbols)
        return {s: r for (s, rd), r in self.raw.items() if rd == d and (wanted is None or s in wanted)}

    def upsert_ticker_digest(
        self,
        d: date,
        digest: TickerDigest,
        *,
        model: str | None,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> None:
        self.digests[(digest.symbol, d)] = StoredDigest(digest, model)

    def get_ticker_digests(self, d: date, symbols: Iterable[str] | None = None) -> dict[str, StoredDigest]:
        wanted = None if symbols is None else set(symbols)
        return {s: g for (s, gd), g in self.digests.items() if gd == d and (wanted is None or s in wanted)}

    def get_ticker_digest_history(
        self, symbols: Iterable[str], start: date, end: date
    ) -> dict[str, list[tuple[date, TickerDigest]]]:
        """Digests dated `start` <= date < `end`, oldest first (the repeat filter's memory, Story 3.12)."""
        wanted = set(symbols)
        out: dict[str, list[tuple[date, TickerDigest]]] = {}
        for (s, gd), g in sorted(self.digests.items(), key=lambda kv: kv[0][1]):
            if s in wanted and start <= gd < end:
                out.setdefault(s, []).append((gd, g.digest))
        return out

    def upsert_market_digest(self, d: date, digest: MarketDigest, *, model: str | None) -> None:
        self.market[d] = StoredMarketDigest(digest, model)

    def get_market_digest(self, d: date) -> StoredMarketDigest | None:
        return self.market.get(d)

    def upsert_sector_digest(self, d: date, digest: SectorDigest, *, model: str | None) -> None:
        self.sectors[(digest.sic_code, d)] = StoredSectorDigest(digest, model)

    def get_sector_digests(self, d: date) -> dict[str, StoredSectorDigest]:
        return {sic: sd for (sic, sd_date), sd in self.sectors.items() if sd_date == d}

    def filing_change_keys(self, symbols: Iterable[str]) -> set[tuple[str, str]]:
        wanted = set(symbols)
        return {key for key in self.filing_changes if key[0] in wanted}

    def upsert_filing_change(self, row: StoredFilingChange) -> str:
        existing = self.filing_changes.get((row.symbol, row.accession))
        stored = replace(row, id=existing.id if existing else (row.id or str(uuid.uuid4())))
        self.filing_changes[(row.symbol, row.accession)] = stored
        return stored.id

    def get_filing_changes(
        self, brief_date: date, symbols: Iterable[str]
    ) -> dict[str, list[StoredFilingChange]]:
        wanted = set(symbols)
        out: dict[str, list[StoredFilingChange]] = {}
        for c in sorted(self.filing_changes.values(), key=lambda c: (c.filed_at, c.accession)):
            if c.symbol in wanted and c.brief_date == brief_date and c.status == "ready":
                out.setdefault(c.symbol, []).append(c)
        return out

    def upsert_brief(self, user_id: str, d: date, *, title: str, items: dict[str, Any]) -> BriefRecord:
        existing = self.get_brief(user_id, d)
        record = BriefRecord(
            id=existing.id if existing else str(uuid.uuid4()),
            user_id=user_id,
            date=d,
            title=title,
            items=items,
            created_at=existing.created_at if existing else datetime.now(UTC),
        )
        self.briefs[record.id] = record
        return record

    def get_brief(self, user_id: str, d: date) -> BriefRecord | None:
        return next((b for b in self.briefs.values() if b.user_id == user_id and b.date == d), None)

    def list_briefs(
        self,
        *,
        dates: Iterable[date] | None = None,
        user_ids: Iterable[str] | None = None,
        statuses: Iterable[str] | None = None,
        review_statuses: Iterable[str] | None = None,
    ) -> list[BriefRecord]:
        dates_s = None if dates is None else set(dates)
        users_s = None if user_ids is None else set(user_ids)
        statuses_s = None if statuses is None else set(statuses)
        reviews_s = None if review_statuses is None else set(review_statuses)
        return [
            b
            for b in self.briefs.values()
            if (dates_s is None or b.date in dates_s)
            and (users_s is None or b.user_id in users_s)
            and (statuses_s is None or b.status in statuses_s)
            and (reviews_s is None or b.review_status in reviews_s)
        ]

    def update_brief(self, brief_id: str, **fields: Any) -> None:
        _check_brief_fields(fields)
        self.briefs[brief_id] = self.briefs[brief_id].model_copy(update=fields)

    def insert_delivery(
        self,
        *,
        brief_id: str,
        user_id: str,
        channel: str,
        status: str,
        provider_id: str | None,
        error: str | None,
    ) -> DeliveryRecord:
        rec = DeliveryRecord(
            id=str(uuid.uuid4()),
            brief_id=brief_id,
            user_id=user_id,
            channel=channel,  # type: ignore[arg-type]
            status=status,  # type: ignore[arg-type]
            provider_id=provider_id,
            error=error,
            created_at=datetime.now(UTC),
        )
        self.deliveries.append(rec)
        return rec

    def list_deliveries(self, brief_id: str) -> list[DeliveryRecord]:
        return [d for d in self.deliveries if d.brief_id == brief_id]

    def has_sent_email(self, user_id: str) -> bool:
        return any(
            d.user_id == user_id and d.channel == "email" and d.status in ("sent", "delivered")
            for d in self.deliveries
        )

    def sms_number_opted_out(self, phone_e164: str) -> bool:
        return phone_e164 in self.opted_out_numbers

    def acquire_lock(self, key: str) -> bool:
        with self._mutex:
            if key in self._locks:
                return False
            self._locks.add(key)
            return True

    def release_lock(self, key: str) -> None:
        with self._mutex:
            self._locks.discard(key)

    def start_pipeline_run(
        self,
        *,
        run_date: date,
        stage: str,
        trigger: str,
        execution_id: str | None,
        deadline_at: datetime | None,
        started_at: datetime,
    ) -> str:
        run = PipelineRun(
            id=str(uuid.uuid4()),
            run_date=run_date,
            stage=stage,
            trigger=trigger,
            execution_id=execution_id,
            started_at=started_at,
            deadline_at=deadline_at,
        )
        self.pipeline_runs.append(run)
        return run.id

    def finish_pipeline_run(
        self,
        run_id: str,
        *,
        status: str,
        counts: dict[str, int],
        deadline_missed: bool,
        error: str | None,
        finished_at: datetime,
    ) -> None:
        run = next(r for r in self.pipeline_runs if r.id == run_id)
        run.status, run.counts, run.deadline_missed = status, dict(counts), deadline_missed
        run.error, run.finished_at = error, finished_at

    def list_pipeline_runs(self, run_date: date) -> list[PipelineRun]:
        return [r for r in self.pipeline_runs if r.run_date == run_date]

    def insert_llm_usage(self, row: UsageRow) -> None:
        self.llm_usage.append(row)

    def llm_spend_on(self, usage_date: date) -> Decimal:
        return sum((r.cost_usd for r in self.llm_usage if r.usage_date == usage_date), Decimal(0))

    def insert_ops_alert(
        self, *, alert_date: date, kind: str, dedupe_key: str, detail: dict[str, Any]
    ) -> int | None:
        with self._mutex:
            if (kind, dedupe_key) in self.ops_alerts:
                return None
            alert = OpsAlert(len(self.ops_alerts) + 1, alert_date, kind, dedupe_key, dict(detail))
            self.ops_alerts[(kind, dedupe_key)] = alert
            return alert.id

    def mark_ops_alert_sent(self, alert_id: int, sent_at: datetime) -> None:
        for alert in self.ops_alerts.values():
            if alert.id == alert_id:
                alert.sent_at = sent_at


# ---------------------------------------------------------------------------
# Postgres (service role connection; bypasses RLS)
# ---------------------------------------------------------------------------
class PostgresStorage:
    def __init__(self, database_url: str) -> None:
        import psycopg
        from psycopg.rows import dict_row

        self._conn = psycopg.connect(database_url, autocommit=True, row_factory=dict_row)

    def close(self) -> None:
        self._conn.close()

    def _all(self, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        with self._conn.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())

    def _exec(self, sql: str, params: Sequence[Any] = ()) -> None:
        with self._conn.cursor() as cur:
            cur.execute(sql, params)

    @staticmethod
    def _jsonb(value: Any) -> Any:
        from psycopg.types.json import Jsonb

        return Jsonb(value)

    def list_profiles(
        self, user_ids: Sequence[str] | None = None, *, onboarded_only: bool = True
    ) -> list[Profile]:
        sql = "select * from public.profiles where true"
        params: list[Any] = []
        if user_ids is not None:
            sql += " and user_id = any(%s::uuid[])"
            params.append(list(user_ids))
        if onboarded_only:
            sql += " and onboarding_done"
        return [Profile.model_validate(r) for r in self._all(sql, params)]

    def list_holdings(self, user_ids: Sequence[str]) -> list[Holding]:
        rows = self._all(
            "select user_id, symbol, shares::float8 as shares, weight_pct::float8 as weight_pct, account_type "
            "from public.holdings where user_id = any(%s::uuid[])",
            [list(user_ids)],
        )
        return [Holding.model_validate(r) for r in rows]

    def list_watchlist(self, user_ids: Sequence[str]) -> list[WatchlistEntry]:
        rows = self._all(
            "select user_id, symbol from public.watchlist where user_id = any(%s::uuid[])", [list(user_ids)]
        )
        return [WatchlistEntry.model_validate(r) for r in rows]

    def get_securities(self, symbols: Iterable[str]) -> dict[str, Security]:
        rows = self._all(
            "select symbol, name, type, exchange, cik from public.securities where symbol = any(%s)",
            [list(symbols)],
        )
        return {r["symbol"]: Security.model_validate(r) for r in rows}

    def upsert_raw_ticker_data(self, d: date, data: RawTickerData) -> None:
        self._exec(
            "insert into public.raw_ticker_data (symbol, date, data) values (%s, %s, %s) "
            "on conflict (symbol, date) do update set data = excluded.data, created_at = now()",
            [data.symbol, d, self._jsonb(data.model_dump(mode="json"))],
        )

    def get_raw_ticker_data(self, d: date, symbols: Iterable[str] | None = None) -> dict[str, RawTickerData]:
        sql, params = "select symbol, data from public.raw_ticker_data where date = %s", [d]
        if symbols is not None:
            sql += " and symbol = any(%s)"
            params.append(list(symbols))
        return {r["symbol"]: RawTickerData.model_validate(r["data"]) for r in self._all(sql, params)}

    def upsert_ticker_digest(
        self,
        d: date,
        digest: TickerDigest,
        *,
        model: str | None,
        input_tokens: int | None,
        output_tokens: int | None,
    ) -> None:
        self._exec(
            "insert into public.ticker_digests (symbol, date, digest, model, input_tokens, output_tokens) "
            "values (%s, %s, %s, %s, %s, %s) on conflict (symbol, date) do update set digest = excluded.digest, "
            "model = excluded.model, input_tokens = excluded.input_tokens, output_tokens = excluded.output_tokens, "
            "created_at = now()",
            [
                digest.symbol,
                d,
                self._jsonb(digest.model_dump(mode="json")),
                model,
                input_tokens,
                output_tokens,
            ],
        )

    def get_ticker_digests(self, d: date, symbols: Iterable[str] | None = None) -> dict[str, StoredDigest]:
        sql, params = "select symbol, digest, model from public.ticker_digests where date = %s", [d]
        if symbols is not None:
            sql += " and symbol = any(%s)"
            params.append(list(symbols))
        return {
            r["symbol"]: StoredDigest(TickerDigest.model_validate(r["digest"]), r["model"])
            for r in self._all(sql, params)
        }

    def get_ticker_digest_history(
        self, symbols: Iterable[str], start: date, end: date
    ) -> dict[str, list[tuple[date, TickerDigest]]]:
        """Digests dated `start` <= date < `end`, oldest first (the repeat filter's memory, Story 3.12)."""
        rows = self._all(
            "select symbol, date, digest from public.ticker_digests "
            "where symbol = any(%s) and date >= %s and date < %s order by date",
            [list(symbols), start, end],
        )
        return digest_history(rows)

    def upsert_market_digest(self, d: date, digest: MarketDigest, *, model: str | None) -> None:
        self._exec(
            "insert into public.market_digests (date, digest, model) values (%s, %s, %s) "
            "on conflict (date) do update set digest = excluded.digest, model = excluded.model, created_at = now()",
            [d, self._jsonb(digest.model_dump(mode="json")), model],
        )

    def get_market_digest(self, d: date) -> StoredMarketDigest | None:
        rows = self._all("select digest, model from public.market_digests where date = %s", [d])
        if not rows:
            return None
        return StoredMarketDigest(MarketDigest.model_validate(rows[0]["digest"]), rows[0]["model"])

    def upsert_sector_digest(self, d: date, digest: SectorDigest, *, model: str | None) -> None:
        self._exec(
            "insert into public.sector_digests (date, sic_code, digest, model) values (%s, %s, %s, %s) "
            "on conflict (date, sic_code) do update set digest = excluded.digest, model = excluded.model, "
            "created_at = now()",
            [d, digest.sic_code, self._jsonb(digest.model_dump(mode="json")), model],
        )

    def get_sector_digests(self, d: date) -> dict[str, StoredSectorDigest]:
        rows = self._all("select sic_code, digest, model from public.sector_digests where date = %s", [d])
        return {
            r["sic_code"]: StoredSectorDigest(SectorDigest.model_validate(r["digest"]), r["model"])
            for r in rows
        }

    def filing_change_keys(self, symbols: Iterable[str]) -> set[tuple[str, str]]:
        rows = self._all(
            "select symbol, accession from public.filing_changes where symbol = any(%s)", [list(symbols)]
        )
        return {(r["symbol"], r["accession"]) for r in rows}

    def upsert_filing_change(self, row: StoredFilingChange) -> str:
        rows = self._all(
            "insert into public.filing_changes (symbol, form, accession, prior_accession, filed_at, brief_date, "
            "status, summary, model, input_tokens, output_tokens, error) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "on conflict (symbol, accession) do update set form = excluded.form, "
            "prior_accession = excluded.prior_accession, filed_at = excluded.filed_at, "
            "brief_date = excluded.brief_date, status = excluded.status, summary = excluded.summary, "
            "model = excluded.model, input_tokens = excluded.input_tokens, output_tokens = excluded.output_tokens, "
            "error = excluded.error, created_at = now() returning id",
            [
                row.symbol, row.form, row.accession, row.prior_accession, row.filed_at, row.brief_date, row.status,
                self._jsonb(row.summary.model_dump(mode="json") if row.summary else {}), row.model,
                row.input_tokens, row.output_tokens, row.error,
            ],
        )  # fmt: skip
        return str(rows[0]["id"])

    def get_filing_changes(
        self, brief_date: date, symbols: Iterable[str]
    ) -> dict[str, list[StoredFilingChange]]:
        rows = self._all(
            "select id, symbol, form, accession, prior_accession, filed_at, brief_date, status, summary, model, "
            "input_tokens, output_tokens, error from public.filing_changes "
            "where brief_date = %s and status = 'ready' and symbol = any(%s) order by filed_at, accession",
            [brief_date, list(symbols)],
        )
        out: dict[str, list[StoredFilingChange]] = {}
        for r in rows:
            try:
                summary = FilingChangeSummary.model_validate(r["summary"])
            except ValidationError as exc:
                log.warning("filing_changes %s %s skipped: %s", r["symbol"], r["accession"], exc)
                continue
            out.setdefault(r["symbol"], []).append(
                StoredFilingChange(**{**r, "id": str(r["id"]), "summary": summary})
            )
        return out

    def upsert_brief(self, user_id: str, d: date, *, title: str, items: dict[str, Any]) -> BriefRecord:
        rows = self._all(
            "insert into public.briefs (user_id, date, title, items) values (%s, %s, %s, %s) "
            "on conflict (user_id, date) do update set title = excluded.title, items = excluded.items, "
            "markdown = null, html = null, sms_text = null, review_status = 'pending', review_notes = null, "
            "status = 'draft' returning *",
            [user_id, d, title, self._jsonb(items)],
        )
        return BriefRecord.model_validate(rows[0])

    def get_brief(self, user_id: str, d: date) -> BriefRecord | None:
        rows = self._all("select * from public.briefs where user_id = %s and date = %s", [user_id, d])
        return BriefRecord.model_validate(rows[0]) if rows else None

    def list_briefs(
        self,
        *,
        dates: Iterable[date] | None = None,
        user_ids: Iterable[str] | None = None,
        statuses: Iterable[str] | None = None,
        review_statuses: Iterable[str] | None = None,
    ) -> list[BriefRecord]:
        sql, params = "select * from public.briefs where true", []
        for column, values, cast in (
            ("date", dates, "::date[]"),
            ("user_id", user_ids, "::uuid[]"),
            ("status", statuses, "::text[]"),
            ("review_status", review_statuses, "::text[]"),
        ):
            if values is not None:
                sql += f" and {column} = any(%s{cast})"
                params.append(list(values))
        return [BriefRecord.model_validate(r) for r in self._all(sql, params)]

    def update_brief(self, brief_id: str, **fields: Any) -> None:
        _check_brief_fields(fields)
        if not fields:
            return
        assignments = ", ".join(f"{k} = %s" for k in fields)
        values = [
            self._jsonb(v) if k in ("items", "review_notes") and v is not None else v
            for k, v in fields.items()
        ]
        self._exec(f"update public.briefs set {assignments} where id = %s", [*values, brief_id])

    def insert_delivery(
        self,
        *,
        brief_id: str,
        user_id: str,
        channel: str,
        status: str,
        provider_id: str | None,
        error: str | None,
    ) -> DeliveryRecord:
        rows = self._all(
            "insert into public.deliveries (brief_id, user_id, channel, provider_id, status, error) "
            "values (%s, %s, %s, %s, %s, %s) returning *",
            [brief_id, user_id, channel, provider_id, status, error],
        )
        return DeliveryRecord.model_validate(rows[0])

    def list_deliveries(self, brief_id: str) -> list[DeliveryRecord]:
        return [
            DeliveryRecord.model_validate(r)
            for r in self._all(
                "select * from public.deliveries where brief_id = %s order by created_at", [brief_id]
            )
        ]

    def has_sent_email(self, user_id: str) -> bool:
        rows = self._all(
            "select exists(select 1 from public.deliveries where user_id = %s and channel = 'email' "
            "and status in ('sent', 'delivered')) as sent",
            [user_id],
        )
        return bool(rows[0]["sent"])

    def sms_number_opted_out(self, phone_e164: str) -> bool:
        """supabase/migrations/20260916030000_qa_fixes.sql: latest SMS consent event for the number is an opt-out."""
        rows = self._all("select public.sms_number_opted_out(%s) as opted_out", [phone_e164])
        return bool(rows[0]["opted_out"])

    def acquire_lock(self, key: str) -> bool:
        rows = self._all("select pg_try_advisory_lock(hashtext(%s)) as locked", [key])
        return bool(rows[0]["locked"])

    def release_lock(self, key: str) -> None:
        self._exec("select pg_advisory_unlock(hashtext(%s))", [key])

    def start_pipeline_run(
        self,
        *,
        run_date: date,
        stage: str,
        trigger: str,
        execution_id: str | None,
        deadline_at: datetime | None,
        started_at: datetime,
    ) -> str:
        rows = self._all(
            "insert into public.pipeline_runs (run_date, stage, status, trigger, execution_id, started_at, deadline_at) "
            "values (%s, %s, 'running', %s, %s, %s, %s) returning id",
            [run_date, stage, trigger, execution_id, started_at, deadline_at],
        )
        return str(rows[0]["id"])

    def finish_pipeline_run(
        self,
        run_id: str,
        *,
        status: str,
        counts: dict[str, int],
        deadline_missed: bool,
        error: str | None,
        finished_at: datetime,
    ) -> None:
        self._exec(
            "update public.pipeline_runs set status = %s, counts = %s, deadline_missed = %s, error = %s, "
            "finished_at = %s where id = %s",
            [status, self._jsonb(counts), deadline_missed, error, finished_at, run_id],
        )

    def list_pipeline_runs(self, run_date: date) -> list[PipelineRun]:
        rows = self._all(
            "select * from public.pipeline_runs where run_date = %s order by started_at", [run_date]
        )
        return [PipelineRun(**{**r, "id": str(r["id"]), "counts": r["counts"] or {}}) for r in rows]

    def insert_llm_usage(self, row: UsageRow) -> None:
        self._exec(
            "insert into public.llm_usage (usage_date, run_id, stage, model, symbol, user_id, batch, input_tokens, "
            "output_tokens, cache_read_tokens, cache_write_tokens, web_search_requests, cost_usd, outcome) "
            "values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                row.usage_date, row.run_id, row.stage, row.model, row.symbol, row.user_id, row.batch,
                row.input_tokens, row.output_tokens, row.cache_read_tokens, row.cache_write_tokens,
                row.web_search_requests, row.cost_usd, row.outcome,
            ],
        )  # fmt: skip

    def llm_spend_on(self, usage_date: date) -> Decimal:
        rows = self._all(
            "select coalesce(sum(cost_usd), 0) as spent from public.llm_usage where usage_date = %s",
            [usage_date],
        )
        return Decimal(rows[0]["spent"])

    def insert_ops_alert(
        self, *, alert_date: date, kind: str, dedupe_key: str, detail: dict[str, Any]
    ) -> int | None:
        rows = self._all(
            "insert into public.ops_alerts (alert_date, kind, dedupe_key, detail) values (%s, %s, %s, %s) "
            "on conflict (kind, dedupe_key) do nothing returning id",
            [alert_date, kind, dedupe_key, self._jsonb(detail)],
        )
        return int(rows[0]["id"]) if rows else None

    def mark_ops_alert_sent(self, alert_id: int, sent_at: datetime) -> None:
        self._exec("update public.ops_alerts set sent_at = %s where id = %s", [sent_at, alert_id])
