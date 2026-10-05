import asyncio
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from research.agents import ticker_analyst
from research.agents.claude_client import LLMError, LLMResult
from research.agents.digest_utils import LIMITED_MODEL_TAG, UNAVAILABLE_MODEL_TAG
from research.agents.ticker_analyst import SharedContext, analyze, needs_llm
from research.db import InMemoryStorage
from research.models import (
    CommentaryItem,
    Dividend,
    Earnings,
    Filing,
    Fundamentals,
    Industry,
    MarketDigest,
    NewsItem,
    Quote,
    RawTickerData,
    Sections,
    SectorDigest,
    SharedItem,
    Source,
)
from research.policy import (
    COVERAGE_UNAVAILABLE_HEADLINE,
    IMPORTANCE_RUBRIC,
    LIMITED_COVERAGE_PREFIX,
    WHY_UNAVAILABLE_FILING,
)
from tests.helpers import REUTERS_URL, RUN_DATE, FakeLLM, analyst_output, make_settings, section_item

LIMITED_ERROR = f"{LIMITED_MODEL_TAG}:error"
LIMITED_DEADLINE = f"{LIMITED_MODEL_TAG}:deadline"
UNAVAILABLE_ERROR = f"{UNAVAILABLE_MODEL_TAG}:error"
QUOTE_FLAT = Quote(price=100.0, prev_close=99.5, change_pct=0.5, as_of="2026-09-15T20:00:00+00:00")
EARNINGS = Earnings(date="2026-10-29", eps_estimate=1.78, time="amc")


def _quiet() -> RawTickerData:
    return RawTickerData(symbol="MSFT", name="Microsoft", quote=QUOTE_FLAT, earnings=EARNINGS)


def _newsy() -> RawTickerData:
    return RawTickerData(
        symbol="AAPL",
        name="Apple Inc.",
        quote=Quote(price=231.5, prev_close=226.4, change_pct=2.25, as_of=""),
        news=[NewsItem(headline="Apple shares rise", source="Reuters", url=REUTERS_URL)],
        filings=[
            Filing(
                form="8-K",
                filed_at="2026-09-15",
                description="Results of operations",
                url="https://www.sec.gov/x.htm",
            )
        ],
        earnings=EARNINGS,
    )


def _with(**update) -> RawTickerData:
    return _quiet().model_copy(update=update)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (_quiet(), False),  # +0.5%, earnings 43 days out
        (_with(quote=None), False),
        (_with(quote=QUOTE_FLAT.model_copy(update={"change_pct": -0.99})), False),
        (_with(quote=QUOTE_FLAT.model_copy(update={"change_pct": 1.0})), True),  # |move| must be < 1.0
        (_with(quote=QUOTE_FLAT.model_copy(update={"change_pct": -2.4})), True),
        (_with(earnings=Earnings(date="2026-09-23", time="bmo")), True),  # 7 days out
        (_with(earnings=Earnings(date="2026-09-24", time="bmo")), False),  # 8 days out
        (_with(dividends=[Dividend(ex_date="2026-09-18", amount=0.83)]), True),
        (_with(dividends=[Dividend(ex_date="2026-09-01", amount=0.83)]), False),  # already past
        (_newsy(), True),
        (_with(filings=_newsy().filings), True),
        (_newsy().model_copy(update={"type": "mutual_fund"}), False),
    ],
)
def test_quiet_ticker_shortcut(raw: RawTickerData, expected: bool) -> None:
    assert needs_llm(raw, RUN_DATE, quiet_move_pct=1.0, event_window_days=7) is expected


async def test_quiet_symbol_skips_llm() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _quiet())
    llm = FakeLLM(lambda req, tag: (_ for _ in ()).throw(AssertionError("LLM must not be called")))

    out = await analyze(storage, llm, make_settings(), RUN_DATE, ["MSFT"])

    assert llm.calls == []
    assert out["MSFT"].materiality == 0
    assert out["MSFT"].upcoming[0].event == "Earnings report after the close"
    stored = storage.get_ticker_digests(RUN_DATE)["MSFT"]
    assert stored.model is None


async def test_research_then_structure_with_source_hygiene() -> None:
    def handler(req, tag):
        if tag.endswith(":research"):
            assert req.tools and req.tools[0]["type"] == "web_search_20260209"
            allowed = req.tools[0]["allowed_domains"]
            assert "sec.gov" in allowed and "reuters.com" not in allowed  # Reuters blocks the search crawler
            assert req.output_schema is None
            return LLMResult(
                text="PRICE: up 2.25% on iPhone reviews. Source: " + REUTERS_URL,
                stop_reason="end_turn",
                model="claude-opus-5",
                input_tokens=100,
                output_tokens=50,
                source_urls=[REUTERS_URL],
            )
        assert tag.endswith(":structure")
        assert req.tools is None and req.output_schema is not None
        assert REUTERS_URL in req.user
        return analyst_output(
            "AAPL",
            company=[
                section_item("Unsupported rumor", 4, source_ids=[5]),
                section_item("Positive reviews", 2, source_ids=[9, 5]),
            ],
        ) | {
            "headline": "Apple rises after iPhone reviews",
            "upcoming": [{"date": "2026-01-01", "event": "stale"}],
            "sources": [
                {"id": 5, "title": "Blog", "url": "https://rumors.example.com/aapl", "publisher": "Blog"},
                {"id": 9, "title": "Reuters", "url": REUTERS_URL, "publisher": "Reuters"},
            ],
        }

    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy())
    llm = FakeLLM(handler)

    out = await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"])

    d = out["AAPL"]
    assert llm.tags() == ["analyst:AAPL:research", "analyst:AAPL:structure"]
    assert d.symbol == "AAPL"
    assert [s.url for s in d.sources] == [REUTERS_URL]
    assert [s.id for s in d.sources] == [0]
    # The rumor cited only an off-list source, so it is dropped; materiality = highest remaining importance.
    assert [i.headline for i in d.sections.company] == ["Positive reviews"]
    assert d.sections.company[0].source_ids == [0]
    assert d.materiality == 2
    assert [dev.title for dev in d.developments] == ["Positive reviews"]
    assert [(u.date, u.event) for u in d.upcoming] == [("2026-10-29", "Earnings report after the close")]
    assert storage.get_ticker_digests(RUN_DATE)["AAPL"].model == "claude-opus-5"


# ---------------------------------------------------------------------------
# PRD v0.5 (F9): four sections and importance ratings (Stories 3.9, 3.10)
# ---------------------------------------------------------------------------
FIGURES = Fundamentals(pe_ratio=35.1, eps_ttm=6.59, market_cap=3.4e12, as_of="2026-09-16", source="finnhub")
SEMIS = Industry(sic_code="3674", sic_description="Semiconductors & Related Devices")
MACRO_URL = "https://apnews.com/article/fed-holds-rates"
SECTOR_URL = "https://www.reuters.com/business/chip-supply-update/"
COMMENTARY_URL = "https://www.marketwatch.com/story/analyst-view-apple"


def _four_section_output() -> dict:
    return analyst_output(
        "AAPL",
        company=[
            section_item("Apple expands buyback", 3),
            section_item("Apple files 8-K", 1, category="filing"),
        ],
        sector=[
            section_item(
                "Chip supply eases", 2, category="sector", source_ids=[1], link_to_company="Apple buys chips."
            )
        ],
        macro=[
            section_item(
                "Fed holds rates", 2, category="macro", source_ids=[2], link_to_company="Apple issues bonds."
            )
        ],
        commentary=[
            section_item(
                "MarketWatch summarizes analyst views",
                4,
                category="analyst",
                source_ids=[3],
                attribution="MarketWatch",
                link_to_company="should be cleared",
            )
        ],
    ) | {
        "sources": [
            {"id": 0, "title": "Reuters", "url": REUTERS_URL, "publisher": "Reuters"},
            {"id": 1, "title": "Chips", "url": SECTOR_URL, "publisher": "Reuters"},
            {"id": 2, "title": "Fed", "url": MACRO_URL, "publisher": "AP"},
            {"id": 3, "title": "Views", "url": COMMENTARY_URL, "publisher": "MarketWatch"},
        ]
    }


def _handler(structure_answers: list):
    answers = iter(structure_answers)

    def handler(req, tag):
        if tag.endswith(":research"):
            return LLMResult(
                text="notes", stop_reason="end_turn", model="claude-opus-5", input_tokens=10, output_tokens=5,
                source_urls=[REUTERS_URL],
            )  # fmt: skip
        return next(answers)

    return handler


def test_only_important_sector_items_wake_a_quiet_ticker() -> None:
    """Founder decision 2026-10-02: SECTOR_WAKE_MIN_IMPORTANCE (default 3)."""

    def ctx(importance, floor=3):
        item = {"headline": "h", "summary": "s", "category": "sector", "published_at": None,
                "importance": importance, "source_urls": [SECTOR_URL], "publishers": ["Reuters"]}  # fmt: skip
        return SharedContext(sector_items={"3674": [item]}, sector_wake_min_importance=floor)

    assert ctx(3).sector_codes == {"3674"}
    assert ctx(2).sector_codes == frozenset() and ctx(None).sector_codes == frozenset()
    assert ctx(2, floor=2).sector_codes == {"3674"}
    assert make_settings().sector_wake_min_importance == 3


async def test_low_rated_sector_item_still_reaches_a_ticker_researched_anyway() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy().model_copy(update={"industry": SEMIS}))
    storage.upsert_raw_ticker_data(
        RUN_DATE, _quiet().model_copy(update={"symbol": "QCOM", "industry": SEMIS})
    )
    low = _shared()
    low.sector_items["3674"][0]["importance"] = 2
    llm = FakeLLM(_handler([analyst_output("AAPL")]))

    await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL", "QCOM"], shared=low)

    assert llm.tags() == ["analyst:AAPL:research", "analyst:AAPL:structure"]  # QCOM stays quiet
    assert "Chip supply eases" in llm.calls[0][1].user  # AAPL still sees the item
    assert storage.get_ticker_digests(RUN_DATE)["QCOM"].model is None


def _shared() -> SharedContext:
    return SharedContext(
        macro_items=[
            {"headline": "Fed holds rates", "summary": "s", "category": "macro", "published_at": None,
             "source_urls": [MACRO_URL], "publishers": ["AP"]}
        ],
        sector_items={
            "3674": [
                {"headline": "Chip supply eases", "summary": "s", "category": "sector", "published_at": None,
                 "importance": 3, "source_urls": [SECTOR_URL], "publishers": ["Reuters"]}
            ]
        },
    )  # fmt: skip


async def test_normal_day_fills_all_four_sections() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(
        RUN_DATE, _newsy().model_copy(update={"industry": SEMIS, "fundamentals": FIGURES})
    )
    output = _four_section_output()
    output["sections"]["company"][0]["published_at"] = "2026-09-15T12:00:00Z"
    llm = FakeLLM(_handler([output]))
    settings = make_settings(commentary_section_enabled=True)

    d = (await analyze(storage, llm, settings, RUN_DATE, ["AAPL"], shared=_shared()))["AAPL"]

    research_prompt = llm.calls[0][1].user
    assert "Fed holds rates" in research_prompt and "Chip supply eases" in research_prompt
    assert [i.headline for i in d.sections.company] == [
        "Apple expands buyback",
        "Apple files 8-K",
    ]  # importance desc
    assert d.sections.sector[0].link_to_company == "Apple buys chips."
    assert d.sections.macro[0].link_to_company == "Apple issues bonds."
    assert d.sections.commentary[0].attribution == "MarketWatch"
    assert d.sections.commentary[0].link_to_company == ""  # "" outside macro and sector
    # Shared-item URLs count as known sources even though research didn't visit them.
    assert {s.url for s in d.sources} == {REUTERS_URL, SECTOR_URL, MACRO_URL, COMMENTARY_URL}
    assert d.materiality == 4  # highest importance across all four sections
    # Deprecated developments: derived by code, highest importance first.
    assert [dev.title for dev in d.developments][:2] == [
        "MarketWatch summarizes analyst views",
        "Apple expands buyback",
    ]
    assert d.developments[0].category == "analyst"
    # Key figures and industry are copied from raw data, never written by the model.
    assert d.fundamentals == FIGURES and d.industry == SEMIS


async def test_only_company_news_leaves_other_sections_empty() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy())
    llm = FakeLLM(_handler([analyst_output("AAPL", importance=5)]))

    d = (await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"]))["AAPL"]

    assert len(d.sections.company) == 1
    assert d.sections.sector == d.sections.macro == d.sections.commentary == []
    assert d.materiality == 5


async def test_quiet_ticker_has_four_empty_sections_and_key_figures() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _quiet().model_copy(update={"fundamentals": FIGURES}))
    llm = FakeLLM(lambda req, tag: (_ for _ in ()).throw(AssertionError("LLM must not be called")))

    d = (await analyze(storage, llm, make_settings(), RUN_DATE, ["MSFT"]))["MSFT"]

    assert d.materiality == 0 and d.sections == Sections()
    assert d.fundamentals == FIGURES


@pytest.mark.parametrize(
    ("bad", "problem"),
    [
        (section_item("Fed holds rates", 2, category="macro", link_to_company=""), "link_to_company"),
        (section_item("Out of range", 6), "importance must be an integer from 1 to 5"),
        (section_item("Zero", 0), "importance must be an integer from 1 to 5"),
        (section_item("Missing rating", None), "importance must be an integer from 1 to 5"),
        (section_item("Unattributed view", 3, category="analyst"), "attribution"),
        (section_item("Uncited", 3, source_ids=[]), "source_ids"),
    ],
)
async def test_invalid_items_get_one_retry_then_degrade(bad: dict, problem: str) -> None:
    key = {"macro": "macro", "analyst": "commentary"}.get(bad["category"], "company")
    invalid = analyst_output("AAPL", **{key: [bad]})
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy())
    llm = FakeLLM(_handler([invalid, invalid]))
    settings = make_settings(commentary_section_enabled=True)  # so the commentary rule is checked

    d = (await analyze(storage, llm, settings, RUN_DATE, ["AAPL"]))["AAPL"]

    assert llm.tags() == ["analyst:AAPL:research", "analyst:AAPL:structure", "analyst:AAPL:structure-retry"]
    assert problem in llm.calls[2][1].user  # the retry lists the problems
    assert storage.get_ticker_digests(RUN_DATE)["AAPL"].model == LIMITED_ERROR
    assert d.headline.startswith(LIMITED_COVERAGE_PREFIX)


async def test_retry_that_fixes_the_output_is_accepted() -> None:
    bad = analyst_output("AAPL", macro=[section_item("Fed holds rates", 2, category="macro")])
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy())
    llm = FakeLLM(_handler([bad, analyst_output("AAPL", importance=4)]))

    d = (await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"]))["AAPL"]

    assert storage.get_ticker_digests(RUN_DATE)["AAPL"].model == "claude-opus-5"
    assert d.materiality == 4


async def test_degraded_digest_items_go_in_company_unrated() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy().model_copy(update={"fundamentals": FIGURES}))
    llm = FakeLLM(lambda req, tag: LLMError("refused"))

    d = (await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"]))["AAPL"]

    assert [i.headline for i in d.sections.company] == ["Filed Form 8-K", "Apple shares rise"]
    assert all(
        i.importance is None for i in d.sections.company
    )  # PRD D21: "Unable to determine accurate importance rating"
    assert d.sections.sector == d.sections.macro == d.sections.commentary == []
    assert d.fundamentals == FIGURES


def test_prompt_carries_the_rubric_word_for_word() -> None:
    for line in IMPORTANCE_RUBRIC.splitlines():
        assert line in ticker_analyst.RESEARCH_SYSTEM
        assert line in ticker_analyst.STRUCTURE_SYSTEM
    assert "never predict the effect on" in ticker_analyst.RESEARCH_SYSTEM
    assert "Attribute, never endorse" in ticker_analyst.RESEARCH_SYSTEM
    assert "never a likely price direction" in ticker_analyst.RESEARCH_SYSTEM


@pytest.mark.parametrize(
    ("raw", "sector_codes", "expected"),
    [
        (_with(commentary=[CommentaryItem(headline="Firm upgrades MSFT", source="Firm")]), (), True),
        (_with(industry=SEMIS), ("3674",), True),  # a shared sector item for its industry wakes it
        (_with(industry=SEMIS), ("7372",), False),  # another industry's item doesn't
        (_with(industry=None), ("3674",), False),
        (_with(errors=["industry: HTTP 500", "fundamentals: timeout", "commentary: HTTP 403"]), (), False),
    ],
)
def test_v05_quiet_rule(raw: RawTickerData, sector_codes: tuple, expected: bool) -> None:
    """FR14 (v0.5): commentary (flag on) or a shared sector item wakes a ticker; macro items alone never do (D19)."""
    assert needs_llm(raw, RUN_DATE, sector_codes=sector_codes, commentary_enabled=True) is expected


def test_commentary_wakes_a_ticker_only_while_the_flag_is_on() -> None:
    """Founder decision 2026-10-01: no commentary tokens while COMMENTARY_SECTION_ENABLED is false."""
    raw = _with(commentary=[CommentaryItem(headline="Firm upgrades MSFT", source="Firm")])
    assert needs_llm(raw, RUN_DATE, commentary_enabled=False) is False
    assert needs_llm(raw, RUN_DATE, commentary_enabled=True) is True


async def test_flag_off_drops_commentary_and_tells_the_model() -> None:
    storage = InMemoryStorage()
    raw = _newsy().model_copy(
        update={"commentary": [CommentaryItem(headline="Firm upgrades AAPL", source="Firm")]}
    )
    storage.upsert_raw_ticker_data(RUN_DATE, raw)
    llm = FakeLLM(_handler([_four_section_output()]))

    d = (await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"], shared=_shared()))["AAPL"]

    research, structure = llm.calls[0][1].user, llm.calls[1][1].user
    assert "Market commentary is switched off" in research and "Firm upgrades AAPL" not in research
    assert "return an empty `commentary` list" in structure and "Firm upgrades AAPL" not in structure
    assert d.sections.commentary == [] and d.materiality == 3  # the 4/5 commentary item never counts


async def test_macro_items_alone_never_wake_a_quiet_ticker_and_v05_errors_stay_quiet() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(
        RUN_DATE, _quiet().model_copy(update={"industry": SEMIS, "errors": ["commentary: HTTP 403"]})
    )
    llm = FakeLLM(lambda req, tag: (_ for _ in ()).throw(AssertionError("LLM must not be called")))
    shared = SharedContext(macro_items=_shared().macro_items)  # macro only, no sector items

    await analyze(storage, llm, make_settings(), RUN_DATE, ["MSFT"], shared=shared)

    assert storage.get_ticker_digests(RUN_DATE)["MSFT"].model is None  # quiet, not QUIET-001 degraded


async def test_shared_context_is_loaded_from_storage() -> None:
    storage = InMemoryStorage()
    storage.upsert_market_digest(
        RUN_DATE,
        MarketDigest(
            headline="h", summary="s", indices=[], calendar=[], themes=[],
            sources=[Source(id=0, title="Fed", url=MACRO_URL, publisher="AP")],
            macro_items=[SharedItem(headline="Fed holds rates", summary="s", category="macro", source_ids=[0])],
        ),
        model="claude-opus-5",
    )  # fmt: skip
    storage.upsert_sector_digest(
        RUN_DATE,
        SectorDigest(
            sic_code="3674",
            items=[
                SharedItem(
                    headline="Chip supply eases", summary="s", category="sector", source_ids=[0], importance=3
                )
            ],
            sources=[Source(id=0, title="Chips", url=SECTOR_URL, publisher="Reuters")],
        ),
        model="claude-opus-5",
    )
    shared = ticker_analyst.load_shared_context(storage, RUN_DATE, make_settings())
    assert shared.macro_items[0]["source_urls"] == [MACRO_URL]
    assert shared.sector_codes == {"3674"}
    assert shared.urls() == {MACRO_URL, SECTOR_URL}


async def test_llm_failure_writes_limited_coverage_digest() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy())
    llm = FakeLLM(lambda req, tag: LLMError("refused"))

    out = await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"])

    d = out["AAPL"]
    assert d.materiality == 2  # |2.25%| > 2.0
    assert d.headline == LIMITED_COVERAGE_PREFIX + "Filed Form 8-K"
    assert [dev.category for dev in d.developments] == ["filing", "news"]
    assert d.developments[0].why_it_matters == WHY_UNAVAILABLE_FILING
    assert {s.url for s in d.sources} == {REUTERS_URL, "https://www.sec.gov/x.htm"}
    assert storage.get_ticker_digests(RUN_DATE)["AAPL"].model == LIMITED_ERROR

    # A later rerun retries fallback digests but keeps model-written ones.
    llm.handler = lambda req, tag: LLMError("still down")
    await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"])
    assert len(llm.calls) == 2


def test_price_context_wording() -> None:
    assert (
        ticker_analyst.price_context(_newsy())
        == "Last price $231.50, up 2.2% from the prior close of $226.40."
    )


class SlowLLM:
    def __init__(self) -> None:
        self.started = 0

    async def complete(self, req, *, tag):
        self.started += 1
        await asyncio.sleep(5)
        raise AssertionError("should have been canceled")

    async def run_batch(self, reqs, *, tag, deadline=None):
        raise AssertionError("analyst never batches")


ET = ZoneInfo("America/New_York")
ANALYZE_DEADLINE = datetime(2026, 9, 16, 5, 45, tzinfo=ET)


async def test_no_analyst_dispatch_after_cutoff() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy())
    storage.upsert_raw_ticker_data(RUN_DATE, _quiet())
    llm = FakeLLM(lambda req, tag: (_ for _ in ()).throw(AssertionError("no dispatch after cutoff")))
    clock = lambda: datetime(2026, 9, 16, 5, 36, tzinfo=ET)  # noqa: E731  cutoff is 05:35

    out = await analyze(
        storage, llm, make_settings(), RUN_DATE, ["AAPL", "MSFT"], deadline=ANALYZE_DEADLINE, clock=clock
    )

    assert llm.calls == []
    stored = storage.get_ticker_digests(RUN_DATE)
    assert stored["AAPL"].model == LIMITED_DEADLINE and out["AAPL"].sources
    assert stored["MSFT"].model is None  # quiet tickers never needed the model


async def test_in_flight_analyst_canceled_at_deadline() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy())
    llm = SlowLLM()
    deadline = datetime.now(UTC) + timedelta(seconds=0.3)
    settings = make_settings(batch_fallback_margin_minutes=0)

    await analyze(storage, llm, settings, RUN_DATE, ["AAPL"], deadline=deadline)

    assert llm.started == 1
    assert storage.get_ticker_digests(RUN_DATE)["AAPL"].model == LIMITED_DEADLINE


async def test_llm_failure_without_filings_or_news_writes_coverage_unavailable() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _with(quote=QUOTE_FLAT.model_copy(update={"change_pct": -3.1})))
    llm = FakeLLM(lambda req, tag: LLMError("refused"))

    out = await analyze(storage, llm, make_settings(), RUN_DATE, ["MSFT"])

    d = out["MSFT"]
    assert (d.headline, d.materiality, d.developments, d.sources) == (
        COVERAGE_UNAVAILABLE_HEADLINE,
        0,
        [],
        [],
    )
    assert d.price_context.startswith("Last price $100.00, down 3.1%")
    assert [u.date for u in d.upcoming] == ["2026-10-29"]
    assert storage.get_ticker_digests(RUN_DATE)["MSFT"].model == UNAVAILABLE_ERROR


@pytest.mark.parametrize(
    "errors",
    [
        [
            "news: HTTP 429",
            "filings: timeout",
            "quote: HTTP 429",
            "earnings: HTTP 429",
            "dividends: HTTP 429",
        ],
        ["news: HTTP 500"],
        ["filings: CIK not found"],
        ["collect: failed"],
    ],
)
async def test_collector_failure_is_not_reported_as_quiet(errors: list[str]) -> None:
    """QUIET-001: a failed source means we don't know the day was quiet."""
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _with(quote=None, earnings=None, errors=errors))
    llm = FakeLLM(lambda req, tag: (_ for _ in ()).throw(AssertionError("LLM must not be called")))

    out = await analyze(storage, llm, make_settings(), RUN_DATE, ["MSFT"])

    assert llm.calls == []
    assert out["MSFT"].headline == COVERAGE_UNAVAILABLE_HEADLINE
    assert "No notable news" not in out["MSFT"].headline
    assert storage.get_ticker_digests(RUN_DATE)["MSFT"].model == UNAVAILABLE_ERROR


async def test_collect_deadline_gives_unavailable_deadline_and_quote_only_failure_stays_quiet() -> None:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _with(quote=None, earnings=None, errors=["collect: deadline"]))
    storage.upsert_raw_ticker_data(
        RUN_DATE,
        RawTickerData(symbol="JNJ", name="J&J", quote=None, errors=["quote: HTTP 500", "dividends: timeout"]),
    )
    storage.upsert_raw_ticker_data(
        RUN_DATE, RawTickerData(symbol="VFIAX", name="Fund", type="mutual_fund", errors=["news: HTTP 500"])
    )
    llm = FakeLLM(lambda req, tag: (_ for _ in ()).throw(AssertionError("LLM must not be called")))

    await analyze(storage, llm, make_settings(), RUN_DATE, ["MSFT", "JNJ", "VFIAX"])

    stored = storage.get_ticker_digests(RUN_DATE)
    assert stored["MSFT"].model == f"{UNAVAILABLE_MODEL_TAG}:deadline"
    assert stored["JNJ"].model is None  # news and filings were collected and empty: really quiet
    assert stored["VFIAX"].model is None  # funds always take the shortcut (D9)


async def test_symbol_without_raw_row_gets_coverage_unavailable_and_is_retried() -> None:
    storage = InMemoryStorage()
    llm = FakeLLM(lambda req, tag: (_ for _ in ()).throw(AssertionError("LLM must not be called")))

    out = await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"])

    assert out["AAPL"].headline == COVERAGE_UNAVAILABLE_HEADLINE and out["AAPL"].price_context == ""
    assert storage.get_ticker_digests(RUN_DATE)["AAPL"].model == UNAVAILABLE_ERROR

    # Degraded digests are never reused: once raw data exists, a rerun analyzes the symbol.
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy())
    llm.handler = lambda req, tag: LLMError("still down")
    await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"])
    assert storage.get_ticker_digests(RUN_DATE)["AAPL"].model == LIMITED_ERROR


async def test_digest_copies_the_quote_and_keeps_technicals_out_of_the_prompt() -> None:
    """PRD F27: quote and technicals are copied into the digest by code; the model never sees the technicals."""
    from research.models import Technicals

    tech = Technicals(sma_50=1.0, sma_200=2.0, rsi_14=63.2, as_of="2026-09-15", source="test")
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, _newsy().model_copy(update={"technicals": tech}))
    llm = FakeLLM(_handler([analyst_output("AAPL")]))

    d = (await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"]))["AAPL"]

    assert d.quote is not None and d.quote.change_pct == 2.25 and d.technicals == tech
    assert all("rsi_14" not in req.user and "sma_50" not in req.user for _tag, req in llm.calls)

    quiet = InMemoryStorage()
    quiet.upsert_raw_ticker_data(RUN_DATE, _quiet().model_copy(update={"technicals": tech}))
    q = (await analyze(quiet, FakeLLM(lambda r, t: None), make_settings(), RUN_DATE, ["MSFT"]))["MSFT"]
    assert q.quote is not None and q.technicals == tech


async def test_item_dates_come_from_collected_data_never_from_the_model() -> None:
    """Story 4.12 / QA L4: each item's published_at is the collected date of its source, else null."""
    other = "https://www.cnbc.com/2026/09/15/apple-web-search-find.html"
    raw = _newsy().model_copy(
        update={"news": [NewsItem(headline="Apple shares rise", source="Reuters", url=REUTERS_URL,
                                   published_at="2026-09-15T13:00:00+00:00")]}
    )  # fmt: skip
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN_DATE, raw)
    output = analyst_output(
        "AAPL",
        company=[
            section_item("From the vendor feed", 3, published_at="2031-01-01T00:00:00Z"),
            section_item("From the filing", 2, source_ids=[2], published_at="1999-01-01"),
            section_item("From web search", 1, source_ids=[1], published_at="2031-01-01"),
        ],
    ) | {
        "sources": [
            {"id": 0, "title": "Reuters", "url": REUTERS_URL, "publisher": "Reuters"},
            {"id": 1, "title": "CNBC", "url": other, "publisher": "CNBC"},
            {"id": 2, "title": "8-K", "url": "https://www.sec.gov/x.htm", "publisher": "SEC"},
        ]
    }
    llm = FakeLLM(_handler([output]))

    d = (await analyze(storage, llm, make_settings(), RUN_DATE, ["AAPL"]))["AAPL"]

    dates = {i.headline: i.published_at for i in d.sections.company}
    assert dates == {
        "From the vendor feed": "2026-09-15T13:00:00+00:00",  # the collected news time, not the model's
        "From the filing": "2026-09-15",  # the filing date from EDGAR
        "From web search": None,  # nothing collected to date it
    }
