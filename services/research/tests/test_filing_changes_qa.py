"""Story 8.2 QA fixes (docs/qa/gates/8.2-filing-changes.yml): S1 review before storing, S3 bounded diff, S4 sanity
checks, L1 unchanged dumps while off, L2 expired filings, L3 capped streaming download."""

from __future__ import annotations

import time
from datetime import timedelta
from typing import Any

import httpx
import pytest
import respx

from research.agents.claude_client import LLMResult
from research.agents.composer import context_for, finalize_brief
from research.agents.filing_changes import wording_problems
from research.agents.reviewer import _evidence
from research.collect.filing_sections import (
    MAX_PAIR_COMPARISONS,
    PAIR_TIME_BUDGET_SECONDS,
    Section,
    compare_filings,
    diff_section,
)
from research.collect.http import CollectorError, get_text
from research.models import BriefSectionItem, ComposerOutput, Filing, MarketSection, RawTickerData
from tests.helpers import RUN_DATE, FakeLLM, make_settings
from tests.test_filing_changes import (
    FILINGS,
    FOUNDER,
    NEW_URL,
    NEXT_DAY,
    PASS,
    brief_storage,
    filing_storage,
    handler_for,
    mock_edgar,
    model_output,
    preview_settings,
    reader,
    run,
    verdict_fail,
)

# ---------------------------------------------------------------------------
# S1: hedged predictions and verdicts are caught by code, and the reviewer sees every summary
# ---------------------------------------------------------------------------
QA_PHRASES = [
    "Added a risk factor about tariffs, which could weigh on the shares.",
    "The new disclosure may pressure margins next year.",
    "The added language suggests the stock may fall.",
    "Dropping the pandemic risk is a clear positive.",
    "The expanded litigation section is a cause for concern.",
    "The MD&A changes signal improving fundamentals.",
    "Consider reviewing your position after this filing.",
    "This is good news for shareholders.",
    "The removed risk factor is a red flag.",
    "Investors may find the new wording reassuring.",
]


@pytest.mark.parametrize("phrase", QA_PHRASES)
def test_qa_judging_and_hedged_phrases_are_caught_by_code(phrase: str) -> None:
    assert wording_problems(phrase, "changes[0].summary"), phrase


@pytest.mark.parametrize(
    "phrase",
    [
        "Added a risk factor concerning export controls on advanced chips sold to China.",
        "The Epic Games case now notes a negative ruling by the appeals court.",
        "Removed the risk factor about pandemics and public health issues.",
        "Now lists Vietnam among the countries where its outsourcing partners are.",
        "Added that the company repurchased shares during the quarter under its existing program.",
    ],
)
def test_descriptive_summaries_still_pass(phrase: str) -> None:
    assert wording_problems(phrase, "changes[0].summary") == []


@respx.mock
async def test_reviewer_rejection_gets_one_rewrite_then_passes() -> None:
    mock_edgar()
    storage = filing_storage()
    llm = FakeLLM(handler_for(model_output(), model_output(), reviews=(verdict_fail(), PASS)))
    assert (await run(storage, preview_settings(), llm)).counts["ready"] == 1
    tags = [t for t, _ in llm.calls]
    assert tags == [
        "filings:AAPL:0000320193-26-000110",
        "filings:AAPL:0000320193-26-000110:review1",
        "filings:AAPL:0000320193-26-000110:retry",
        "filings:AAPL:0000320193-26-000110:review2",
    ]
    assert "could weigh on the shares" in llm.calls[2][1].user  # the rewrite is told what the reviewer found


@respx.mock
async def test_reviewer_rejection_twice_drops_the_summary() -> None:
    mock_edgar()
    storage = filing_storage()
    llm = FakeLLM(handler_for(model_output(), reviews=(verdict_fail(),)))
    assert (await run(storage, preview_settings(), llm)).counts["failed"] == 1
    row = storage.filing_changes[("AAPL", "0000320193-26-000110")]
    assert row.status == "failed" and row.summary is None and "prediction_as_fact" in (row.error or "")


@respx.mock
async def test_unreadable_review_stores_nothing_so_it_is_tried_again() -> None:
    mock_edgar()
    storage = filing_storage()

    def handle(req, tag: str) -> Any:
        if ":review" in tag:
            return LLMResult(text="not json", stop_reason="end_turn", model="claude-sonnet-5")
        return model_output()

    assert (await run(storage, preview_settings(), FakeLLM(handle))).counts["errors"] == 1
    assert storage.filing_changes == {}


# ---------------------------------------------------------------------------
# S3: the paragraph diff always finishes by itself
# ---------------------------------------------------------------------------
def _paragraphs(n: int, topic: str) -> list[str]:
    words = [
        "company",
        "operations",
        "suppliers",
        "customers",
        "regulation",
        "markets",
        "products",
        "services",
        "results",
        "liquidity",
    ]
    return [
        " ".join(f"{topic}{i} {words[(i * 7 + j) % len(words)]}" for j in range(220))[:1500] for i in range(n)
    ]


def test_restructured_section_finishes_in_seconds() -> None:
    new = Section("risk_factors", "Item 1A", _paragraphs(150, "alpha"))
    prior = Section("risk_factors", "Item 1A", _paragraphs(150, "beta"))
    started = time.monotonic()
    diff_section(new, prior, 0)
    assert time.monotonic() - started < PAIR_TIME_BUDGET_SECONDS + 3


def test_pairing_stops_at_its_time_budget() -> None:
    ticks = iter(range(1000))
    clock = lambda: float(next(ticks))  # noqa: E731 - each call is one second later
    new = Section("risk_factors", "Item 1A", _paragraphs(20, "alpha"))
    prior = Section("risk_factors", "Item 1A", _paragraphs(20, "beta"))
    diff = diff_section(new, prior, 0, clock=clock)
    # About two "seconds" of comparisons, then one clock check per remaining paragraph: never 20 x 20 comparisons.
    assert next(ticks) <= PAIR_TIME_BUDGET_SECONDS + 1 + len(new.paragraphs) + 1
    assert sum(p.kind == "changed" for p in diff.passages) <= 2  # only what fit in the budget was paired
    assert MAX_PAIR_COMPARISONS <= 1500


# ---------------------------------------------------------------------------
# S4: odd layouts give no summary, not a wrong one
# ---------------------------------------------------------------------------
RISKS = "".join(
    f"<p>Risk number {i}: the company depends on factor {i}, which involves suppliers, customers and regulators in "
    f"several markets around the world.</p>"
    for i in range(12)
)


def _tenq(
    risk_html: str, legal: str = "The Company is party to ordinary course litigation matters and claims."
) -> str:
    return (
        "<html><body><p>PART II - OTHER INFORMATION</p><p>Item 1. Legal Proceedings</p>"
        f"<p>{legal}</p><p>Item 1A. Risk Factors</p>{risk_html}<p>Item 2. Unregistered Sales</p>"
        "<p>The Company repurchased shares of its common stock during the quarter.</p></body></html>"
    )


def test_section_that_now_refers_to_the_10k_is_left_out() -> None:
    new = _tenq(
        "<p>There have been no material changes to the risk factors disclosed in our 2025 Form 10-K.</p>"
    )
    compared = compare_filings(new, _tenq(RISKS))
    assert "risk_factors" not in compared
    assert "refers to another document" in compared.skipped["risk_factors"]
    assert "legal_proceedings" in compared  # the other sections are still compared


def test_section_that_changed_size_a_lot_is_left_out() -> None:
    few = "".join(
        f"<p>Risk number {i}: the company depends on factor {i}, which involves suppliers, customers and regulators "
        f"in several markets around the world.</p>"
        for i in range(2)
    )
    many = "".join(
        f"<p>Risk number {i}: the company depends on factor {i}, which involves suppliers, customers and regulators "
        f"in several markets around the world.</p>"
        for i in range(30)
    )
    compared = compare_filings(_tenq(few), _tenq(many))
    assert "more than 3x" in compared.skipped["risk_factors"]


def test_section_where_most_paragraphs_match_nothing_is_left_out() -> None:
    other = "".join(
        f"<p>Entirely different disclosure {i} about weather, shipping lanes, and currency moves across many "
        f"regions and seasons.</p>"
        for i in range(12)
    )
    compared = compare_filings(_tenq(other), _tenq(RISKS))
    assert "match nothing" in compared.skipped["risk_factors"]


def test_fixture_filings_pass_the_sanity_checks() -> None:
    compared = compare_filings(
        (FILINGS / "aapl-20260627.htm").read_text(encoding="utf-8"),
        (FILINGS / "aapl-20250628.htm").read_text(encoding="utf-8"),
    )
    assert compared.skipped == {} and list(compared) == ["risk_factors", "legal_proceedings", "mdna"]


# ---------------------------------------------------------------------------
# L1: nothing changes in briefs or prompts while the feature is off
# ---------------------------------------------------------------------------
def test_brief_items_omit_a_null_filing_change_id() -> None:
    item = BriefSectionItem(headline="h", summary="s", importance=3, category="news", source_urls=["u"])
    assert "filing_change_id" not in item.model_dump(mode="json")
    linked = item.model_copy(update={"filing_change_id": "9b2f0f7e-0000-4000-8000-000000000001"})
    assert linked.model_dump(mode="json")["filing_change_id"] == "9b2f0f7e-0000-4000-8000-000000000001"


def test_reviewer_evidence_has_no_filing_key_while_off() -> None:
    storage = brief_storage()
    off = context_for(storage, reader(storage, FOUNDER), NEXT_DAY, make_settings(admin_emails=FOUNDER))
    assert off is not None and "filing_changes" not in _evidence(off)
    brief = finalize_brief(
        ComposerOutput(title=off.title, intro="i", market=MarketSection(summary="m", source_urls=[]), sms_text="s",
                       learning_note=None),
        off,
    )  # fmt: skip
    assert "filing_change_id" not in brief.model_dump_json()


# ---------------------------------------------------------------------------
# L2: a filing that leaves the lookback window unprocessed is reported
# ---------------------------------------------------------------------------
async def test_filing_leaving_the_lookback_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    storage = filing_storage()
    old_day = RUN_DATE - timedelta(days=preview_settings().filing_changes_lookback_days)
    storage.upsert_raw_ticker_data(
        old_day,
        RawTickerData(symbol="AAPL", filings=[
            Filing(form="10-K", filed_at=old_day.isoformat(), url=NEW_URL.replace("26000110", "25000120")),
        ]),
    )  # fmt: skip
    storage.raw = {k: v for k, v in storage.raw.items() if k[1] != RUN_DATE}  # nothing new today
    report = await run(storage, preview_settings(), FakeLLM(handler_for(model_output())))
    assert report.counts["expired"] == 1
    assert "left the 5-day lookback" in caplog.text


# ---------------------------------------------------------------------------
# L3: the document download stops at the size cap
# ---------------------------------------------------------------------------
@respx.mock
async def test_get_text_streams_and_stops_at_the_cap() -> None:
    respx.get("https://www.sec.gov/big.htm").mock(return_value=httpx.Response(200, content=b"x" * 5000))
    respx.get("https://www.sec.gov/declared.htm").mock(
        return_value=httpx.Response(200, headers={"Content-Length": "999999"}, content=b"small")
    )
    respx.get("https://www.sec.gov/ok.htm").mock(return_value=httpx.Response(200, text="<p>fine</p>"))
    async with httpx.AsyncClient() as http:
        with pytest.raises(CollectorError, match="over 1000 bytes"):
            await get_text(http, "https://www.sec.gov/big.htm", max_bytes=1000, attempts=1)
        with pytest.raises(CollectorError, match="over 1000 bytes"):
            await get_text(http, "https://www.sec.gov/declared.htm", max_bytes=1000, attempts=1)
        assert await get_text(http, "https://www.sec.gov/ok.htm", max_bytes=1000, attempts=1) == "<p>fine</p>"
