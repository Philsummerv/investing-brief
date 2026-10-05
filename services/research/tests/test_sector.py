"""Story 3.9: shared sector items once per SIC industry, the raw-data contract, and shared macro items (3.5 AC4)."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from research.agents.claude_client import LLMError, LLMResult
from research.agents.macro import run_macro
from research.agents.sector import FALLBACK_MODEL, run_sector
from research.db import InMemoryStorage
from research.models import (
    CommentaryItem,
    Fundamentals,
    Industry,
    Quote,
    RawTickerData,
)
from research.ops.budget import BudgetGate
from research.ops.usage import UsageRow, stage_from_tag
from tests.helpers import RUN_DATE, FakeLLM, make_settings

ET = ZoneInfo("America/New_York")
NOW = datetime(2026, 9, 16, 5, 0, tzinfo=ET)
SEMIS = Industry(sic_code="3674", sic_description="Semiconductors & Related Devices")
SOFTWARE = Industry(sic_code="7372", sic_description="Prepackaged Software")
SECTOR_URL = "https://www.reuters.com/business/chip-supply-update/"


def _raw(symbol: str, industry: Industry | None, kind: str = "stock") -> RawTickerData:
    return RawTickerData(symbol=symbol, name=symbol, type=kind, industry=industry)


def _answer(req, tag):
    if tag.endswith(":research"):
        return LLMResult(
            text="notes " + SECTOR_URL, stop_reason="end_turn", model="claude-opus-5", input_tokens=10,
            output_tokens=5, source_urls=[SECTOR_URL],
        )  # fmt: skip
    return {
        "items": [
            {"headline": "Chip supply eases", "summary": "s", "category": "sector", "published_at": "2031-01-01",
             "source_ids": [3], "importance": 4},
            {"headline": "Uncited rumor", "summary": "s", "category": "sector", "published_at": None,
             "source_ids": [9]},
        ],
        "sources": [
            {"id": 3, "title": "Chips", "url": SECTOR_URL, "publisher": "Reuters"},
            {"id": 9, "title": "Blog", "url": "https://rumors.example.com/chips", "publisher": "Blog"},
        ],
    }  # fmt: skip


async def test_one_call_pair_per_unique_industry_and_funds_skipped() -> None:
    storage = InMemoryStorage()
    raws = [
        _raw("NVDA", SEMIS),
        _raw("AMD", SEMIS),
        _raw("MSFT", SOFTWARE),
        _raw("VTI", None, "etf"),
        _raw("VFIAX", SEMIS, "mutual_fund"),
    ]
    llm = FakeLLM(_answer)

    out = await run_sector(storage, llm, make_settings(), RUN_DATE, raws)

    assert sorted(llm.tags()) == [
        "sector:3674:research",
        "sector:3674:structure",
        "sector:7372:research",
        "sector:7372:structure",
    ]
    assert stage_from_tag("sector:3674:research") == "sector"  # own usage stage (FR16, FR17)
    semis = out["3674"]
    assert [i.headline for i in semis.items] == ["Chip supply eases"]  # off-list source dropped
    assert semis.items[0].source_ids == [0] and [s.url for s in semis.sources] == [SECTOR_URL]
    assert semis.sic_description == "Semiconductors & Related Devices"
    assert semis.items[0].importance == 4  # industry-level rating; decides whether quiet tickers wake
    assert all(i.published_at is None for i in semis.items)  # dates are never model-written (QA L4)
    assert storage.get_sector_digests(RUN_DATE)["3674"].model == "claude-opus-5"

    # A rerun reuses stored digests and makes no calls.
    llm.calls.clear()
    await run_sector(storage, llm, make_settings(), RUN_DATE, raws)
    assert llm.calls == []


async def test_failure_leaves_an_empty_fallback_that_a_rerun_retries() -> None:
    storage = InMemoryStorage()
    llm = FakeLLM(lambda req, tag: LLMError("refused"))

    out = await run_sector(storage, llm, make_settings(), RUN_DATE, [_raw("NVDA", SEMIS)])

    assert out["3674"].items == []
    assert storage.get_sector_digests(RUN_DATE)["3674"].model == FALLBACK_MODEL
    llm.handler = _answer
    out = await run_sector(storage, llm, make_settings(), RUN_DATE, [_raw("NVDA", SEMIS)])
    assert out["3674"].items[0].headline == "Chip supply eases"


async def test_skipped_past_the_budget() -> None:
    storage = InMemoryStorage()
    storage.insert_llm_usage(UsageRow(usage_date=RUN_DATE, stage="analyze", model="m", cost_usd=Decimal("2")))  # type: ignore[arg-type]
    settings = make_settings(llm_daily_budget_usd=1.0)
    llm = FakeLLM(lambda req, tag: (_ for _ in ()).throw(AssertionError("no sector calls past the budget")))

    out = await run_sector(
        storage,
        llm,
        settings,
        RUN_DATE,
        [_raw("NVDA", SEMIS)],
        budget=BudgetGate(storage, settings, clock=lambda: NOW),
    )

    assert out == {} and storage.get_sector_digests(RUN_DATE) == {}


async def test_skipped_past_the_dispatch_cutoff() -> None:
    storage = InMemoryStorage()
    llm = FakeLLM(lambda req, tag: (_ for _ in ()).throw(AssertionError("no sector calls after cutoff")))
    out = await run_sector(
        storage, llm, make_settings(), RUN_DATE, [_raw("NVDA", SEMIS)],
        deadline=datetime(2026, 9, 16, 5, 45, tzinfo=ET), clock=lambda: datetime(2026, 9, 16, 5, 40, tzinfo=ET),
    )  # fmt: skip
    assert out == {}


class SlowLLM:
    async def complete(self, req, *, tag):
        await asyncio.sleep(5)
        raise AssertionError("should have been canceled")

    async def run_batch(self, reqs, *, tag, deadline=None):
        raise AssertionError("sector never batches")


async def test_sector_soft_deadline_cancels_and_leaves_an_empty_retryable_digest() -> None:
    """QA S1: past DEADLINE_SECTOR_ET the step stops, so analysts keep the rest of the analyze window."""
    storage = InMemoryStorage()
    deadline = datetime.now(UTC) + timedelta(seconds=0.3)

    out = await run_sector(
        storage, SlowLLM(), make_settings(), RUN_DATE, [_raw("NVDA", SEMIS)], deadline=deadline,
        dispatch_margin_minutes=0,
    )  # fmt: skip

    assert out["3674"].items == []
    assert storage.get_sector_digests(RUN_DATE)["3674"].model == FALLBACK_MODEL


async def test_macro_soft_deadline_falls_back_without_a_margin() -> None:
    """QA S1: macro is canceled at DEADLINE_MACRO_ET and uses the index-quote fallback."""
    storage = InMemoryStorage()
    deadline = datetime.now(UTC) + timedelta(seconds=0.3)

    digest = await run_macro(
        storage, SlowLLM(), make_settings(), RUN_DATE, market=IndexVendor(), deadline=deadline,
        dispatch_margin_minutes=0,
    )  # fmt: skip

    assert digest.headline == "Market overview" and digest.macro_items == []
    assert storage.get_market_digest(RUN_DATE).model == "fallback"


def test_raw_ticker_data_matches_the_contract_keys() -> None:
    """docs/CONTRACTS.md#raw-ticker-data, v0.5 fields included."""
    raw = RawTickerData(
        symbol="AAPL",
        quote=Quote(price=1, prev_close=1, change_pct=0, as_of=""),
        industry=Industry(sic_code="3571", sic_description="Electronic Computers"),
        fundamentals=Fundamentals(pe_ratio=1.0),
        commentary=[CommentaryItem(kind="analyst_rating", headline="h", source="Firm")],
    )
    data = raw.model_dump(mode="json")
    assert set(data) == {
        "symbol", "name", "type", "quote", "news", "filings", "earnings", "dividends",
        "industry", "fundamentals", "commentary", "technicals", "errors",
    }  # fmt: skip
    assert set(data["industry"]) == {"sic_code", "sic_description"}
    assert set(data["fundamentals"]) == {
        "pe_ratio", "eps_ttm", "revenue_ttm", "market_cap", "currency", "as_of", "source", "url",
        # PRD F27
        "high_52w", "low_52w", "beta", "dividend_yield_pct", "net_margin_pct", "revenue_growth_pct",
        "eps_growth_pct", "debt_to_equity", "forward_pe", "avg_volume_10d",
    }  # fmt: skip
    assert set(data["commentary"][0]) == {"kind", "headline", "summary", "source", "url", "published_at"}
    # Rows collected before v0.5 still parse.
    old = RawTickerData.model_validate({"symbol": "MSFT", "news": [], "errors": []})
    assert (
        old.industry is None and old.fundamentals is None and old.commentary == [] and old.technicals is None
    )


class IndexVendor:
    name = "fake"

    async def quote(self, symbol):
        return Quote(price=100.0, prev_close=100.0, change_pct=0.4, as_of="")


async def test_macro_stage_writes_cited_shared_macro_items() -> None:
    fed = "https://www.federalreserve.gov/newsevents/pressreleases/monetary20260916a.htm"

    def handler(req, tag):
        if tag == "macro:research":
            return LLMResult(
                text="notes", stop_reason="end_turn", model="claude-opus-5", input_tokens=1, output_tokens=1,
                source_urls=[fed],
            )  # fmt: skip
        return {
            "headline": "Fed day", "summary": "s", "calendar": [], "themes": [],
            "sources": [{"id": 0, "title": "Fed", "url": fed, "publisher": "Federal Reserve"}],
            "macro_items": [
                {"headline": "Fed holds rates", "summary": "s", "category": "macro", "published_at": "2031-01-01",
                 "source_ids": [0]},
                {"headline": "New tariff rule", "summary": "s", "category": "policy", "published_at": None,
                 "source_ids": [0]},
                {"headline": "Uncited", "summary": "s", "category": "macro", "published_at": None, "source_ids": [4]},
            ],
        }  # fmt: skip

    storage = InMemoryStorage()
    digest = await run_macro(storage, FakeLLM(handler), make_settings(), RUN_DATE, market=IndexVendor())

    assert [(i.headline, i.category) for i in digest.macro_items] == [
        ("Fed holds rates", "macro"),
        ("New tariff rule", "policy"),
    ]
    assert storage.get_market_digest(RUN_DATE).digest.macro_items == digest.macro_items
    assert all(i.published_at is None for i in digest.macro_items)  # never model-written (QA L4)
