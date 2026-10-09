"""Story 3.12: the earlier schedule, the repeat filter (memory of reported items) and lean research mode."""

import re
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pytest

from research.agents.claude_client import LLMResult
from research.agents.repeats import PastItem, normalize_url, repeat_of, similarity
from research.agents.sector import research_industry
from research.agents.ticker_analyst import (
    LEAN_SEARCH_NOTE,
    QUIET_HEADLINE,
    REPEATS_ONLY_HEADLINE,
    RESEARCH_SYSTEM,
    SharedContext,
    analyze,
    research_request,
)
from research.config import Settings
from research.db import InMemoryStorage, digest_history
from research.models import (
    Industry,
    NewsItem,
    Quote,
    RawTickerData,
    SectionItem,
    Sections,
    Source,
    TickerDigest,
)
from tests.helpers import FakeLLM, make_settings, section_item

ROOT = Path(__file__).resolve().parents[3]
RUN = date(2026, 10, 8)
SEC_8K = "https://www.sec.gov/Archives/edgar/data/0001318605/000162828026064366/exhibit991111111.htm"
CNBC = "https://www.cnbc.com/2026/10/02/tesla-tsla-q3-2026-vehicle-delivery-production.html"
BLOOMBERG = "https://www.bloomberg.com/news/articles/2026-09-29/tesla-lines-up-30-billion-to-borrow-with-spending-on-the-rise"
FINNHUB_NEW = (
    "https://finnhub.io/api/news?id=a21dec46af7519aa244c90813f338e954f2f242feacce6184a50b36835827403"
)
IMC_URL = "https://finnhub.io/api/news?id=388c77a694084c094e00e64a0ed1fe3452ee6ccce41b72cfc9a5a77b466b04db"
TERAFAB_URL = "https://finance.yahoo.com/technology/ai/articles/musk-says-tesla-spacex-build-101142171.html"

# Real TSLA items from ticker_digests, 2026-10-02..08 (headline, summary), as the founder saw them.
DELIVERIES = {
    "10-02": (
        "Tesla's Q3 2026 deliveries beat Wall Street estimates",
        "Tesla delivered 486,532 vehicles in Q3 2026, above analyst expectations of roughly 461,000-461,100, and "
        "produced 464,391 vehicles while deploying 13.7 GWh of energy storage. Model 3 and Model Y accounted for "
        "about 98% of deliveries; deliveries rose versus Q2 but were down about 2% year-over-year versus Q3 2025.",
    ),
    "10-05": (
        "Tesla Q3 2026 deliveries and production beat Wall Street estimates",
        "Tesla delivered over 486,000 vehicles and produced over 464,000 vehicles in Q3 2026, also deploying 13.7 "
        "GWh of energy storage. Actual deliveries of 486,532 came in well ahead of the roughly 461,100 analysts had "
        "expected, disclosed via an 8-K filed October 2, 2026.",
    ),
    "10-06": (
        "Tesla reports Q3 2026 production and delivery beat",
        "Tesla produced over 464,000 vehicles and delivered over 486,000 vehicles in Q3 2026, also deploying 13.7 "
        "GWh of energy storage products. The delivery figure beat Wall Street estimates, contrasting with peer "
        "Lucid, which missed estimates for the same quarter.",
    ),
    "10-08": (
        "Tesla reports Q3 2026 production above 464,000 and deliveries above 486,000 vehicles",
        "Tesla's third-quarter 2026 production exceeded 464,000 vehicles and deliveries topped 486,000, alongside "
        "13.7 GWh of deployed energy storage, figures that reportedly beat market expectations.",
    ),
}
CREDIT_1002 = (
    "Tesla secures $30 billion in new credit facilities",
    "Tesla entered three senior unsecured credit agreements totaling $30 billion, including a $20 billion three-year "
    "delayed-draw term loan, an $8 billion five-year revolver, and a $2 billion 364-day revolver. The financing comes "
    "as management has signaled 2026 capex above $25 billion for AI, robotics and new vehicle programs, while energy "
    "storage gross margin reportedly fell from 39.5% to 20.4%.",
)
CREDIT_1008 = (
    "Tesla arranges roughly $30 billion in new credit facilities",
    "Tesla entered three new senior unsecured credit agreements totaling about $30 billion, including a $20 billion "
    "term loan, ahead of higher planned capital spending on AI, robotics and new vehicle programs.",
)
ROADSTER_1002 = (
    "Second-generation Roadster reveal delayed again to October 15",
    "Tesla pushed its Roadster reveal event, originally planned for October 1 in Waco, Texas, to October 15, citing "
    "severe weather and the need for an outdoor venue. This marks the latest in a series of delays for the "
    "long-promised vehicle.",
)
RESULTS_DATE_1005 = (
    "Tesla's full Q3 2026 financial results scheduled for October 21",
    "Tesla is set to release complete Q3 2026 financial results, including margins and guidance, later in October, "
    "following the preliminary delivery figures already reported.",
)
TSMC_1005 = (
    "Musk acknowledges possible TSMC cooperation on Terafab chip project",
    "Elon Musk said discussions with TSMC about Tesla and SpaceX's Terafab semiconductor project are ongoing, with "
    "reports suggesting TSMC could own or operate a Texas facility or provide technology expertise. The matter "
    "remains preliminary and unconfirmed by either company.",
)
PENTAGON_1006 = (
    "Musk to join Pentagon study on future of warfare under Trump administration",
    "Elon Musk, along with Anduril founder Palmer Luckey and former House Speaker Newt Gingrich, will lead a Pentagon "
    "study on the future of warfare, marking Musk's return to an advisory role in the Trump administration.",
)
TERAFAB_1008 = (
    "Tesla and SpaceX to jointly build and operate Terafab AI chip complex in Texas",
    "Tesla and SpaceX confirmed they will build and run the Terafab AI chip manufacturing complex in Grimes County, "
    "Texas, with Intel as a technology partner. The facility is intended to supply chips for Optimus robots, autonomy "
    "compute, and SpaceX data centers, with initial phase investment reported around $16.8 billion.",
)
IMC_1008 = (
    "Tesla Semi receives 50-truck order from drayage carrier IMC Logistics",
    "IMC Logistics ordered 50 Tesla Semi trucks, including Standard Range units for port drayage and Long Range "
    "units for Southern California-to-inland routes.",
)


def past(day: str, text: tuple[str, str], *urls: str) -> PastItem:
    return PastItem(date=date(2026, *map(int, day.split("-"))), headline=text[0], summary=text[1], urls=urls)


def item(text: tuple[str, str], importance: int = 3) -> SectionItem:
    return SectionItem.model_validate(section_item(text[0], importance, summary=text[1]))


def history_through(day: str) -> list[PastItem]:
    """Everything TSLA readers saw before `day`, newest first."""
    rows = [
        past("10-06", DELIVERIES["10-06"], SEC_8K),
        past(
            "10-06", PENTAGON_1006, "https://www.axios.com/2026/09/30/pentagon-hegseth-musk-gingrich-anduril"
        ),
        past("10-05", DELIVERIES["10-05"], SEC_8K),
        past("10-05", RESULTS_DATE_1005, "https://finance.yahoo.com/markets/stocks/articles/tesla-q3.html"),
        past("10-05", TSMC_1005, "https://finance.yahoo.com/markets/stocks/articles/tesla-stock-rises.html"),
        past("10-02", DELIVERIES["10-02"], SEC_8K, CNBC),
        past(
            "10-02",
            CREDIT_1002,
            "https://www.sec.gov/Archives/edgar/data/0001318605/000162828026063820/x.htm",
        ),
        past(
            "10-02", ROADSTER_1002, "https://techcrunch.com/2026/09/28/tesla-delays-roadster-2-event-again/"
        ),
    ]
    return [r for r in rows if r.date < date(2026, *map(int, day.split("-")))]


# ---------------------------------------------------------------------------
# Repeat filter: real TSLA headlines
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("day", ["10-05", "10-06", "10-08"])
def test_reworded_q3_deliveries_story_is_a_repeat_by_text_alone(day: str) -> None:
    # No URLs, so only the word and key-number overlap can catch it (Oct 8 cited a fresh Finnhub link).
    why = repeat_of(item(DELIVERIES[day], 5), [], history_through(day), frozenset())
    assert why is not None and why[0].startswith("near-duplicate")
    assert why[1] is not None and why[1].headline in {d[0] for d in DELIVERIES.values()}


def test_credit_facilities_story_is_a_repeat_six_days_later() -> None:
    why = repeat_of(item(CREDIT_1008, 4), [BLOOMBERG], history_through("10-08"), frozenset())
    assert why is not None and why[1] is not None and why[1].headline == CREDIT_1002[0]


@pytest.mark.parametrize(
    ("day", "text"),
    [
        ("10-08", TERAFAB_1008),  # new: confirmed build with Intel, $16.8 billion, not the Oct 5 TSMC talks
        ("10-08", IMC_1008),
        ("10-05", RESULTS_DATE_1005),
        ("10-05", TSMC_1005),
        ("10-06", PENTAGON_1006),
    ],
)
def test_genuinely_new_tesla_items_are_kept(day: str, text: tuple[str, str]) -> None:
    assert repeat_of(item(text), [], history_through(day), frozenset()) is None


def test_new_numbers_make_a_new_development() -> None:
    results = (
        "Tesla reports Q3 2026 results after record deliveries",
        "Tesla reported Q3 2026 revenue of $28.1 billion and EPS of $0.62; it had delivered 486,532 vehicles and "
        "produced 464,391.",
    )
    assert repeat_of(item(results, 5), [], history_through("10-08"), frozenset()) is None


def test_scores_have_a_clear_gap_between_repeats_and_new_items() -> None:
    old = "{}. {}".format(*DELIVERIES["10-06"])
    assert similarity("{}. {}".format(*DELIVERIES["10-08"]), old)[1] >= 2
    assert similarity(TERAFAB_1008[0], TSMC_1005[0])[0] < 0.3


def test_every_source_already_cited_is_a_repeat_even_when_reworded() -> None:
    seen = frozenset({normalize_url(SEC_8K)})
    other = "https://sec.gov/Archives/edgar/data/1318605/162828026064366/exhibit991111111.htm/"
    why = repeat_of(item(("Brand new wording", "Nothing alike.")), [other], history_through("10-08"), seen)
    assert why is not None and why[0] == "every source was already cited"
    assert repeat_of(item(("Brand new wording", "x")), [other, IMC_URL], [], seen) is None


def test_url_normalization() -> None:
    assert normalize_url("https://www.SEC.gov/a/0001318605/b.htm#top") == normalize_url(
        "http://sec.gov/a/1318605/b.htm/"
    )
    assert normalize_url(IMC_URL) != normalize_url(FINNHUB_NEW)  # the query is the story id
    # QA N3: tracking parameters, the mobile host and default ports don't make a new link.
    assert normalize_url("https://m.cnbc.com:443/x?utm_source=feed&id=7&UTM_medium=rss") == "cnbc.com/x?id=7"
    assert normalize_url("http://www.example.com:80/a") == normalize_url("https://example.com/a")
    assert normalize_url("https://example.com:8443/a") == "example.com:8443/a"


# ---------------------------------------------------------------------------
# Repeat filter in the analyst: prompt, post-filter, cost skip, switch
# ---------------------------------------------------------------------------
def _stored(symbol: str, items: list[tuple[tuple[str, str], int, str]]) -> TickerDigest:
    return TickerDigest(
        symbol=symbol,
        headline=items[0][0][0],
        materiality=max(i for _, i, _ in items),
        price_context="",
        developments=[],
        upcoming=[],
        sources=[Source(id=n, title="s", url=url, publisher="p") for n, (_, _, url) in enumerate(items)],
        sections=Sections(
            company=[
                SectionItem.model_validate(section_item(t[0], imp, summary=t[1], source_ids=[n]))
                for n, (t, imp, _) in enumerate(items)
            ]
        ),
    )


def _tsla(news_urls: list[str], change_pct: float = 2.0) -> RawTickerData:
    return RawTickerData(
        symbol="TSLA",
        name="Tesla, Inc.",
        quote=Quote(price=440.0, prev_close=440.0 / (1 + change_pct / 100), change_pct=change_pct, as_of=""),
        news=[NewsItem(headline=f"story {n}", source="Finnhub", url=u) for n, u in enumerate(news_urls)],
    )


def _storage(raw: RawTickerData) -> InMemoryStorage:
    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(RUN, raw)
    storage.upsert_ticker_digest(
        date(2026, 10, 2),
        _stored("TSLA", [(DELIVERIES["10-02"], 5, SEC_8K), (CREDIT_1002, 4, BLOOMBERG)]),
        model="claude-sonnet-5", input_tokens=1, output_tokens=1,
    )  # fmt: skip
    # Outside the 7-day window (Sep 30): never shown to the model.
    storage.upsert_ticker_digest(
        RUN - timedelta(days=8), _stored("TSLA", [(ROADSTER_1002, 2, "https://techcrunch.com/old")]),
        model="claude-sonnet-5", input_tokens=1, output_tokens=1,
    )  # fmt: skip
    return storage


def _model(prompts: list[str], headline: str = DELIVERIES["10-08"][0]):
    def handler(req, tag):
        if tag.endswith(":research"):
            prompts.append(req.user)
            assert "Already reported" not in req.system
            return LLMResult(
                text="notes", stop_reason="end_turn", model="claude-sonnet-5", input_tokens=10, output_tokens=5,
                source_urls=[FINNHUB_NEW, IMC_URL, TERAFAB_URL],
            )  # fmt: skip
        return {
            "headline": headline,
            "price_context": "",
            "sections": {
                "company": [
                    section_item(DELIVERIES["10-08"][0], 5, summary=DELIVERIES["10-08"][1], source_ids=[0]),
                    section_item(CREDIT_1008[0], 4, summary=CREDIT_1008[1], source_ids=[3]),
                    section_item(IMC_1008[0], 2, summary=IMC_1008[1], source_ids=[1]),
                    section_item(TERAFAB_1008[0], 4, summary=TERAFAB_1008[1], source_ids=[2]),
                ],
                "sector": [],
                "macro": [],
                "commentary": [],
            },  # fmt: skip
            "upcoming": [],
            "sources": [
                {"id": 0, "title": "a", "url": FINNHUB_NEW, "publisher": "Finnhub"},
                {"id": 1, "title": "b", "url": IMC_URL, "publisher": "Finnhub"},
                {"id": 2, "title": "c", "url": TERAFAB_URL, "publisher": "Yahoo Finance"},
                {"id": 3, "title": "d", "url": BLOOMBERG, "publisher": "Bloomberg"},
            ],
        }

    return handler


async def test_repeats_are_shown_to_the_analyst_and_dropped_after(caplog: pytest.LogCaptureFixture) -> None:
    storage = _storage(_tsla([FINNHUB_NEW, IMC_URL]))
    prompts: list[str] = []

    with caplog.at_level("INFO"):
        out = await analyze(storage, FakeLLM(_model(prompts)), make_settings(), RUN, ["TSLA"])

    user = prompts[0]
    assert "Already reported to readers in the last 7 days" in user
    assert DELIVERIES["10-02"][0] in user and SEC_8K in user
    assert ROADSTER_1002[0] not in user  # older than REPEAT_LOOKBACK_DAYS
    d = out["TSLA"]
    assert [i.headline for i in d.sections.company] == [TERAFAB_1008[0], IMC_1008[0]]
    assert d.headline == TERAFAB_1008[0]  # the model's headline was the repeated story
    assert d.materiality == 4
    assert [dev.title for dev in d.developments] == [TERAFAB_1008[0], IMC_1008[0]]
    assert "repeat filter TSLA: dropped company item " + repr(DELIVERIES["10-08"][0]) in caplog.text
    assert "every source was already cited" in caplog.text  # the Bloomberg credit story
    # QA N1: links only the dropped items cited are gone, and the rest are renumbered from 0.
    assert [s.url for s in d.sources] == [IMC_URL, TERAFAB_URL]
    assert [s.id for s in d.sources] == [0, 1]
    assert [i.source_ids for i in d.sections.company] == [[1], [0]]


@pytest.mark.parametrize(
    "headline",
    [
        "Record quarter: about 486,000 cars delivered",  # shares a key number with the dropped item
        DELIVERIES["10-08"][0],  # the dropped item's own headline
        CREDIT_1008[0],
    ],
)
async def test_a_headline_about_any_dropped_item_is_replaced(headline: str) -> None:
    prompts: list[str] = []
    out = await analyze(
        _storage(_tsla([FINNHUB_NEW, IMC_URL])),
        FakeLLM(_model(prompts, headline)),
        make_settings(),
        RUN,
        ["TSLA"],
    )
    assert out["TSLA"].headline == TERAFAB_1008[0]


async def test_a_headline_about_a_kept_item_stays() -> None:
    prompts: list[str] = []
    out = await analyze(
        _storage(_tsla([FINNHUB_NEW, IMC_URL])),
        FakeLLM(_model(prompts, "Tesla and SpaceX confirm Terafab chip complex")),
        make_settings(), RUN, ["TSLA"],
    )  # fmt: skip
    assert out["TSLA"].headline == "Tesla and SpaceX confirm Terafab chip complex"


async def test_switch_off_keeps_todays_behaviour() -> None:
    storage = _storage(_tsla([FINNHUB_NEW, IMC_URL]))
    prompts: list[str] = []

    out = await analyze(
        storage, FakeLLM(_model(prompts)), make_settings(repeat_filter_enabled=False), RUN, ["TSLA"]
    )

    assert "Already reported" not in prompts[0]
    assert len(out["TSLA"].sections.company) == 4
    assert out["TSLA"].headline == DELIVERIES["10-08"][0]


@pytest.mark.parametrize(
    ("change_pct", "headline"),
    [
        (0.4, REPEATS_ONLY_HEADLINE),
        (
            6.0,
            f"{REPEATS_ONLY_HEADLINE}; shares up 6.0%",
        ),  # QA S2: never "nothing happened" next to a big move
        (-4.2, f"{REPEATS_ONLY_HEADLINE}; shares down 4.2%"),
    ],
)
async def test_everything_repeated_says_so_and_keeps_the_move(change_pct: float, headline: str) -> None:
    def handler(req, tag):
        if tag.endswith(":research"):
            return LLMResult(text="n", stop_reason="end_turn", model="m", input_tokens=1, output_tokens=1)
        return {
            "headline": DELIVERIES["10-08"][0], "price_context": "Shares moved on heavy volume.",
            "sections": {"company": [section_item(DELIVERIES["10-08"][0], 5, summary=DELIVERIES["10-08"][1])],
                         "sector": [], "macro": [], "commentary": []},
            "upcoming": [], "sources": [{"id": 0, "title": "a", "url": FINNHUB_NEW, "publisher": "Finnhub"}],
        }  # fmt: skip

    raw = _tsla([FINNHUB_NEW], change_pct)
    out = await analyze(_storage(raw), FakeLLM(handler), make_settings(), RUN, ["TSLA"])

    assert out["TSLA"].headline == headline
    assert out["TSLA"].price_context == "Shares moved on heavy volume."
    assert out["TSLA"].materiality == 0 and out["TSLA"].sections.items() == []


# QA B1: look-alike stories that are genuinely new. Word overlap alone must never drop them.
LOOKALIKES = [
    ("Goldman Sachs downgrades Tesla to Sell", "UBS downgrades Tesla to Sell"),
    ("Tesla in talks with TSMC on Terafab", "Tesla confirms TSMC deal for Terafab"),
    ("NHTSA opens probe into Tesla FSD", "NHTSA upgrades Tesla FSD probe to engineering analysis"),
    ("Morgan Stanley raises PT to $500", "Wedbush raises PT to $500"),
    ("Tesla's full Q3 results scheduled for Oct 21", "Tesla releases full Q3 2026 financial results"),
    ("Shares fall 4% after Q3 deliveries", "Shares fall 6% as deliveries concerns linger"),
]


@pytest.mark.parametrize(("old", "new"), LOOKALIKES)
@pytest.mark.parametrize("with_summary", [False, True])
def test_lookalike_new_stories_are_kept(old: str, new: str, with_summary: bool) -> None:
    old_item = PastItem(date=date(2026, 10, 6), headline=old, summary=old if with_summary else "", urls=())
    assert repeat_of(item((new, new if with_summary else "")), [], [old_item], frozenset()) is None


async def test_lookalike_new_stories_survive_the_analyst() -> None:
    storage = InMemoryStorage()
    raw = _tsla([IMC_URL], 2.0)
    storage.upsert_raw_ticker_data(RUN, raw)
    past = [(t, 3, f"https://www.benzinga.com/old/{n}") for n, (t, _) in enumerate(LOOKALIKES)]
    storage.upsert_ticker_digest(
        date(2026, 10, 6), _stored("TSLA", [((old, ""), imp, url) for old, imp, url in past]),
        model="m", input_tokens=1, output_tokens=1,
    )  # fmt: skip

    def handler(req, tag):
        if tag.endswith(":research"):
            return LLMResult(text="n", stop_reason="end_turn", model="m", input_tokens=1, output_tokens=1)
        return {
            "headline": "Tesla news", "price_context": "",
            "sections": {"company": [section_item(new, 3, summary="", source_ids=[0]) for _, new in LOOKALIKES],
                         "sector": [], "macro": [], "commentary": []},
            "upcoming": [], "sources": [{"id": 0, "title": "a", "url": IMC_URL, "publisher": "Finnhub"}],
        }  # fmt: skip

    out = await analyze(storage, FakeLLM(handler), make_settings(), RUN, ["TSLA"])

    assert sorted(i.headline for i in out["TSLA"].sections.company) == sorted(new for _, new in LOOKALIKES)


async def test_repeat_memory_failure_never_stops_the_analyst(caplog: pytest.LogCaptureFixture) -> None:
    storage = _storage(_tsla([FINNHUB_NEW, IMC_URL]))

    def broken(*args, **kwargs):
        raise RuntimeError("connection reset")

    storage.get_ticker_digest_history = broken  # type: ignore[method-assign]
    prompts: list[str] = []

    with caplog.at_level("WARNING"):
        out = await analyze(storage, FakeLLM(_model(prompts)), make_settings(), RUN, ["TSLA"])

    assert "repeat memory unavailable" in caplog.text
    assert "Already reported" not in prompts[0]
    assert len(out["TSLA"].sections.company) == 4  # nothing dropped without a memory


def test_one_bad_history_row_is_skipped_not_the_whole_memory(caplog: pytest.LogCaptureFixture) -> None:
    good = _stored("TSLA", [(CREDIT_1002, 4, BLOOMBERG)]).model_dump(mode="json")
    rows = [
        {"symbol": "TSLA", "date": date(2026, 10, 2), "digest": good},
        {"symbol": "TSLA", "date": date(2026, 10, 5), "digest": {"symbol": "TSLA", "materiality": "lots"}},
        {"symbol": "TSLA", "date": date(2026, 10, 6), "digest": good},
    ]

    with caplog.at_level("WARNING"):
        history = digest_history(rows)

    assert [d for d, _ in history["TSLA"]] == [date(2026, 10, 2), date(2026, 10, 6)]
    assert "ticker_digests TSLA 2026-10-05 skipped for repeat memory" in caplog.text


def _no_llm(req, tag):
    raise AssertionError("LLM must not be called")


async def test_only_already_cited_links_and_a_small_move_take_the_quiet_shortcut(
    caplog: pytest.LogCaptureFixture,
) -> None:
    raw = _tsla(["http://sec.gov/Archives/edgar/data/1318605/162828026064366/exhibit991111111.htm"], 0.4)
    llm = FakeLLM(_no_llm)

    with caplog.at_level("INFO"):
        out = await analyze(_storage(raw), llm, make_settings(), RUN, ["TSLA"])

    assert llm.calls == [] and out["TSLA"].headline == QUIET_HEADLINE
    assert "every collected news and filing link was already reported" in caplog.text


@pytest.mark.parametrize(
    ("raw", "settings", "shared_sector"),
    [
        (_tsla([SEC_8K], 2.5), {}, False),  # the move is over QUIET_MOVE_PCT
        (_tsla([SEC_8K, IMC_URL], 0.4), {}, False),  # one link is new
        (_tsla([SEC_8K], 0.4), {"repeat_filter_enabled": False}, False),  # switch off: news always counts
        (_tsla([SEC_8K], 0.4), {}, True),  # an important shared sector item still wakes it
    ],
)
async def test_cost_skip_never_hides_a_real_reason_to_research(
    raw: RawTickerData, settings: dict, shared_sector: bool
) -> None:
    industry = Industry(sic_code="3711", sic_description="Motor Vehicles")
    raw = raw.model_copy(update={"industry": industry})
    shared = SharedContext(
        sector_items={"3711": [{"importance": 4, "source_urls": [], "headline": "EV credit"}]}
        if shared_sector
        else {}
    )
    prompts: list[str] = []

    await analyze(
        _storage(raw), FakeLLM(_model(prompts)), make_settings(**settings), RUN, ["TSLA"], shared=shared
    )

    assert len(prompts) == 1


# ---------------------------------------------------------------------------
# Lean research mode
# ---------------------------------------------------------------------------
def _uses(req) -> int:
    return req.tools[0]["max_uses"]


def test_lean_is_the_default_with_fewer_searches_and_the_extra_line() -> None:
    settings = make_settings()
    assert settings.research_cost_mode == "lean"
    assert (settings.analyst_search_uses, settings.macro_search_uses, settings.sector_search_uses) == (
        2,
        4,
        2,
    )
    req = research_request(_tsla([IMC_URL]), RUN, settings)
    assert _uses(req) == 2
    assert LEAN_SEARCH_NOTE.format(uses=2) in req.user


def test_full_is_the_old_behaviour_and_the_cached_system_prompt_is_identical() -> None:
    full = make_settings(research_cost_mode="full")
    assert (full.analyst_search_uses, full.macro_search_uses, full.sector_search_uses) == (5, 8, 3)
    lean_req = research_request(_tsla([IMC_URL]), RUN, make_settings())
    full_req = research_request(_tsla([IMC_URL]), RUN, full)
    assert _uses(full_req) == 5
    assert "Search budget" not in full_req.user
    assert full_req.system == lean_req.system == RESEARCH_SYSTEM


def test_explicit_search_limits_override_the_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RESEARCH_COST_MODE", "lean")
    monkeypatch.setenv("ANALYST_WEB_SEARCH_MAX_USES", "4")
    monkeypatch.setenv("MACRO_WEB_SEARCH_MAX_USES", "6")
    settings = Settings(_env_file=None)
    assert (settings.analyst_search_uses, settings.macro_search_uses, settings.sector_search_uses) == (
        4,
        6,
        2,
    )
    req = research_request(_tsla([IMC_URL]), RUN, settings)
    assert _uses(req) == 4 and LEAN_SEARCH_NOTE.format(uses=4) in req.user
    monkeypatch.setenv("RESEARCH_COST_MODE", "full")
    assert Settings(_env_file=None).sector_search_uses == 3


@pytest.mark.parametrize(("mode", "expected"), [("lean", 2), ("full", 3)])
async def test_sector_research_uses_the_mode(mode: str, expected: int) -> None:
    seen: list[int] = []

    def handler(req, tag):
        if tag.endswith(":research"):
            seen.append(_uses(req))
            return "nothing new"
        return {"items": [], "sources": []}

    await research_industry(Industry(sic_code="3711", sic_description="Motor Vehicles"), RUN, FakeLLM(handler),
                            make_settings(research_cost_mode=mode))  # fmt: skip
    assert seen == [expected]


# ---------------------------------------------------------------------------
# Schedule: each batch stage gets real time, 07:00 delivery unchanged
# ---------------------------------------------------------------------------
def _minutes(a: time, b: time) -> int:
    return (b.hour * 60 + b.minute) - (a.hour * 60 + a.minute)


def test_default_schedule_gives_each_batch_at_least_40_minutes() -> None:
    s = Settings(_env_file=None)
    assert (s.collect_start_et, s.analyze_start_et, s.compose_start_et) == (
        time(3, 30),
        time(3, 45),
        time(5, 45),
    )
    assert s.collect_start_et < s.deadline_collect_et <= s.analyze_start_et
    # Sector research batch: from the analyze start to its cutoff, then a sync fallback before its soft deadline.
    assert _minutes(s.analyze_start_et, s.batch_cutoff_sector_et) >= 40
    assert _minutes(s.batch_cutoff_sector_et, s.deadline_sector_et) >= s.batch_fallback_margin_minutes
    assert s.deadline_macro_et == s.deadline_sector_et
    # Analysts start once macro and sector are done (at the latest at their deadline).
    assert _minutes(s.deadline_sector_et, s.batch_cutoff_analyze_et) >= 40
    assert _minutes(s.batch_cutoff_analyze_et, s.deadline_analyze_et) >= 30  # sync fallback, as before
    assert s.deadline_analyze_et <= s.compose_start_et
    assert (s.deadline_compose_et, s.deadline_review_et) == (time(6, 15), time(6, 50))  # 07:00 delivery


def _deploy() -> str:
    return (ROOT / "infra" / "deploy.sh").read_text(encoding="utf-8")


def test_deploy_builds_crons_from_the_settings_and_ships_every_switch() -> None:
    text = _deploy()
    keys = re.search(r"RESEARCH_ENV_KEYS=\((.*?)\n\)", text, re.S)
    assert keys is not None
    for key in (
        "RESEARCH_COST_MODE=lean", "REPEAT_FILTER_ENABLED=true", "REPEAT_LOOKBACK_DAYS",
        "ANALYST_WEB_SEARCH_MAX_USES", "MACRO_WEB_SEARCH_MAX_USES", "SECTOR_WEB_SEARCH_MAX_USES",
        "COLLECT_START_ET", "ANALYZE_START_ET", "COMPOSE_START_ET",
    ):  # fmt: skip
        assert key in keys.group(1).split(), key
    for stage in ("COLLECT", "ANALYZE", "COMPOSE"):
        assert f'weekday_cron "$(env_setting {stage}_START_ET' in text
    # The analyze job runs from ANALYZE_START_ET to DEADLINE_ANALYZE_ET (2 hours) and must not be killed first.
    timeout = re.search(r"deploy_job research-analyze (\d+)m", text)
    assert timeout is not None and int(timeout.group(1)) >= 125


def test_env_example_lists_every_new_setting() -> None:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    for key in ("RESEARCH_COST_MODE=lean", "REPEAT_FILTER_ENABLED=true", "REPEAT_LOOKBACK_DAYS=7",
                "COLLECT_START_ET=03:30", "ANALYZE_START_ET=03:45", "COMPOSE_START_ET=05:45",
                "BATCH_CUTOFF_SECTOR_ET=04:25", "BATCH_CUTOFF_ANALYZE_ET=05:15"):  # fmt: skip
        assert key in text, key


def test_old_times_still_work_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key, value in {"COLLECT_START_ET": "04:30", "DEADLINE_COLLECT_ET": "04:45"}.items():
        monkeypatch.setenv(key, value)
    s = Settings(_env_file=None)
    assert (s.collect_start_et, s.deadline_collect_et) == (time(4, 30), time(4, 45))
    assert datetime.combine(RUN, s.collect_start_et).hour == 4


def test_default_schedule_is_in_order_and_quiet(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level("WARNING"):
        assert Settings(_env_file=None).schedule_problems() == []
    assert "schedule out of order" not in caplog.text


def test_leftover_old_times_log_a_warning_and_never_crash(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    # QA S1: the old .env.example lines left in .env.production would quietly cancel the new schedule.
    monkeypatch.setenv("DEADLINE_SECTOR_ET", "05:15")
    monkeypatch.setenv("BATCH_CUTOFF_SECTOR_ET", "05:05")
    with caplog.at_level("WARNING"):
        settings = Settings(_env_file=None)
    assert settings.schedule_problems() == [
        "DEADLINE_SECTOR_ET 05:15 must be before BATCH_CUTOFF_ANALYZE_ET 05:15"
    ]
    assert "schedule out of order: DEADLINE_SECTOR_ET 05:15" in caplog.text
    monkeypatch.setenv("DEADLINE_COLLECT_ET", "04:45")
    assert "DEADLINE_COLLECT_ET 04:45 must be at or before ANALYZE_START_ET 03:45" in (
        Settings(_env_file=None).schedule_problems()
    )


def test_deploy_warns_about_an_out_of_order_schedule() -> None:
    text = _deploy()
    assert "check_schedule() {" in text
    assert text.count("  check_schedule\n") == 2  # jobs and scheduler steps
    assert "WARNING: the research schedule is out of order" in text


def test_a_leftover_old_macro_deadline_is_flagged_too(monkeypatch: pytest.MonkeyPatch) -> None:
    # QA N6: macro runs alongside the sector step, so its deadline is checked next to the sector deadline.
    monkeypatch.setenv("DEADLINE_MACRO_ET", "05:15")
    assert Settings(_env_file=None).schedule_problems() == [
        "DEADLINE_MACRO_ET 05:15 must be before BATCH_CUTOFF_ANALYZE_ET 05:15"
    ]
    assert '"DEADLINE_MACRO_ET<BATCH_CUTOFF_ANALYZE_ET"' in _deploy()
