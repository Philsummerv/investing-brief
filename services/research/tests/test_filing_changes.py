"""Story 8.2: what changed in filings (docs/CONTRACTS.md#filing-changes). Fixtures only; no network, no real model."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from research.agents.composer import context_for, finalize_brief
from research.agents.filing_changes import (
    brief_items,
    change_headline,
    check_output,
    covered_symbols,
    find_candidates,
    run_filing_changes,
)
from research.agents.reviewer import _evidence, precheck
from research.collect.edgar import accession_from_url, filing_index, prior_filing
from research.collect.filing_sections import (
    MAX_SECTION_CHARS,
    Section,
    compare_filings,
    diff_section,
    document_lines,
    split_sections,
)
from research.db import InMemoryStorage, StoredFilingChange
from research.models import (
    ComposerOutput,
    Filing,
    FilingChange,
    FilingChangeOutput,
    FilingRef,
    MarketSection,
    Profile,
    RawTickerData,
)
from research.ops.usage import stage_from_tag
from research.run import parse_args, run_pipeline
from tests.helpers import RUN_DATE, FakeLLM, load_fixture, make_settings, profile, seeded_storage

FILINGS = Path(__file__).parent / "fixtures" / "filings"
NEW_URL = "https://www.sec.gov/Archives/edgar/data/320193/000032019326000110/aapl-20260627.htm"
PRIOR_URL = "https://www.sec.gov/Archives/edgar/data/320193/000032019325000077/aapl-20250628.htm"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK0000320193.json"
FOUNDER = "founder@example.com"
OTHER_ID = "00000000-0000-0000-0000-000000000002"


def submissions() -> dict[str, Any]:
    """AAPL's recent filings: the new 10-Q, the latest earlier 10-Q, the same quarter a year earlier, a 10-K."""
    rows = [
        ("0000320193-26-000110", "2026-09-15", "10-Q", "aapl-20260627.htm", "2026-06-27"),
        ("0000320193-26-000101", "2026-09-15", "8-K", "aapl-20260915.htm", "2026-09-15"),
        ("0000320193-26-000050", "2026-05-02", "10-Q", "aapl-20260328.htm", "2026-03-28"),
        ("0000320193-25-000120", "2025-10-31", "10-K", "aapl-20250927.htm", "2025-09-27"),
        ("0000320193-25-000077", "2025-08-01", "10-Q", "aapl-20250628.htm", "2025-06-28"),
        ("0000320193-25-000070", "2025-08-05", "10-Q/A", "aapl-20250628a.htm", "2025-06-28"),
    ]
    keys = ["accessionNumber", "filingDate", "form", "primaryDocument", "reportDate"]
    return {"cik": "320193", "filings": {"recent": {k: [r[i] for r in rows] for i, k in enumerate(keys)}}}


def model_output(**overrides: Any) -> dict[str, Any]:
    out = {
        "overview": "Apple added a risk factor about export controls, removed one about pandemics, and updated its "
        "description of the Epic Games case.",
        "importance": 3,
        "changes": [
            {"section": "risk_factors", "kind": "added", "summary": "Added a risk factor about new export "
             "controls on advanced chips sold to or sourced from China.", "passage_ids": [1]},
            {"section": "risk_factors", "kind": "removed", "summary": "Removed the risk factor about pandemics.",
             "passage_ids": [2]},
            {"section": "risk_factors", "kind": "changed", "summary": "Now lists Vietnam among the countries "
             "where its outsourcing partners are.", "passage_ids": [0]},
            {"section": "legal_proceedings", "kind": "changed", "summary": "The Epic Games case now says the "
             "appeals court affirmed the injunction and Apple asked the Supreme Court to review it.",
             "passage_ids": [3]},
        ],
    }  # fmt: skip
    out.update(overrides)
    return out


PASS = {"passed": True, "violations": [], "summary": "Descriptive and supported."}


def verdict_fail(excerpt: str = "could weigh on the shares") -> dict[str, Any]:
    return {
        "passed": False,
        "violations": [{"rule": "prediction_as_fact", "field": "changes[0].summary", "excerpt": excerpt,
                        "explanation": "Predicts an effect on the stock."}],
        "summary": "One prediction.",
    }  # fmt: skip


def handler_for(*outputs: dict[str, Any], reviews: tuple[dict[str, Any], ...] = (PASS,)):
    """Drafts in order for the summary calls, verdicts in order for the review calls (QA S1)."""
    remaining, verdicts = list(outputs), list(reviews)

    def handle(req, tag: str) -> Any:
        assert tag.startswith("filings:AAPL:0000320193-26-000110")
        queue = verdicts if ":review" in tag else remaining
        return queue.pop(0) if len(queue) > 1 else queue[0]

    return handle


def filing_storage(*, founder_email: str = FOUNDER) -> InMemoryStorage:
    """The seeded founder (AAPL, MSFT) plus another reader holding AAPL and SPY; AAPL's new 10-Q was collected today."""
    storage = seeded_storage(profile(email=founder_email))
    other = profile(user_id=OTHER_ID, email="reader@example.com")
    storage.profiles[OTHER_ID] = other
    storage.holdings += [
        storage.holdings[0].model_copy(update={"user_id": OTHER_ID}),
        storage.holdings[0].model_copy(update={"user_id": OTHER_ID, "symbol": "SPY"}),
    ]
    raw = storage.get_raw_ticker_data(RUN_DATE, ["AAPL"])["AAPL"]
    storage.upsert_raw_ticker_data(
        RUN_DATE,
        raw.model_copy(update={"filings": [
            Filing(form="10-Q", filed_at="2026-09-15", description="Quarterly report", url=NEW_URL),
            Filing(form="8-K", filed_at="2026-09-15", url=NEW_URL.replace("26000110", "26000101")),
        ]}),
    )  # fmt: skip
    return storage


def mock_edgar() -> dict[str, respx.Route]:
    return {
        "tickers": respx.get("https://www.sec.gov/files/company_tickers.json").mock(
            return_value=httpx.Response(200, json=load_fixture("edgar_company_tickers.json"))
        ),
        "submissions": respx.get(SUBMISSIONS_URL).mock(return_value=httpx.Response(200, json=submissions())),
        "new": respx.get(NEW_URL).mock(
            return_value=httpx.Response(200, text=(FILINGS / "aapl-20260627.htm").read_text(encoding="utf-8"))
        ),
        "prior": respx.get(PRIOR_URL).mock(
            return_value=httpx.Response(200, text=(FILINGS / "aapl-20250628.htm").read_text(encoding="utf-8"))
        ),
    }


def preview_settings(**overrides: Any):
    return make_settings(
        filing_changes_founder_preview=True, admin_emails=f" {FOUNDER.upper()} , x@y.z", **overrides
    )


async def run(storage: InMemoryStorage, settings, llm: FakeLLM, **kwargs: Any):
    async with httpx.AsyncClient() as http:
        return await run_filing_changes(
            storage, llm, settings, RUN_DATE, storage.list_profiles(), http=http, **kwargs
        )


# ---------------------------------------------------------------------------
# EDGAR: accession numbers and the filing a new one is compared with
# ---------------------------------------------------------------------------
def test_accession_from_url() -> None:
    assert accession_from_url(NEW_URL) == "0000320193-26-000110"
    assert accession_from_url("https://www.sec.gov/cgi-bin/browse-edgar?CIK=1") is None


def test_prior_filing_rules() -> None:
    index = filing_index(submissions(), ("10-K", "10-Q"))
    assert [f.accession for f in index][:2] == ["0000320193-26-000110", "0000320193-26-000050"]
    assert all(f.form != "10-Q/A" for f in index)  # amendments are never compared
    new_q = index[0]
    # A 10-Q is compared with the same quarter a year earlier, not the latest 10-Q.
    assert prior_filing(index, new_q).accession == "0000320193-25-000077"
    assert prior_filing(index, new_q).url == PRIOR_URL
    # Without one a year earlier, the previous 10-Q.
    no_year_ago = [f for f in index if f.accession != "0000320193-25-000077"]
    assert prior_filing(no_year_ago, new_q).accession == "0000320193-26-000050"
    # A 10-K is compared with the previous 10-K; the oldest filing of a form has none.
    ten_k = FilingRef(form="10-K", accession="0000320193-26-000200", filed_at="2026-10-30", url="u")
    assert prior_filing([*index, ten_k], ten_k).accession == "0000320193-25-000120"
    assert prior_filing(index, index[-1]) is None


# ---------------------------------------------------------------------------
# Sections and changed passages (code, no model)
# ---------------------------------------------------------------------------
def test_document_lines_skip_hidden_xbrl_and_styles() -> None:
    lines = document_lines((FILINGS / "aapl-20260627.htm").read_text(encoding="utf-8"))
    assert not any("hidden fact" in line or "margin" in line for line in lines)
    assert "Item 1A. Risk Factors" in lines


def test_split_sections_prefers_the_body_over_the_table_of_contents() -> None:
    sections = split_sections(document_lines((FILINGS / "aapl-20260627.htm").read_text(encoding="utf-8")))
    assert list(sections) == ["mdna", "legal_proceedings", "risk_factors"]
    assert sections["mdna"].title.startswith("Item 2. Management")  # heading split over two lines
    assert any("export controls" in p for p in sections["risk_factors"].paragraphs)
    assert not any("repurchased" in p for p in sections["risk_factors"].paragraphs)  # Part II Item 2 ends it


def test_compare_filings_finds_added_removed_changed_and_skips_figure_updates() -> None:
    compared = compare_filings(
        (FILINGS / "aapl-20260627.htm").read_text(encoding="utf-8"),
        (FILINGS / "aapl-20250628.htm").read_text(encoding="utf-8"),
    )
    assert list(compared) == ["risk_factors", "legal_proceedings", "mdna"]
    risks = compared["risk_factors"]
    assert [(p.id, p.kind) for p in risks.passages] == [(0, "changed"), (1, "added"), (2, "removed")]
    assert "Vietnam" in risks.passages[0].new and "Vietnam" not in risks.passages[0].prior
    assert risks.figures_only_updates == 1  # the term-debt paragraph: only figures and dates changed
    assert [p.id for p in compared["legal_proceedings"].passages] == [3]
    mdna = compared["mdna"]
    assert [(p.kind, "Arizona" in p.new) for p in mdna.passages] == [("added", True)]
    assert mdna.figures_only_updates == 1  # "net sales increased 8%" vs "5%" is not a change to summarize


def test_section_found_in_only_one_filing_is_not_compared() -> None:
    new = "<html><body><p>Item 1A. Risk Factors</p><p>" + "A new risk about tariffs and our suppliers. " * 3
    new += (
        "</p><p>Item 3. Legal Proceedings</p><p>" + "We are party to ordinary course litigation matters. " * 2
    )
    prior = (
        "<html><body><p>Item 1A. Risk Factors</p><p>" + "An old risk about pandemics and our suppliers. " * 3
    )
    assert list(compare_filings(new, prior)) == ["risk_factors"]


def test_changed_passages_are_size_limited() -> None:
    long = [
        f"Paragraph {i} describes a distinct new risk about topic number {i} in detail. " * 20
        for i in range(40)
    ]
    diff = diff_section(
        Section("risk_factors", "Item 1A", long), Section("risk_factors", "Item 1A", ["x " * 9]), 0
    )
    assert diff.truncated
    assert sum(len(p.new) + len(p.prior) for p in diff.passages) <= MAX_SECTION_CHARS
    assert all(len(p.new) <= 1500 for p in diff.passages)


# ---------------------------------------------------------------------------
# The model's output is checked by code
# ---------------------------------------------------------------------------
def compared_fixture():
    return compare_filings(
        (FILINGS / "aapl-20260627.htm").read_text(encoding="utf-8"),
        (FILINGS / "aapl-20250628.htm").read_text(encoding="utf-8"),
    )


def test_check_output_accepts_a_descriptive_summary() -> None:
    assert check_output(FilingChangeOutput.model_validate(model_output()), compared_fixture()) == []


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"passage_ids": [99]}, "99 is not a passage id"),
        ({"passage_ids": [3]}, "3 is in legal_proceedings, not risk_factors"),
        ({"passage_ids": []}, "must cite at least one passage"),
        ({"summary": "Added an export-control risk, a red flag for the stock."}, "judges the change"),
        ({"summary": "A worrying new risk about export controls."}, "judges the change"),
        ({"summary": "Export controls are bad news for shareholders."}, "judges the change"),
        ({"summary": "You should sell before the export rules apply."}, "directive_language"),
    ],
)
def test_check_output_rejects(change: dict[str, Any], expected: str) -> None:
    out = model_output()
    out["changes"][0] |= change
    problems = check_output(FilingChangeOutput.model_validate(out), compared_fixture())
    assert any(expected in p for p in problems), problems


def test_check_output_allows_ordinary_verbs_that_look_like_judgments() -> None:
    out = model_output()
    out["changes"][0]["summary"] = (
        "Added a risk factor concerning export controls and promising no new detail."
    )
    assert check_output(FilingChangeOutput.model_validate(out), compared_fixture()) == []


def test_check_output_rejects_bad_importance_and_long_overview() -> None:
    problems = check_output(
        FilingChangeOutput.model_validate(model_output(importance=7, overview="x" * 301)), compared_fixture()
    )
    assert any("importance" in p for p in problems)
    assert any("overview is over" in p for p in problems)


def test_headline_is_built_by_code_from_the_counts() -> None:
    def ch(section: str, kind: str) -> FilingChange:
        return FilingChange(section=section, kind=kind, summary="s", cites=[])  # type: ignore[arg-type]

    changes = [ch("risk_factors", "added"), ch("risk_factors", "added"), ch("risk_factors", "removed"),
               ch("legal_proceedings", "changed"), ch("mdna", "added")]  # fmt: skip
    assert change_headline("10-Q", changes) == (
        "New 10-Q: 2 risk factors added, 1 removed; Legal Proceedings changed; MD&A changed"
    )
    assert change_headline("10-K", [ch("risk_factors", "changed")]) == "New 10-K: 1 risk factor changed"


# ---------------------------------------------------------------------------
# The stage: scope, EDGAR calls, the model call, storage
# ---------------------------------------------------------------------------
def test_founder_preview_covers_only_admin_holdings() -> None:
    storage = filing_storage()
    profiles = storage.list_profiles()
    assert covered_symbols(storage, preview_settings(), profiles) == ["AAPL", "MSFT"]
    assert covered_symbols(storage, make_settings(), profiles) == []
    everyone = make_settings(filing_changes_enabled=True)
    assert covered_symbols(storage, everyone, profiles) == ["AAPL", "MSFT", "SPY"]


def test_find_candidates_skips_funds_other_forms_and_done_filings() -> None:
    storage = filing_storage()
    storage.securities["SPY"] = storage.securities["AAPL"].model_copy(update={"symbol": "SPY", "type": "etf"})
    storage.upsert_raw_ticker_data(
        RUN_DATE - timedelta(days=2),
        RawTickerData(
            symbol="SPY", type="etf", filings=[Filing(form="10-Q", filed_at="2026-09-14", url=NEW_URL)]
        ),
    )
    settings = make_settings(filing_changes_enabled=True)
    found = find_candidates(storage, settings, RUN_DATE, ["AAPL", "MSFT", "SPY"])
    assert [(c.symbol, c.accession) for c in found] == [("AAPL", "0000320193-26-000110")]
    storage.upsert_filing_change(
        StoredFilingChange("AAPL", "10-Q", "0000320193-26-000110", date(2026, 9, 15), "failed")
    )
    assert find_candidates(storage, settings, RUN_DATE, ["AAPL"]) == []


@respx.mock
async def test_stage_stores_one_shared_cited_summary_and_records_its_cost() -> None:
    routes = mock_edgar()
    storage = filing_storage()
    llm = FakeLLM(handler_for(model_output()))
    report = await run(storage, preview_settings(), llm)

    assert report.counts == {"symbols": 2, "filings": 1, "ready": 1}
    assert (
        routes["submissions"].calls.last.request.headers["User-Agent"]
        == "InvestingBriefTests/0.1 tests@example.com"
    )
    assert routes["new"].call_count == 1 and routes["prior"].call_count == 1
    assert [t for t, _ in llm.calls] == [
        "filings:AAPL:0000320193-26-000110",
        "filings:AAPL:0000320193-26-000110:review1",  # QA S1: reviewed before it is stored
    ]
    review_tag, review = llm.calls[1]
    assert stage_from_tag(review_tag) == "filings"
    assert review.model == "claude-sonnet-5" and "Vietnam" in review.user and "<summary>" in review.user
    tag, req = llm.calls[0]
    assert stage_from_tag(tag) == "filings"  # its own stage in the usage ledger (AC4, NFR18)
    assert req.symbol == "AAPL" and req.model == "claude-sonnet-5"
    assert "Vietnam" in req.user and "net sales" not in req.user.lower()  # only changed passages are sent

    row = storage.filing_changes[("AAPL", "0000320193-26-000110")]
    assert row.status == "ready" and row.brief_date == date(2026, 9, 17)  # the next trading day (AC5)
    assert row.prior_accession == "0000320193-25-000077"
    s = row.summary
    assert s is not None
    assert s.headline == "New 10-Q: 1 risk factor added, 1 removed, 1 changed; Legal Proceedings changed"
    assert [c.section for c in s.changes] == ["risk_factors"] * 3 + ["legal_proceedings"]
    for change in s.changes:  # every change cites its section in both filings
        assert [(c.filing, c.url) for c in change.cites] == [("new", NEW_URL), ("prior", PRIOR_URL)]
    assert s.changes[-1].cites[0].section_title == "Item 1. Legal Proceedings"
    assert s.figures_only_updates == 2

    # Done once per filing: the next run makes no EDGAR or model call.
    again = await run(storage, preview_settings(), llm)
    assert again.counts == {"symbols": 2, "filings": 0}
    assert len(llm.calls) == 2 and routes["submissions"].call_count == 1


@respx.mock
async def test_rejected_output_is_retried_once_then_marked_failed() -> None:
    mock_edgar()
    bad = model_output(overview="A worrying set of changes.")
    storage = filing_storage()
    llm = FakeLLM(handler_for(bad, model_output()))
    assert (await run(storage, preview_settings(), llm)).counts["ready"] == 1
    assert [t for t, _ in llm.calls] == [
        "filings:AAPL:0000320193-26-000110",
        "filings:AAPL:0000320193-26-000110:retry",
        "filings:AAPL:0000320193-26-000110:review2",
    ]
    assert "judges the change" in llm.calls[1][1].user

    storage = filing_storage()
    llm = FakeLLM(handler_for(bad))
    assert (await run(storage, preview_settings(), llm)).counts["failed"] == 1
    row = storage.filing_changes[("AAPL", "0000320193-26-000110")]
    assert row.summary is None and "judges the change" in (row.error or "")


@respx.mock
async def test_edgar_failure_leaves_no_row_so_the_next_run_retries() -> None:
    respx.get(SUBMISSIONS_URL).mock(return_value=httpx.Response(404))
    storage = filing_storage()
    report = await run(storage, preview_settings(), FakeLLM(handler_for(model_output())))
    assert report.counts["errors"] == 1
    assert storage.filing_changes == {}


async def test_budget_and_deadline_defer_without_calls() -> None:
    storage = filing_storage()
    llm = FakeLLM(handler_for(model_output()))

    class Over:
        async def check(self) -> str:
            return "over"

    report = await run(storage, preview_settings(), llm, budget=Over())  # type: ignore[arg-type]
    assert report.counts["deferred"] == 1
    now = datetime(2026, 9, 16, 9, 40, tzinfo=UTC)
    report = await run(
        storage, preview_settings(), llm, deadline=now + timedelta(minutes=5), clock=lambda: now
    )
    assert report.counts["deferred"] == 1 and report.deadline_missed
    assert llm.calls == [] and storage.filing_changes == {}


async def test_pipeline_skips_the_stage_entirely_while_switched_off() -> None:
    storage = filing_storage()

    def boom(req, tag):
        raise AssertionError("no model call while switched off")

    args = parse_args(["--date", RUN_DATE.isoformat(), "--stage", "filings"])
    with respx.mock(assert_all_called=False) as router:
        assert await run_pipeline(args, make_settings(), storage, FakeLLM(boom)) == 0
        assert router.calls.call_count == 0
    assert storage.pipeline_runs == []  # not even a "skipped" row (the table check needs the migration)


@respx.mock
async def test_pipeline_runs_the_stage_with_the_founder_preview() -> None:
    mock_edgar()
    storage = filing_storage()
    args = parse_args(["--date", RUN_DATE.isoformat(), "--stage", "filings", "--ignore-deadlines"])
    assert await run_pipeline(args, preview_settings(), storage, FakeLLM(handler_for(model_output()))) == 0
    [stage_run] = storage.pipeline_runs
    assert (stage_run.stage, stage_run.status, stage_run.counts["ready"]) == ("filings", "succeeded", 1)


# ---------------------------------------------------------------------------
# The brief: one Company item on the next trading day, for readers the switch allows
# ---------------------------------------------------------------------------
NEXT_DAY = date(2026, 9, 17)


def stored_change(**overrides: Any) -> StoredFilingChange:
    from research.agents.filing_changes import build_summary

    compared = compared_fixture()
    filing = FilingRef(form="10-Q", accession="0000320193-26-000110", filed_at="2026-09-15", url=NEW_URL)
    prior = FilingRef(form="10-Q", accession="0000320193-25-000077", filed_at="2025-08-01", url=PRIOR_URL)
    summary = build_summary(
        "AAPL", filing, prior, FilingChangeOutput.model_validate(model_output()), compared
    )
    row = StoredFilingChange(
        symbol="AAPL", form="10-Q", accession=filing.accession, filed_at=date(2026, 9, 15), status="ready",
        id="9b2f0f7e-0000-4000-8000-000000000001", prior_accession=prior.accession, brief_date=NEXT_DAY,
        summary=summary,
    )  # fmt: skip
    for key, value in overrides.items():
        setattr(row, key, value)
    return row


def brief_storage() -> InMemoryStorage:
    """Founder and another reader both hold AAPL and MSFT on NEXT_DAY; both digests are quiet that day."""
    storage = filing_storage()
    for symbol in ("AAPL", "MSFT"):
        raw = storage.get_raw_ticker_data(RUN_DATE, [symbol])[symbol]
        storage.upsert_raw_ticker_data(NEXT_DAY, raw.model_copy(update={"filings": []}))
        quiet = storage.get_ticker_digests(RUN_DATE, ["MSFT"])["MSFT"].digest.model_copy(
            update={"symbol": symbol}
        )
        storage.upsert_ticker_digest(NEXT_DAY, quiet, model=None, input_tokens=None, output_tokens=None)
    storage.upsert_market_digest(NEXT_DAY, storage.get_market_digest(RUN_DATE).digest, model="m")
    storage.holdings = [h for h in storage.holdings if h.symbol != "SPY"] + [
        storage.holdings[1].model_copy(update={"user_id": OTHER_ID})
    ]
    storage.upsert_filing_change(stored_change())
    return storage


def reader(storage: InMemoryStorage, email: str) -> Profile:
    return next(p for p in storage.list_profiles() if p.email == email)


def test_brief_items_carry_both_filings_and_the_link() -> None:
    [item] = brief_items([stored_change(), stored_change(status="failed")], NEXT_DAY)
    assert item.headline.startswith("New 10-Q: 1 risk factor added")
    assert item.category == "filing" and item.importance == 3
    assert item.source_urls == [NEW_URL, PRIOR_URL]
    assert item.filing_change_id == "9b2f0f7e-0000-4000-8000-000000000001"
    assert item.event_date is not None and item.event_date.value == "2026-09-15"


def test_founder_brief_shows_the_filing_item_and_others_do_not() -> None:
    storage = brief_storage()
    settings = preview_settings()

    founder_ctx = context_for(storage, reader(storage, FOUNDER), NEXT_DAY, settings)
    assert founder_ctx is not None
    aapl = next(h for h in founder_ctx.holdings if h.symbol == "AAPL")
    assert aapl.coverage == "full" and aapl.materiality == 3  # a quiet day is no longer quiet
    assert [i.filing_change_id for i in aapl.sections["company"]] == ["9b2f0f7e-0000-4000-8000-000000000001"]
    assert "AAPL" not in founder_ctx.quiet
    assert [c.symbol for c in founder_ctx.featured][:1] == ["AAPL"]
    assert founder_ctx.featured[0].digest.headline.startswith("New 10-Q")
    assert founder_ctx.evidence_filing_changes[0]["filing"]["url"] == NEW_URL

    other_ctx = context_for(storage, reader(storage, "reader@example.com"), NEXT_DAY, settings)
    assert other_ctx is not None
    assert all(not h.sections["company"] for h in other_ctx.holdings)
    assert other_ctx.evidence_filing_changes == []

    # Switched on for everyone (after go-live): the other reader sees it too.
    on = make_settings(filing_changes_enabled=True)
    other_on = context_for(storage, reader(storage, "reader@example.com"), NEXT_DAY, on)
    assert other_on is not None and any(h.sections["company"] for h in other_on.holdings)


def test_filing_item_survives_compose_and_passes_the_precheck() -> None:
    storage = brief_storage()
    ctx = context_for(storage, reader(storage, FOUNDER), NEXT_DAY, preview_settings())
    assert ctx is not None
    output = ComposerOutput(
        title=ctx.title, intro="Apple filed its quarterly report.",
        market=MarketSection(summary="Futures were little changed.", source_urls=list(ctx.market_urls)),
        sms_text="Apple filed a 10-Q.", learning_note=None,
        item_rewrites=[{"ref": "AAPL.company.0", "headline": "Apple's new 10-Q changes its risk factors",
                        "summary": "Apple added an export-control risk factor and removed a pandemic one."}],
    )  # fmt: skip
    brief = finalize_brief(output, ctx)
    item = next(h for h in brief.holdings if h.symbol == "AAPL").sections["company"][0]
    assert item.headline == "Apple's new 10-Q changes its risk factors"  # wording may change ...
    assert item.filing_change_id and item.source_urls == [
        NEW_URL,
        PRIOR_URL,
    ]  # ... the link and sources may not
    assert precheck(brief, ctx) == []
    assert _evidence(ctx)["filing_changes"][0]["headline"].startswith("New 10-Q")


def test_settings_feature_visibility() -> None:
    s = preview_settings()
    assert s.feature_active("filing_changes")
    assert s.feature_visible_to("filing_changes", "Founder@Example.com")
    assert not s.feature_visible_to("filing_changes", "reader@example.com")
    assert not s.feature_visible_to("filing_changes", None)
    assert not make_settings().feature_active("filing_changes")
    assert make_settings(filing_changes_enabled=True).feature_visible_to("filing_changes", None)
