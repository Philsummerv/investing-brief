"""Seed/refresh the `securities` table.

Sources:
  * Finnhub /stock/symbol?exchange=US (if FINNHUB_API_KEY is set) -> symbol, name, type
  * SEC company_tickers_exchange.json -> CIK + exchange (always; free)

Usage (from any venv with httpx + psycopg installed, e.g. services/research/.venv):
  python scripts/seed_securities.py            # upsert into DATABASE_URL
  python scripts/seed_securities.py --dry-run  # print counts only
"""

from __future__ import annotations

import argparse
import os
import sys

import httpx

SEC_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
FINNHUB_URL = "https://finnhub.io/api/v1/stock/symbol"
US_EXCHANGES = {"Nasdaq", "NYSE", "CBOE", "NYSE Arca", "NYSE American", "BATS"}

FINNHUB_TYPE_MAP = {
    "Common Stock": "stock",
    "ETP": "etf",
    "ADR": "adr",
    "REIT": "reit",
    "Open-End Fund": "mutual_fund",
    "Closed-End Fund": "other",
}


def fetch_sec(client: httpx.Client) -> dict[str, dict]:
    resp = client.get(SEC_URL, headers={"User-Agent": os.environ.get("SEC_USER_AGENT", "InvestingBrief/0.1 admin@example.com")})
    resp.raise_for_status()
    payload = resp.json()
    fields = payload["fields"]
    out: dict[str, dict] = {}
    for row in payload["data"]:
        rec = dict(zip(fields, row, strict=True))
        ticker = str(rec["ticker"]).upper().replace("-", ".")
        if rec.get("exchange") not in US_EXCHANGES:
            continue
        out[ticker] = {
            "symbol": ticker,
            "name": rec["name"],
            "type": "stock",
            "exchange": rec["exchange"],
            "cik": str(rec["cik"]).zfill(10),
        }
    return out


def fetch_finnhub(client: httpx.Client, api_key: str) -> dict[str, dict]:
    resp = client.get(FINNHUB_URL, params={"exchange": "US", "token": api_key}, timeout=60)
    resp.raise_for_status()
    out: dict[str, dict] = {}
    for rec in resp.json():
        symbol = str(rec.get("symbol", "")).upper()
        sec_type = FINNHUB_TYPE_MAP.get(rec.get("type", ""))
        if not symbol or sec_type is None:
            continue
        out[symbol] = {
            "symbol": symbol,
            "name": (rec.get("description") or symbol).title(),
            "type": sec_type,
            "exchange": rec.get("mic"),
            "cik": None,
        }
    return out


def merge(sec: dict[str, dict], finnhub: dict[str, dict]) -> list[dict]:
    merged = dict(finnhub)
    for symbol, rec in sec.items():
        if symbol in merged:
            merged[symbol]["cik"] = rec["cik"]
            merged[symbol]["exchange"] = rec["exchange"]
            merged[symbol]["name"] = rec["name"]  # SEC names are properly cased
        else:
            merged[symbol] = rec
    return sorted(merged.values(), key=lambda r: r["symbol"])


def upsert(rows: list[dict], database_url: str) -> None:
    import psycopg

    sql = """
        insert into public.securities (symbol, name, type, exchange, cik, active, updated_at)
        values (%(symbol)s, %(name)s, %(type)s, %(exchange)s, %(cik)s, true, now())
        on conflict (symbol) do update set
          name = excluded.name, type = excluded.type, exchange = excluded.exchange,
          cik = coalesce(excluded.cik, public.securities.cik), active = true, updated_at = now()
    """
    with psycopg.connect(database_url) as conn, conn.cursor() as cur:
        cur.executemany(sql, rows)
        conn.commit()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    with httpx.Client(timeout=30, follow_redirects=True) as client:
        sec = fetch_sec(client)
        api_key = os.environ.get("FINNHUB_API_KEY")
        finnhub = fetch_finnhub(client, api_key) if api_key else {}

    rows = merge(sec, finnhub)
    print(f"SEC: {len(sec)}  Finnhub: {len(finnhub)}  merged: {len(rows)}")
    if args.dry_run:
        return 0

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is not set", file=sys.stderr)
        return 1
    upsert(rows, database_url)
    print("upserted")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
