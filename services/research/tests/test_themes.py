"""Story 11.1: connect-the-dots themes, built by code behind the THEMES_* switches (docs/CONTRACTS.md#themes)."""

import pytest
from markupsafe import escape

from research.agents.composer import compose, compose_request, context_for, finalize_brief
from research.agents.reviewer import (
    REVIEWER_SYSTEM_FORMAT_ONLY,
    REWRITE_INSTRUCTIONS,
    THEME_REVIEW_RULES,
    is_theme_violation,
    precheck,
    review,
    review_request,
)
from research.agents.themes import THEME_MAX_CHARS, build_themes, theme_text, url_key
from research.agents.ticker_analyst import SharedContext
from research.db import InMemoryStorage
from research.deliver.render import render_brief
from research.models import (
    Brief,
    BriefHolding,
    BriefSectionItem,
    BriefTheme,
    ComposerOutput,
    MarketSection,
    Quote,
    RawTickerData,
    SectionItem,
    Sections,
    SectorDigest,
    SharedItem,
    Source,
    TickerDigest,
    Violation,
)
from research.policy import theme_problems
from tests.helpers import MARKET_URL, RUN_DATE, USER_ID, FakeLLM, make_settings, market_digest, profile

FOUNDER = "founder@example.com"
TARIFF_URL = "https://www.reuters.com/world/us/us-widens-chip-tariff-review-2026-09-15/"
DEAL_URL = "https://www.cnbc.com/2026/09/15/apple-nvidia-supply-deal.html"
OWN_URL = "https://www.businesswire.com/news/home/{symbol}-update"
SHARED_HEADLINE = "US widens its review of tariffs on imported chips"
PASS = {"passed": True, "violations": [], "summary": "Compliant."}


def theme_fail(field: str = "themes[0].text") -> dict:
    return {
        "passed": False,
        "violations": [
            {
                "rule": "prediction_as_fact",
                "field": field,
                "excerpt": "linked",
                "explanation": "Reads as a call.",
            }
        ],
        "summary": "Theme wording.",
    }


def ticker_digest(symbol: str, *, deal: bool) -> TickerDigest:
    sources = [
        Source(
            id=0,
            title=f"{symbol} update",
            url=OWN_URL.format(symbol=symbol.lower()),
            publisher="Business Wire",
        ),
        Source(id=1, title="Chip tariff review", url=TARIFF_URL, publisher="Reuters"),
        Source(id=2, title="Supply deal", url=DEAL_URL, publisher="CNBC"),
    ]
    company = [SectionItem(headline=f"{symbol} files an update", summary="Routine.", importance=2, category="news",
                           source_ids=[0])]  # fmt: skip
    if deal:
        company.append(
            SectionItem(
                headline=f"{symbol} named in a supply deal",
                summary="A deal.",
                importance=4,
                category="news",
                source_ids=[2],
            )  # fmt: skip
        )
    sector = [
        SectionItem(
            headline=f"Tariff review covers {symbol}'s chips",
            summary="The review widened.",
            importance=3,
            category="sector",
            link_to_company=f"{symbol} imports chips.",
            source_ids=[1],
        )  # fmt: skip
    ]
    return TickerDigest(
        symbol=symbol, headline=f"{symbol} news", materiality=4 if deal else 3, price_context="", developments=[],
        upcoming=[], sources=sources, sections=Sections(company=company, sector=sector, macro=[], commentary=[]),
    )  # fmt: skip


def themed_storage(email: str = FOUNDER) -> tuple[InMemoryStorage, object]:
    """AAPL and NVDA share a supply-deal article; AAPL, NVDA and TSM share the sector tariff item; MSFT is quiet."""
    prof = profile(email=email, questionnaire={"experience": "beginner"})
    symbols = ["AAPL", "MSFT", "NVDA", "TSM"]
    storage = InMemoryStorage.from_dict(
        {
            "profiles": [prof.model_dump(mode="json")],
            "securities": [{"symbol": s, "name": s, "type": "stock"} for s in symbols],
            "holdings": [{"user_id": prof.user_id, "symbol": s, "shares": 10} for s in symbols],
        }
    )
    for s in symbols:
        storage.upsert_raw_ticker_data(
            RUN_DATE,
            RawTickerData(symbol=s, quote=Quote(price=100.0, prev_close=100.0, change_pct=0, as_of="")),
        )
    for s in ("AAPL", "NVDA", "TSM"):
        storage.upsert_ticker_digest(
            RUN_DATE,
            ticker_digest(s, deal=s != "TSM"),
            model="claude-opus-5",
            input_tokens=1,
            output_tokens=1,
        )
    quiet = TickerDigest(symbol="MSFT", headline="Quiet", materiality=0, price_context="", developments=[],
                         upcoming=[], sources=[])  # fmt: skip
    storage.upsert_ticker_digest(RUN_DATE, quiet, model=None, input_tokens=None, output_tokens=None)
    storage.upsert_market_digest(RUN_DATE, market_digest(), model="claude-opus-5")
    sector = SectorDigest(
        sic_code="3674",
        items=[
            SharedItem(
                headline=SHARED_HEADLINE,
                summary="Wider review.",
                category="sector",
                source_ids=[0],
                importance=4,
            )
        ],  # fmt: skip
        sources=[Source(id=0, title="Chip tariff review", url=TARIFF_URL, publisher="Reuters")],
    )
    storage.upsert_sector_digest(RUN_DATE, sector, model="claude-sonnet-5")
    return storage, prof


def preview() -> dict:
    return {"themes_founder_preview": True, "admin_emails": f"Someone@example.com, {FOUNDER.upper()}"}


def output(**overrides) -> ComposerOutput:
    data = {
        "title": "ignored",
        "intro": "Chipmakers had news.",
        "market": MarketSection(summary="Futures were little changed.", source_urls=[MARKET_URL]),
        "email_teaser": "Something new today for AAPL, NVDA and TSM.",
        "sms_text": "Chipmakers had news.",
        "learning_note": None,
        "item_rewrites": [],
    }
    return ComposerOutput(**(data | overrides))


def holding(symbol: str, *items: tuple[str, str, int]) -> BriefHolding:
    """items: (section, url, importance)."""
    sections: dict[str, list[BriefSectionItem]] = {
        k: [] for k in ("company", "sector", "macro", "commentary")
    }
    for key, url, importance in items:
        sections[key].append(
            BriefSectionItem(
                headline=f"{symbol} {key} item",
                summary="",
                importance=importance,
                category="news",
                source_urls=[url],
            )  # fmt: skip
        )
    return BriefHolding(symbol=symbol, materiality=3, coverage="full", sections=sections)


# --- AC1-AC2: candidates and lines come from code ---------------------------------------------------------------


def test_themes_rank_by_holdings_touched_and_use_the_shared_headline() -> None:
    storage, prof = themed_storage()
    ctx = context_for(storage, prof, RUN_DATE, make_settings(**preview()))
    tariff, deal = ctx.themes

    assert tariff.text == f"Today's story “{SHARED_HEADLINE}” mentions AAPL, NVDA and TSM"
    assert tariff.symbols == ["AAPL", "NVDA", "TSM"]  # MSFT (quiet) is never named
    assert tariff.refs == ["AAPL.sector.0", "NVDA.sector.0", "TSM.sector.0"]
    assert tariff.source_urls == [TARIFF_URL]
    # No shared item cites the deal article: the highest-rated item's digest headline is used.
    assert deal.text == "Today's story “AAPL named in a supply deal” mentions AAPL and NVDA"
    assert deal.refs == ["AAPL.company.0", "NVDA.company.0"]  # the 4/5 deal item sorts first in Company
    assert all(len(t.text) <= THEME_MAX_CHARS for t in ctx.themes)
    assert not any("your" in t.text.lower() or "linked" in t.text for t in ctx.themes)  # THM-004 template


def test_no_shared_source_means_no_theme() -> None:
    a = holding("AAPL", ("company", "https://www.cnbc.com/2026/09/15/apple-story.html", 5))
    b = holding("NVDA", ("company", "https://www.cnbc.com/2026/09/15/nvidia-story.html", 5))
    assert build_themes([a, b]) == []


@pytest.mark.parametrize(
    "url",
    [
        "https://www.federalreserve.gov/",
        "https://federalreserve.gov",
        "https://www.cnbc.com/markets/",
        "https://www.reuters.com/world/news",
        "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0000320193&type=8-K",
        # QA THM-010: hyphenated hub pages and hub/topic/live/quote pages.
        "https://www.cnbc.com/world-markets/",
        "https://www.marketwatch.com/stock-market-news",
        "https://www.reuters.com/markets/stock-market/",
        "https://www.nasdaq.com/market-activity/stocks/aapl",
        "https://www.investing.com/news/latest-news",
        "https://www.axios.com/hub/chips-act",
        "https://www.cnbc.com/topic/semiconductors-2026",
        "https://www.cnbc.com/live/2026/09/16/stock-market-today",
        "https://finance.yahoo.com/quote/AAPL/",
    ],
)
def test_sites_section_pages_and_edgar_company_pages_never_link_holdings(url: str) -> None:
    """QA THM-001: a site, section or company page says nothing about one story."""
    a = holding("AAPL", ("sector", url, 3))
    b = holding("NVDA", ("sector", url, 3))
    assert url_key(url) is None
    assert build_themes([a, b]) == []


@pytest.mark.parametrize(
    "url",
    [
        "https://www.cnbc.com/tech/apple-earnings",
        "https://www.reuters.com/markets/us/apple-nvidia-deal",
        "https://techcrunch.com/2026/09/16/chip-tariffs/",
    ],
)
def test_article_slugs_under_hub_sections_still_count(url: str) -> None:
    assert url_key(url) is not None
    assert len(build_themes([holding("AAPL", ("sector", url, 3)), holding("NVDA", ("sector", url, 3))])) == 1


def test_different_finnhub_articles_are_different_stories() -> None:
    """QA THM-001 probe: Finnhub's ?id= names the article, so three different articles make no theme."""
    hs = [
        holding(s, ("company", f"https://finnhub.io/api/news?id={h}", 4))
        for s, h in (("AAPL", "a1b2c3"), ("XOM", "d4e5f6"), ("PFE", "0789ab"))
    ]
    assert build_themes(hs) == []
    same = [holding(s, ("company", "https://finnhub.io/api/news?id=a1b2c3", 4)) for s in ("AAPL", "XOM")]
    (theme,) = build_themes(same)
    assert theme.symbols == ["AAPL", "XOM"]


def test_the_same_filing_matches_with_or_without_edgar_leading_zeros() -> None:
    a = holding(
        "AAPL", ("company", "https://www.sec.gov/Archives/edgar/data/0000320193/000032019326000077/a.htm", 3)
    )
    b = holding("NVDA", ("company", "https://sec.gov/Archives/edgar/data/320193/000032019326000077/a.htm", 3))
    assert len(build_themes([a, b])) == 1


@pytest.mark.parametrize(
    "variant",
    [
        "https://www.cnbc.com/2026/09/15/chip-tariffs.html?utm_source=x#top",
        "https://m.cnbc.com/2026/09/15/chip-tariffs.html",
        "https://www.cnbc.com/amp/2026/09/15/chip-tariffs.html",
        "https://amp.cnbc.com/2026/09/15/chip-tariffs.html/",
        "http://CNBC.com/2026/09/15/chip-tariffs.html",
    ],
)
def test_matching_ignores_scheme_www_mobile_amp_tracking_fragment_and_slash(variant: str) -> None:
    """QA THM-007: one article's copies match; the rest of the query still counts (THM-001)."""
    url = "https://www.cnbc.com/2026/09/15/chip-tariffs.html"
    (theme,) = build_themes([holding("AAPL", ("sector", url, 3)), holding("NVDA", ("sector", variant, 3))])
    assert theme.symbols == ["AAPL", "NVDA"] and theme.source_urls == [url]
    assert url_key(url + "?page=2") != url_key(url)


def test_at_most_two_themes_ranked_by_count_then_importance() -> None:
    u = "https://www.cnbc.com/2026/09/15/{}"
    hs = [
        holding("A", ("company", u.format("pair-high"), 5), ("sector", u.format("trio"), 1)),
        holding(
            "B",
            ("company", u.format("pair-high"), 5),
            ("sector", u.format("trio"), 1),
            ("company", u.format("pair-low"), 2),
        ),  # fmt: skip
        holding("C", ("sector", u.format("trio"), 1), ("company", u.format("pair-low"), 2)),
        holding("D", ("company", u.format("pair-mid"), 3)),
        holding("E", ("company", u.format("pair-mid"), 3)),
        holding("F"),
    ]
    themes = build_themes(hs)
    assert [t.symbols for t in themes] == [["A", "B", "C"], ["A", "B"]]  # count, then importance 5 > 3 > 2


def test_two_sources_of_one_shared_item_make_one_theme() -> None:
    a = holding("AAPL", ("sector", "https://www.cnbc.com/2026/09/15/one", 3))
    b = holding("NVDA", ("sector", "https://www.cnbc.com/2026/09/15/one", 3))
    a.sections["sector"][0].source_urls.append("https://www.axios.com/2026/09/15/two")
    b.sections["sector"][0].source_urls.append("https://www.axios.com/2026/09/15/two")
    (theme,) = build_themes([a, b])
    assert theme.source_urls == [
        "https://www.axios.com/2026/09/15/two",
        "https://www.cnbc.com/2026/09/15/one",
    ]


def test_market_wide_and_whole_portfolio_stories_are_skipped() -> None:
    """QA THM-005: macro-only items, the day's shared macro items, and stories on every holding of a reader with 4+."""
    fed = "https://www.federalreserve.gov/newsevents/pressreleases/monetary20260916a.htm"
    macro_only = [holding(s, ("macro", fed, 4)) for s in ("AAPL", "NVDA")]
    assert build_themes(macro_only) == []

    wire = "https://www.cnbc.com/2026/09/16/stocks-close-mixed.html"
    shared = SharedContext(macro_items=[{"headline": "Stocks close mixed", "source_urls": [wire]}])
    on_sector = [holding(s, ("sector", wire, 3)) for s in ("AAPL", "NVDA")]
    assert build_themes(on_sector, shared) == [] and len(build_themes(on_sector)) == 1

    story = "https://www.cnbc.com/2026/09/16/chip-review.html"
    four = [holding(s, ("sector", story, 3)) for s in ("AAPL", "AMD", "NVDA", "TSM")]
    assert build_themes(four) == []  # every one of 4 holdings: a portfolio-wide statement
    assert len(build_themes([*four, holding("MSFT")])) == 1  # 4 of 5 is fine
    assert len(build_themes(four[:3])) == 1  # all 3 of 3 is fine (fewer than 4 holdings)


def test_long_lines_are_trimmed_and_many_holdings_summarized() -> None:
    text = theme_text(["A", "B", "C", "D", "E", "F"], "A very long headline " * 12)
    assert text.startswith("Today's story “A very long headline")
    assert text.endswith("...” mentions A, B, C, D and 2 more")
    assert len(text) <= THEME_MAX_CHARS
    assert theme_text(["A", "B"], "x") == "Today's story “x” mentions A and B"


def test_a_line_that_fails_the_word_check_is_skipped_for_the_next_candidate() -> None:
    bad, ok = "https://www.cnbc.com/2026/09/15/bad", "https://www.cnbc.com/2026/09/15/ok"
    a = holding("AAPL", ("company", bad, 5), ("sector", ok, 2))
    b = holding("NVDA", ("company", bad, 5), ("sector", ok, 2))
    a.sections["company"][0].headline = "Chip stocks could fall on tariffs"
    (theme,) = build_themes([a, b])
    assert theme.refs == ["AAPL.sector.0", "NVDA.sector.0"]


@pytest.mark.parametrize(
    "headline",
    [
        "Chip stocks could fall on today's tariff review",
        "Worth reviewing your exposure to the tariff review",
        "Tariffs are a headwind for chipmakers",
        "Good news for chip investors",
        "You should sell AAPL before the tariff review",
        "AAPL and NVDA look bearish after the tariff review",
        # QA THM-004: rating, action and target words in a headline.
        "Analysts downgrade chipmakers to sell",
        "Is it time to sell Nvidia?",
        "Why investors should buy the dip in chips",
        "Morgan Stanley upgrades Apple to Buy, sees 20% upside",
        "Tech stocks set to tumble",
        "Investors should brace for more losses",
        "Goldman raises its Nvidia price target",
        "Analyst initiates TSMC at Overweight",
        "Nvidia keeps its Buy rating at Jefferies",
    ],
)
def test_theme_word_check_rejects_predictions_ratings_judgements_and_advice(headline: str) -> None:
    """NFR4-style adversarial cases for theme lines (AC3); the check runs on the whole line, headline included."""
    assert theme_problems(theme_text(["AAPL", "NVDA"], headline))


@pytest.mark.parametrize(
    "headline",
    [
        SHARED_HEADLINE,
        "Apple and Nvidia sign a supply deal",
        "TSMC raises capital spending to $40 billion",
        "Commerce Department cuts export licenses for chip tools",
        "Apple, Nvidia named in Senate hearing on AI chips",
    ],
)
def test_plain_news_passes_the_word_check(headline: str) -> None:
    assert theme_problems(theme_text(["AAPL", "NVDA", "TSM"], headline)) == []


# --- The switch (F30) ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("email", "settings", "expected"),
    [
        (FOUNDER, {}, False),  # off by default
        (FOUNDER, preview(), True),
        ("user@example.com", preview(), False),  # the preview is for ADMIN_EMAILS only
        ("user@example.com", {"themes_enabled": True}, True),
        (FOUNDER, {"themes_founder_preview": True}, False),  # no ADMIN_EMAILS, nobody previews
    ],
)
def test_themes_follow_the_switches(email: str, settings: dict, expected: bool) -> None:
    storage, prof = themed_storage(email)
    brief = finalize_brief(output(), context_for(storage, prof, RUN_DATE, make_settings(**settings)))
    assert bool(brief.themes) is expected
    assert ("themes" in brief.model_dump(mode="json")) is expected


async def test_switch_off_leaves_the_brief_and_the_prompts_unchanged() -> None:
    storage, prof = themed_storage()
    seen: list[str] = []

    def handler(req, tag):
        seen.append(req.user + req.system)
        return output().model_dump(mode="json")

    await compose(storage, FakeLLM(handler), make_settings(), RUN_DATE, [prof], use_batch=False)
    off = storage.get_brief(USER_ID, RUN_DATE).items
    await compose(
        storage, FakeLLM(handler), make_settings(**preview()), RUN_DATE, [prof], use_batch=False, force=True
    )
    on = storage.get_brief(USER_ID, RUN_DATE).items

    assert "themes" not in off
    assert {k: v for k, v in on.items() if k != "themes"} == off  # themes add one key and change nothing else
    assert len(on["themes"]) == 2
    assert seen[0] == seen[1]  # no new model call and no extra prompt tokens (AC2: built by code)


def test_rewordings_never_change_a_theme() -> None:
    storage, prof = themed_storage()
    ctx = context_for(storage, prof, RUN_DATE, make_settings(**preview()))
    rewrite = {"ref": "AAPL.sector.0", "headline": "Reworded", "summary": "Reworded."}
    brief = finalize_brief(output(item_rewrites=[rewrite]), ctx)
    assert brief.holdings[0].sections["sector"][0].headline == "Reworded"
    assert brief.themes == ctx.themes


# --- AC3: reviewer checks ---------------------------------------------------------------------------------------


def test_precheck_passes_code_built_themes_and_catches_tampering() -> None:
    storage, prof = themed_storage()
    ctx = context_for(storage, prof, RUN_DATE, make_settings(**preview()))
    brief = finalize_brief(output(), ctx)
    assert precheck(brief, ctx) == []

    wrong = brief.model_copy(deep=True)
    wrong.themes[0].symbols = ["AAPL", "NVDA"]
    assert [v.field for v in precheck(wrong, ctx)] == ["themes[0]"]

    worded = brief.model_copy(deep=True)
    worded.themes[0].text = "3 of your holdings (AAPL, NVDA, TSM) could fall on the tariff review"
    assert {v.field for v in precheck(worded, ctx)} >= {"themes[0]", "themes[0].text"}

    dangling = brief.model_copy(deep=True)
    dangling.themes[1].refs = ["AAPL.company.7", "NVDA.company.0"]
    assert any(v.rule == "missing_source" for v in precheck(dangling, ctx))


def test_review_request_adds_theme_rules_only_when_the_brief_has_themes() -> None:
    storage, prof = themed_storage()
    on_ctx = context_for(storage, prof, RUN_DATE, make_settings(**preview()))
    off_ctx = context_for(storage, prof, RUN_DATE, make_settings())
    with_themes = review_request(finalize_brief(output(), on_ctx), on_ctx, make_settings())
    without = review_request(finalize_brief(output(), off_ctx), off_ctx, make_settings())
    assert THEME_REVIEW_RULES in with_themes.user and '"themes"' in with_themes.user
    assert "<theme_rules>" not in without.user and "linked to the same story" not in without.user
    assert with_themes.system == without.system == REVIEWER_SYSTEM_FORMAT_ONLY


# --- AC4: a failing theme is removed, never a reason to hold the brief ---------------------------------------------


def _stored(settings) -> tuple[InMemoryStorage, object]:
    storage, prof = themed_storage()
    brief = finalize_brief(output(), context_for(storage, prof, RUN_DATE, settings))
    assert brief.themes
    storage.upsert_brief(USER_ID, RUN_DATE, title=brief.title, items=brief.model_dump(mode="json"))
    return storage, prof


def _router(reviews: list, rewrite: dict | None = None):
    it = iter(reviews)

    def handler(req, tag):
        if req.system.endswith(REWRITE_INSTRUCTIONS):
            assert rewrite is not None, "no rewrite expected"
            return rewrite
        return next(it)

    return handler


async def test_a_theme_only_failure_removes_the_theme_without_a_rewrite_call() -> None:
    settings = make_settings(**preview())
    storage, prof = _stored(settings)
    llm = FakeLLM(_router([theme_fail(), PASS]))

    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}

    assert [t.split(":")[0] for t in llm.tags()] == ["review", "re-review"]
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert record.status == "ready" and "themes" not in record.items
    assert record.review_notes["themes_removed"] is True
    assert "linked to the same story" not in record.html


async def test_a_theme_still_failing_on_the_re_review_is_removed_and_the_rest_re_reviewed() -> None:
    settings = make_settings(**preview())
    storage, prof = _stored(settings)
    mixed = theme_fail()
    mixed["violations"].append(
        {"rule": "timing_call", "field": "intro", "excerpt": "now", "explanation": "Timing."}
    )
    rewrite = output(intro="Chipmakers were in the news.").model_dump(mode="json")
    # First review: intro + theme fail (the theme is removed and the intro rebuilt by code, Story 4.14); re-review
    # passes.
    llm = FakeLLM(_router([mixed, PASS], rewrite))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert "themes" not in storage.get_brief(USER_ID, RUN_DATE).items

    # The theme passes the first review alongside an intro problem, then fails the re-review alone.
    storage, prof = _stored(settings)
    intro_only = {"passed": False, "violations": [mixed["violations"][1]], "summary": "Timing."}
    llm = FakeLLM(_router([intro_only, theme_fail("themes[1].text"), PASS], rewrite))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert [t.split(":")[0] for t in llm.tags()] == ["review", "re-review", "final-review"]
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert "themes" not in record.items and record.review_notes["third"]["passed"] is True


@pytest.mark.parametrize(
    "violation",
    [
        {"field": "theme[0]", "excerpt": "mentions"},  # QA THM-002: the singular field name
        {"field": "Themes[1].text", "excerpt": "mentions"},
    ],
)
async def test_a_violation_naming_a_theme_removes_it_without_a_rewrite(violation: dict) -> None:
    settings = make_settings(**preview())
    storage, prof = _stored(settings)
    fail = {
        "passed": False,
        "violations": [{"rule": "other", "explanation": "x"} | violation],
        "summary": "x",
    }
    llm = FakeLLM(_router([fail, PASS]))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert [t.split(":")[0] for t in llm.tags()] == ["review", "re-review"]  # no rewrite call
    assert "themes" not in storage.get_brief(USER_ID, RUN_DATE).items


def _fail(field: str, excerpt: str) -> dict:
    v = {"rule": "other", "field": field, "excerpt": excerpt, "explanation": "x"}
    return {"passed": False, "violations": [v], "summary": "x"}


async def test_an_item_problem_quoting_the_theme_headline_drops_the_item_not_every_theme() -> None:
    """QA THM-009: the deal theme's headline is AAPL's item headline; a ref-style item field is an item problem. Since
    Story 4.14 the item is dropped by code (no rewrite); only the theme citing that section goes with it. (Story 4.15's
    item rewrite is switched off here.)"""
    settings = make_settings(**preview(), review_item_rewrite_enabled=False)
    storage, prof = _stored(settings)
    llm = FakeLLM(_router([_fail("AAPL.company.0.headline", "AAPL named in a supply deal"), PASS]))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert [t.split(":")[0] for t in llm.tags()] == ["review", "re-review"]
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert [d["headline"] for d in record.review_notes["dropped"]] == ["AAPL named in a supply deal"]
    assert [t["text"] for t in record.items["themes"]] == [
        f"Today's story “{SHARED_HEADLINE}” mentions AAPL, NVDA and TSM"
    ]


async def test_an_intro_problem_quoting_a_theme_word_removes_the_theme_and_rebuilds_the_intro() -> None:
    """QA THM-009: "tariffs" is in the intro and in a theme; the theme goes, and (Story 4.14) the intro is rebuilt by
    code instead of rewritten."""
    settings = make_settings(**preview())
    storage, prof = _stored(settings)
    llm = FakeLLM(_router([_fail("intro", "tariffs"), PASS]))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert [t.split(":")[0] for t in llm.tags()] == ["review", "re-review"]
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert "themes" not in record.items and record.review_notes["themes_removed"] is True
    assert record.items["intro"] == "Today's brief has news on AAPL, NVDA and TSM."


def test_an_item_violation_quoting_a_theme_headline_is_not_a_theme_violation() -> None:
    theme = BriefTheme(text="Today's story “X” mentions A and B", symbols=["A", "B"], refs=[], source_urls=[])
    item = Violation(
        rule="other", field="holdings[A].sections.company[0].headline", excerpt="X", explanation="x"
    )
    assert not is_theme_violation(item, [theme])
    assert not is_theme_violation(item.model_copy(update={"field": "A.company.0.headline"}), [theme])
    assert is_theme_violation(item.model_copy(update={"field": "theme"}), [theme])


async def test_a_theme_missing_at_review_is_not_a_violation() -> None:
    """QA THM-003: a brief composed with the switch off and reviewed after it was turned on passes with no rewrite."""
    storage, prof = themed_storage()
    brief = finalize_brief(output(), context_for(storage, prof, RUN_DATE, make_settings()))
    storage.upsert_brief(USER_ID, RUN_DATE, title=brief.title, items=brief.model_dump(mode="json"))
    settings = make_settings(**preview())
    assert precheck(brief, context_for(storage, prof, RUN_DATE, settings)) == []
    llm = FakeLLM(_router([PASS]))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "passed"}
    assert [t.split(":")[0] for t in llm.tags()] == ["review"]
    assert "themes" not in storage.get_brief(USER_ID, RUN_DATE).items


async def test_a_theme_left_over_after_the_switch_is_turned_off_is_removed_without_a_rewrite() -> None:
    storage, prof = _stored(make_settings(**preview()))
    llm = FakeLLM(_router([PASS]))  # the pre-check finds the stale theme; Story 4.15: code removes it before the review
    assert await review(storage, llm, make_settings(), RUN_DATE, [prof], use_batch=False) == {
        USER_ID: "rewritten"
    }
    assert [t.split(":")[0] for t in llm.tags()] == ["review"]
    assert "themes" not in storage.get_brief(USER_ID, RUN_DATE).items


async def test_other_failures_still_flag_the_brief_as_before() -> None:
    settings = make_settings(**preview())
    storage, prof = _stored(settings)
    timing = {"passed": False, "violations": [{"rule": "timing_call", "field": "intro", "excerpt": "now",
                                                "explanation": "Timing."}], "summary": "Timing."}  # fmt: skip
    # Round 1 rebuilds the intro by code; the same objection to the code-built intro gets the one rewrite (Story 4.15:
    # in any round), whose intro is rebuilt again; the fourth and last round still objects, so the brief is held.
    llm = FakeLLM(_router([timing] * 4, output().model_dump(mode="json")))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "flagged"}
    tags = [t.split(":")[0] for t in llm.tags()]
    assert tags == ["review", "re-review", "rewrite", "final-review", "final-review"]


# --- AC5: where it shows ----------------------------------------------------------------------------------------


def test_the_first_theme_leads_the_email() -> None:
    storage, prof = themed_storage()
    brief = finalize_brief(output(), context_for(storage, prof, RUN_DATE, make_settings(**preview())))
    rendered = render_brief(brief, prof, RUN_DATE, make_settings())
    first = brief.themes[0].text
    assert first in rendered.text and str(escape(first)) in rendered.html
    # QA THM-006: the source is linked after the line.
    assert f"{first}\nSource: {TARIFF_URL}" in rendered.text
    assert (
        f'<a href="{TARIFF_URL}" style="color:#2f5d8a;text-decoration:underline;">reuters.com</a>'
        in rendered.html
    )
    assert rendered.text.index(first) < rendered.text.index("Something new today for AAPL")
    assert brief.themes[1].text not in rendered.text  # the email carries one line
    plain = render_brief(
        Brief.model_validate(brief.model_dump(exclude={"themes"})), prof, RUN_DATE, make_settings()
    )
    assert "Today's story" not in plain.text and "Today&#39;s story" not in plain.html


def test_compose_request_is_the_same_with_themes_on() -> None:
    storage, prof = themed_storage()
    on = context_for(storage, prof, RUN_DATE, make_settings(**preview()))
    off = context_for(storage, prof, RUN_DATE, make_settings())
    assert compose_request(on, make_settings()).user == compose_request(off, make_settings()).user
