"""SEC EDGAR: ticker -> CIK map, plus recent filings and the SIC industry from the submissions API."""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Collection, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

import httpx

from research.calendar_utils import MARKET_TZ
from research.collect.http import CollectorError, RateLimiter, get_json, get_text
from research.config import MATERIAL_FORMS, Settings
from research.models import Filing, FilingRef, Industry

# Story 8.2: a filing's main document is read whole; 10-Ks with inline XBRL are often 2-10 MB.
MAX_DOCUMENT_BYTES = 25_000_000

COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{document}"

FORM_DESCRIPTIONS = {
    "8-K": "Current report",
    "10-Q": "Quarterly report",
    "10-K": "Annual report",
    "4": "Insider transaction (Form 4)",
    "6-K": "Foreign issuer current report",
    "20-F": "Foreign issuer annual report",
    "DEF 14A": "Proxy statement",
}

EIGHT_K_ITEMS = {
    "1.01": "Entry into a material agreement",
    "1.02": "Termination of a material agreement",
    "1.05": "Material cybersecurity incident",
    "2.01": "Completion of acquisition or disposition",
    "2.02": "Results of operations",
    "2.05": "Exit or restructuring costs",
    "2.06": "Material impairments",
    "3.01": "Delisting notice",
    "4.02": "Non-reliance on prior financial statements",
    "5.02": "Officer or director change",
    "5.07": "Shareholder vote results",
    "7.01": "Regulation FD disclosure",
    "8.01": "Other events",
}


def normalize_cik(value: str | int) -> str:
    return str(int(str(value))).zfill(10)


def _normalize_ticker(symbol: str) -> str:
    return symbol.upper().replace(".", "-")


def _describe(form: str, items: str, primary_desc: str) -> str:
    base = form.removesuffix("/A")
    if base == "8-K" and items:
        codes = [code.strip() for code in items.split(",")]
        labels = [EIGHT_K_ITEMS[code] for code in codes if code in EIGHT_K_ITEMS]
        if labels:
            return "; ".join(labels)
    if base.startswith(("SC 13", "SCHEDULE 13")):
        return "Beneficial ownership report (5%+ holder)"
    return FORM_DESCRIPTIONS.get(base) or primary_desc or form


def _accepted_at(raw: str, filing_date: str) -> datetime:
    # The "Z" suffix is ignored and the wall-clock treated as US/Eastern. Whichever zone EDGAR really
    # means, this can only shift a filing later, so boundary filings are re-included, never dropped.
    if raw:
        try:
            naive = datetime.fromisoformat(raw.replace("Z", "")).replace(tzinfo=None)
            return naive.replace(tzinfo=MARKET_TZ)
        except ValueError:
            pass
    return datetime.fromisoformat(filing_date).replace(hour=23, minute=59, tzinfo=MARKET_TZ)


def filter_filings(
    submissions: dict[str, Any],
    since: datetime,
    forms: Collection[str] = MATERIAL_FORMS,
    limit: int = 20,
) -> list[Filing]:
    """Filings accepted after `since` (tz-aware), newest first."""
    recent = submissions.get("filings", {}).get("recent", {})
    cik = normalize_cik(submissions.get("cik", 0))
    n = len(recent.get("accessionNumber", []))

    def col(name: str, i: int) -> str:
        values = recent.get(name) or []
        return str(values[i]) if i < len(values) and values[i] is not None else ""

    out: list[tuple[datetime, Filing]] = []
    for i in range(n):
        form = col("form", i)
        if form not in forms:
            continue
        filing_date = col("filingDate", i)
        accepted = _accepted_at(col("acceptanceDateTime", i), filing_date)
        if accepted <= since:
            continue
        accession = col("accessionNumber", i)
        document = col("primaryDocument", i)
        url = (
            ARCHIVE_URL.format(cik=int(cik), accession=accession.replace("-", ""), document=document)
            if accession and document
            else f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}"
        )
        out.append(
            (
                accepted,
                Filing(
                    form=form,
                    filed_at=filing_date,
                    description=_describe(form, col("items", i), col("primaryDocDescription", i)),
                    url=url,
                ),
            )
        )
    out.sort(key=lambda pair: pair[0], reverse=True)
    return [f for _, f in out[:limit]]


def accession_from_url(url: str) -> str | None:
    """ "0000320193-26-000077" from an archive URL like .../edgar/data/320193/000032019326000077/aapl-20260627.htm."""
    match = re.search(r"/Archives/edgar/data/\d+/(\d{18})/", url)
    if not match:
        return None
    digits = match.group(1)
    return f"{digits[:10]}-{digits[10:12]}-{digits[12:]}"


def filing_index(submissions: dict[str, Any], forms: Collection[str]) -> list[FilingRef]:
    """Every filing of `forms` in the submissions' recent list (about the last 1,000 filings), newest first. Story 8.2
    uses it to find a new 10-K or 10-Q and the earlier filing it is compared with."""
    recent = submissions.get("filings", {}).get("recent", {})
    cik = int(normalize_cik(submissions.get("cik", 0)))
    n = len(recent.get("accessionNumber", []))

    def col(name: str, i: int) -> str:
        values = recent.get(name) or []
        return str(values[i]) if i < len(values) and values[i] is not None else ""

    out = []
    for i in range(n):
        form, accession, document = col("form", i), col("accessionNumber", i), col("primaryDocument", i)
        if form not in forms or not accession or not document:
            continue
        out.append(
            FilingRef(
                form=form,
                accession=accession,
                filed_at=col("filingDate", i),
                report_date=col("reportDate", i),
                url=ARCHIVE_URL.format(cik=cik, accession=accession.replace("-", ""), document=document),
            )
        )
    return sorted(out, key=lambda f: (f.filed_at, f.accession), reverse=True)


def _day(value: str) -> date | None:
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def prior_filing(index: Sequence[FilingRef], current: FilingRef) -> FilingRef | None:
    """docs/CONTRACTS.md#filing-changes: a 10-K is compared with the previous 10-K; a 10-Q with the 10-Q for the same
    quarter a year earlier (period end 330-400 days before), or the previous 10-Q when that one is missing. Amendments
    (/A) are never used. None when EDGAR lists no earlier filing of the form."""
    earlier = [
        f for f in index
        if f.form == current.form and f.accession != current.accession
        and (f.filed_at, f.accession) < (current.filed_at, current.accession)
    ]  # fmt: skip
    if not earlier:
        return None
    if current.form == "10-Q":
        period = _day(current.report_date)
        for f in earlier:
            prior_period = _day(f.report_date)
            if period and prior_period and 330 <= (period - prior_period).days <= 400:
                return f
    return earlier[0]  # newest first


def industry_from_submissions(submissions: dict[str, Any]) -> Industry | None:
    """SEC SIC code and description (free; never licensed GICS). None when EDGAR has no SIC (most ETFs, funds)."""
    code = str(submissions.get("sic") or "").strip()
    if not code:
        return None
    return Industry(sic_code=code, sic_description=str(submissions.get("sicDescription") or "").strip())


def sec_fixtures_dir(settings: Settings) -> Path | None:
    if settings.sec_fixtures_dir is None:
        return None
    from research.testing import require_test_seams_allowed

    require_test_seams_allowed("SEC_FIXTURES_DIR")
    return settings.sec_fixtures_dir


class EdgarClient:
    """With `fixtures_dir` (SEC_FIXTURES_DIR, a test seam) it reads company_tickers.json and CIK##########.json
    from that folder instead of calling SEC. A CIK with no file has no filings."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        user_agent: str,
        *,
        min_interval: float = 0.11,
        attempts: int = 3,
        fixtures_dir: Path | None = None,
    ):
        self._http = http
        self._fixtures_dir = fixtures_dir
        self._headers = {"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"}
        self._limiter = RateLimiter(min_interval)
        self._attempts = attempts
        self._ticker_map: dict[str, str] | None = None
        self._map_lock = asyncio.Lock()
        # One submissions fetch per CIK per run (the client lives for one run), shared by filings and industry.
        self._submissions: dict[str, asyncio.Task[Any]] = {}

    async def _get(self, url: str) -> Any:
        if self._fixtures_dir is not None:
            return self._fixture(url)
        return await get_json(
            self._http, url, headers=self._headers, attempts=self._attempts, limiter=self._limiter
        )

    def _fixture(self, url: str) -> Any:
        assert self._fixtures_dir is not None
        name = url.rsplit("/", 1)[-1]
        path = self._fixtures_dir / name
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
        if name.startswith("CIK"):
            return {"cik": name[3:-5], "filings": {"recent": {}}}
        raise CollectorError(f"SEC fixture {name} not found in {self._fixtures_dir}")

    async def ticker_map(self) -> dict[str, str]:
        async with self._map_lock:
            if self._ticker_map is None:
                data = await self._get(COMPANY_TICKERS_URL)
                rows = data.values() if isinstance(data, dict) else data
                self._ticker_map = {
                    _normalize_ticker(row["ticker"]): normalize_cik(row["cik_str"])
                    for row in rows
                    if row.get("ticker")
                }
            return self._ticker_map

    async def cik_for(self, symbol: str, known_cik: str | None = None) -> str | None:
        if known_cik:
            return normalize_cik(known_cik)
        return (await self.ticker_map()).get(_normalize_ticker(symbol))

    async def submissions(self, cik: str) -> dict[str, Any]:
        key = normalize_cik(cik)
        task = self._submissions.get(key)
        if task is None or (task.done() and (task.cancelled() or task.exception() is not None)):
            task = asyncio.ensure_future(self._get(SUBMISSIONS_URL.format(cik=key)))
            self._submissions[key] = task
        data = await asyncio.shield(task)
        if not isinstance(data, dict):
            raise CollectorError("unexpected submissions payload")
        return data

    async def recent_filings(
        self, cik: str, since: datetime, forms: Collection[str] = MATERIAL_FORMS
    ) -> list[Filing]:
        return filter_filings(await self.submissions(cik), since, forms)

    async def industry(self, cik: str) -> Industry | None:
        return industry_from_submissions(await self.submissions(cik))

    async def document(self, url: str) -> str:
        """A filing's main document (HTML or text), through the same User-Agent and rate limit (Story 8.2). The
        fixtures seam reads the file named like the URL's last segment."""
        if self._fixtures_dir is not None:
            path = self._fixtures_dir / url.rsplit("/", 1)[-1]
            if not path.is_file():
                raise CollectorError(f"SEC fixture {path.name} not found in {self._fixtures_dir}")
            return path.read_text(encoding="utf-8")
        return await get_text(
            self._http, url, max_bytes=MAX_DOCUMENT_BYTES, headers=self._headers, attempts=self._attempts,
            limiter=self._limiter,
        )  # fmt: skip
