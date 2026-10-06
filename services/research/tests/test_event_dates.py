"""Story 4.13: event dates on news items. The model reads them from the source text; code checks and normalizes them,
and copies them into the brief."""

import pytest

from research.agents.claude_client import LLMResult
from research.agents.composer import context_for, finalize_brief
from research.agents.digest_utils import clean_event_date
from research.agents.macro import finalize_market_digest
from research.agents.sector import SectorNarrative, finalize_sector_digest
from research.agents.ticker_analyst import analyze, degraded_digest
from research.db import InMemoryStorage
from research.models import (
    ComposerOutput,
    EventDate,
    Filing,
    Industry,
    MarketDigest,
    MarketSection,
    NewsItem,
    RawTickerData,
    SectionItem,
    Sections,
    SharedItem,
    Source,
    TickerDigest,
)
from research.testing.fake_llm import FakeLLM as CannedLLM
from tests.helpers import (
    MARKET_URL,
    REUTERS_URL,
    RUN_DATE,
    FakeLLM,
    analyst_output,
    make_settings,
    profile,
    section_item,
    seeded_storage,
)

# RUN_DATE is 2026-09-16.
SEC_URL = "https://www.sec.gov/Archives/edgar/data/1/000001-26-000001.htm"


def ev(value: str, precision: str = "day", kind: str = "announced") -> EventDate:
    return EventDate(value=value, precision=precision, kind=kind)  # type: ignore[arg-type]


def as_dict(event: EventDate | None) -> dict | None:
    return event.model_dump() if event else None


@pytest.mark.parametrize(
    ("value", "precision", "kind", "expected"),
    [
        ("2026-09-14", "day", "announced", ("2026-09-14", "day")),
        ("2026-9-4", "day", "occurred", ("2026-09-04", "day")),  # padded
        ("2026-09-14T21:30:00Z", "day", "announced", ("2026-09-14", "day")),  # time dropped
        ("2026-09-16", "day", "announced", ("2026-09-16", "day")),  # the run date itself is fine
        ("2026-09", "month", "occurred", ("2026-09", "month")),
        ("2026-09-14", "month", "occurred", ("2026-09", "month")),  # the coarser precision wins
        ("2026-08", "quarter", "reported", ("2026-Q3", "quarter")),
        ("Q2 2026", "quarter", "reported", ("2026-Q2", "quarter")),
        ("2026q2", "quarter", "reported", ("2026-Q2", "quarter")),
        ("2026-Q3", "day", "reported", ("2026-Q3", "quarter")),  # a quarter can't be made a day
        ("2026-10-21", "day", "scheduled", ("2026-10-21", "day")),  # only scheduled events may be ahead
        ("2026-09", "month", "scheduled", ("2026-09", "month")),  # the current month hasn't ended
        ("2024-10-01", "day", "occurred", ("2024-10-01", "day")),  # just under two years old
    ],
)
def test_event_dates_are_normalized(value: str, precision: str, kind: str, expected: tuple[str, str]) -> None:
    out = clean_event_date(ev(value, precision, kind), RUN_DATE)
    assert out is not None and (out.value, out.precision, out.kind) == (*expected, kind)


@pytest.mark.parametrize(
    ("value", "precision", "kind"),
    [
        ("2026-09-17", "day", "announced"),  # tomorrow: not a past event
        ("2026-10", "month", "occurred"),  # next month
        ("2026-Q4", "quarter", "reported"),  # next quarter's results can't be out
        ("2026-09-15", "day", "scheduled"),  # a scheduled date that has passed
        ("2026-08", "month", "scheduled"),
        ("2029-01-01", "day", "scheduled"),  # more than two years ahead
        ("2024-09-01", "day", "announced"),  # more than two years old
        ("2026-13", "month", "occurred"),
        ("2026-02-30", "day", "occurred"),
        ("2026-Q5", "quarter", "reported"),
        ("September 2026", "month", "occurred"),  # prose, not a date we accept
        ("", "day", "announced"),
        ("yesterday", "day", "occurred"),
    ],
)
def test_bad_or_implausible_event_dates_are_dropped(value: str, precision: str, kind: str) -> None:
    assert clean_event_date(ev(value, precision, kind), RUN_DATE) is None


def test_no_event_date_stays_none() -> None:
    assert clean_event_date(None, RUN_DATE) is None


def _analyst_handler(output):
    def handler(req, tag):
        if tag.endswith(":research"):
            return LLMResult(
                text="notes", stop_reason="end_turn", model="claude-opus-5", input_tokens=10, output_tokens=5,
                source_urls=[REUTERS_URL],
            )  # fmt: skip
        return output

    return handler


async def test_analyst_event_dates_are_checked_by_code() -> None:
    raw = RawTickerData(
        symbol="AAPL", name="Apple Inc.",
        news=[NewsItem(headline="Apple shares rise", source="Reuters", url=REUTERS_URL,
                       published_at="2026-09-15T13:00:00+00:00")],
    )  # fmt: skip
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, raw)
    output = analyst_output(
        "AAPL",
        company=[
            section_item("Qubit milestone", 4, event_date={"value": "2026-9-4", "precision": "day",
                                                          "kind": "announced"}),
            section_item("Results date set", 3, event_date={"value": "2026-10-29", "precision": "day",
                                                           "kind": "scheduled"}),
            section_item("Future claim", 2, event_date={"value": "2026-12-01", "precision": "day",
                                                       "kind": "occurred"}),
            section_item("Undated", 1),
        ],
    )  # fmt: skip

    d = (await analyze(storage, FakeLLM(_analyst_handler(output)), make_settings(), RUN_DATE, ["AAPL"]))[
        "AAPL"
    ]

    dates = {i.headline: as_dict(i.event_date) for i in d.sections.company}
    assert dates == {
        "Qubit milestone": {"value": "2026-09-04", "precision": "day", "kind": "announced"},
        "Results date set": {"value": "2026-10-29", "precision": "day", "kind": "scheduled"},
        "Future claim": None,  # a past-tense event can't be in the future
        "Undated": None,
    }
    # published_at still comes from collected data only (Story 4.12).
    assert {i.published_at for i in d.sections.company} == {"2026-09-15T13:00:00+00:00"}


def test_limited_coverage_filings_are_dated_by_code_from_the_filing_date() -> None:
    raw = RawTickerData(
        symbol="INFQ", name="Example Quantum",
        filings=[
            Filing(form="8-K", filed_at="2026-09-14", description="Other events", url=SEC_URL),
            Filing(form="8-K", filed_at="", description="Undated", url=SEC_URL + "?b"),
        ],
    )  # fmt: skip
    digest, _tag = degraded_digest(raw, "INFQ", RUN_DATE, "error")
    assert [as_dict(i.event_date) for i in digest.sections.company] == [
        {"value": "2026-09-14", "precision": "day", "kind": "announced"},
        None,
    ]
    assert all(i.importance is None for i in digest.sections.company)  # unchanged: code never rates (D21)


def test_sector_items_keep_a_checked_event_date() -> None:
    url = "https://www.reuters.com/business/chip-supply-update/"
    narrative = SectorNarrative(
        items=[
            SharedItem(headline="Chip supply eases", summary="s", category="sector", source_ids=[0],
                       event_date=ev("2026-09", "month", "occurred")),
            SharedItem(headline="Rule takes effect", summary="s", category="sector", source_ids=[0],
                       event_date=ev("2027-01-01", "day", "occurred")),
        ],
        sources=[Source(id=0, title="Chips", url=url, publisher="Reuters")],
    )  # fmt: skip
    industry = Industry(sic_code="3674", sic_description="Semiconductors")
    out = finalize_sector_digest(industry, narrative, {url}, make_settings(), RUN_DATE)
    assert [as_dict(i.event_date) for i in out.items] == [
        {"value": "2026-09", "precision": "month", "kind": "occurred"},
        None,  # past tense but in the future: dropped
    ]


def test_macro_items_keep_a_checked_event_date() -> None:
    url = "https://apnews.com/article/fed-holds-rates"
    digest = MarketDigest(
        headline="h", summary="s", indices=[], calendar=[], themes=[],
        sources=[Source(id=0, title="Fed", url=url, publisher="AP")],
        macro_items=[
            SharedItem(headline="Fed holds", summary="s", category="macro", source_ids=[0],
                       event_date=ev("2026-09-16T18:00:00Z", "day", "announced")),
            SharedItem(headline="Next meeting", summary="s", category="macro", source_ids=[0],
                       event_date=ev("2026-10-28", "day", "scheduled")),
        ],
    )  # fmt: skip
    out = finalize_market_digest(digest, {url}, make_settings(), RUN_DATE)
    assert [as_dict(i.event_date) for i in out.macro_items] == [
        {"value": "2026-09-16", "precision": "day", "kind": "announced"},
        {"value": "2026-10-28", "precision": "day", "kind": "scheduled"},
    ]


def _digest() -> TickerDigest:
    def item(headline: str, importance: int, event_date: EventDate | None) -> SectionItem:
        return SectionItem(
            headline=headline, summary=f"{headline}.", importance=importance, category="news", source_ids=[0],
            published_at="2026-09-15T13:00:00+00:00", event_date=event_date,
        )  # fmt: skip

    return TickerDigest(
        symbol="AAPL", headline="AAPL news", materiality=4, price_context="", developments=[], upcoming=[],
        sources=[Source(id=0, title="Reuters", url=REUTERS_URL, publisher="Reuters")],
        sections=Sections(company=[item("Qubit milestone", 4, ev("2026-09-04")), item("Minor note", 2, None)]),
    )  # fmt: skip


def _composer_output(**overrides) -> ComposerOutput:
    data = {
        "title": "ignored", "intro": "Apple had news.",
        "market": MarketSection(summary="Futures were little changed.", source_urls=[MARKET_URL]),
        "email_teaser": "Something new today for AAPL.", "sms_text": "Apple had news.", "learning_note": None,
        "item_rewrites": [],
    }  # fmt: skip
    return ComposerOutput(**(data | overrides))


def test_event_dates_are_copied_into_the_brief_by_code_and_rewrites_cannot_touch_them() -> None:
    prof = profile()
    storage = seeded_storage(prof)
    storage.upsert_ticker_digest(RUN_DATE, _digest(), model="claude-opus-5", input_tokens=1, output_tokens=1)
    ctx = context_for(storage, prof, RUN_DATE, make_settings())
    rewrite = {
        "ref": "AAPL.company.0", "headline": "Apple reaches a qubit milestone", "summary": "Shorter.",
        "event_date": {"value": "2026-09-16", "precision": "day", "kind": "occurred"},  # ignored: not rewritable
    }  # fmt: skip
    brief = finalize_brief(_composer_output(item_rewrites=[rewrite]), ctx)

    aapl = next(h for h in brief.holdings if h.symbol == "AAPL")
    company = aapl.sections["company"]
    assert company[0].headline == "Apple reaches a qubit milestone"
    assert as_dict(company[0].event_date) == {"value": "2026-09-04", "precision": "day", "kind": "announced"}
    assert company[1].event_date is None
    top = next(i for i in brief.items if i.symbol == "AAPL")
    assert as_dict(top.event_date) == {"value": "2026-09-04", "precision": "day", "kind": "announced"}
    assert top.published_at == "2026-09-15T13:00:00+00:00"  # both dates travel together
    stored = brief.model_dump(mode="json")
    assert stored["items"][0]["event_date"]["value"] == "2026-09-04"  # JSON in briefs.items: no migration


async def test_fake_llm_dates_the_company_item_the_day_before_the_run() -> None:
    raw = RawTickerData(
        symbol="AAPL", name="Apple Inc.",
        news=[NewsItem(headline="h", source="Reuters", url="https://www.reuters.com/markets/companies/aapl-x/")],
    )  # fmt: skip
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, raw)
    d = (await analyze(storage, CannedLLM(), make_settings(), RUN_DATE, ["AAPL"]))["AAPL"]
    assert as_dict(d.sections.company[0].event_date) == {
        "value": "2026-09-15",
        "precision": "day",
        "kind": "announced",
    }
