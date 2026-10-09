"""Story 11.1: connect-the-dots themes, built by code behind the THEMES_* switches (docs/CONTRACTS.md#themes)."""

import pytest

from research.agents.composer import compose, compose_request, context_for, finalize_brief
from research.agents.reviewer import (
    REVIEWER_SYSTEM_FORMAT_ONLY,
    REWRITE_INSTRUCTIONS,
    THEME_REVIEW_RULES,
    precheck,
    review,
    review_request,
)
from research.agents.themes import THEME_MAX_CHARS, build_themes, theme_text, url_key
from research.db import InMemoryStorage
from research.deliver.render import render_brief
from research.models import (
    Brief,
    BriefHolding,
    BriefSectionItem,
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

    assert (
        tariff.text
        == f"3 of your holdings (AAPL, NVDA, TSM) are linked to the same story today: {SHARED_HEADLINE}"
    )
    assert tariff.symbols == ["AAPL", "NVDA", "TSM"]  # MSFT (quiet) is never named
    assert tariff.refs == ["AAPL.sector.0", "NVDA.sector.0", "TSM.sector.0"]
    assert tariff.source_urls == [TARIFF_URL]
    # No shared item cites the deal article: the highest-rated item's digest headline is used.
    assert (
        deal.text
        == "2 of your holdings (AAPL, NVDA) are linked to the same story today: AAPL named in a supply deal"
    )
    assert deal.refs == ["AAPL.company.0", "NVDA.company.0"]  # the 4/5 deal item sorts first in Company
    assert all(len(t.text) <= THEME_MAX_CHARS for t in ctx.themes)


def test_no_shared_source_means_no_theme() -> None:
    a = holding("AAPL", ("company", "https://www.cnbc.com/a", 5))
    b = holding("NVDA", ("company", "https://www.cnbc.com/b", 5))
    assert build_themes([a, b]) == []


def test_a_bare_site_address_never_links_holdings() -> None:
    a = holding("AAPL", ("macro", "https://www.federalreserve.gov/", 3))
    b = holding("NVDA", ("macro", "https://federalreserve.gov", 3))
    assert url_key("https://www.federalreserve.gov/") is None
    assert build_themes([a, b]) == []


def test_matching_ignores_case_www_query_fragment_and_trailing_slash() -> None:
    a = holding("AAPL", ("sector", "https://www.Reuters.com/x/story/?utm=1", 3))
    b = holding("NVDA", ("sector", "https://reuters.com/x/story#top", 3))
    (theme,) = build_themes([a, b])
    assert theme.symbols == ["AAPL", "NVDA"] and theme.source_urls == [
        "https://www.Reuters.com/x/story/?utm=1"
    ]


def test_at_most_two_themes_ranked_by_count_then_importance() -> None:
    u = "https://www.cnbc.com/{}"
    hs = [
        holding("A", ("company", u.format("pair-high"), 5), ("sector", u.format("trio"), 1)),
        holding(
            "B",
            ("company", u.format("pair-high"), 5),
            ("sector", u.format("trio"), 1),
            ("macro", u.format("pair-low"), 2),
        ),  # fmt: skip
        holding("C", ("sector", u.format("trio"), 1), ("macro", u.format("pair-low"), 2)),
        holding("D", ("company", u.format("pair-mid"), 3)),
        holding("E", ("company", u.format("pair-mid"), 3)),
    ]
    themes = build_themes(hs)
    assert [t.symbols for t in themes] == [
        ["A", "B", "C"],
        ["A", "B"],
    ]  # count first, then importance 5 > 3 > 2


def test_two_sources_of_one_shared_item_make_one_theme() -> None:
    a = holding("AAPL", ("macro", "https://www.cnbc.com/one", 3))
    b = holding("NVDA", ("macro", "https://www.cnbc.com/one", 3))
    a.sections["macro"][0].source_urls.append("https://www.axios.com/two")
    b.sections["macro"][0].source_urls.append("https://www.axios.com/two")
    (theme,) = build_themes([a, b])
    assert theme.source_urls == ["https://www.axios.com/two", "https://www.cnbc.com/one"]


def test_long_lines_are_trimmed_and_many_holdings_summarized() -> None:
    text = theme_text(["A", "B", "C", "D", "E", "F"], "A very long headline " * 12)
    assert text.startswith("6 of your holdings (A, B, C, D and 2 more) are linked to the same story today: ")
    assert len(text) <= THEME_MAX_CHARS and text.endswith("...")


def test_a_line_that_fails_the_word_check_is_skipped_for_the_next_candidate() -> None:
    a = holding("AAPL", ("company", "https://www.cnbc.com/bad", 5), ("macro", "https://www.cnbc.com/ok", 2))
    b = holding("NVDA", ("company", "https://www.cnbc.com/bad", 5), ("macro", "https://www.cnbc.com/ok", 2))
    a.sections["company"][0].headline = "Chip stocks could fall on tariffs"
    (theme,) = build_themes([a, b])
    assert theme.refs == ["AAPL.macro.0", "NVDA.macro.0"]


@pytest.mark.parametrize(
    "text",
    [
        "3 of your holdings (AAPL, NVDA, TSM) could fall on today's tariff review",
        "Worth reviewing your exposure: 3 holdings are in today's tariff review",
        "Tariffs are a headwind for 3 of your holdings",
        "Good news for AAPL and NVDA holders",
        "You should sell AAPL before the tariff review",
        "AAPL and NVDA look bearish after the tariff review",
    ],
)
def test_theme_word_check_rejects_predictions_judgements_and_advice(text: str) -> None:
    """NFR4-style adversarial cases for theme lines (AC3)."""
    assert theme_problems(text)


def test_the_template_itself_passes_the_word_check() -> None:
    assert theme_problems(theme_text(["AAPL", "NVDA", "TSM"], SHARED_HEADLINE)) == []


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


async def test_a_theme_still_failing_after_the_rewrite_is_removed_and_the_rest_re_reviewed() -> None:
    settings = make_settings(**preview())
    storage, prof = _stored(settings)
    mixed = theme_fail()
    mixed["violations"].append(
        {"rule": "timing_call", "field": "intro", "excerpt": "now", "explanation": "Timing."}
    )
    rewrite = output(intro="Chipmakers were in the news.").model_dump(mode="json")
    # First review: intro + theme fail (the theme is removed by code, the intro rewritten); re-review passes.
    llm = FakeLLM(_router([mixed, PASS], rewrite))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert "themes" not in storage.get_brief(USER_ID, RUN_DATE).items

    # The theme passes the first review alongside an intro problem, then fails the re-review alone.
    storage, prof = _stored(settings)
    intro_only = {"passed": False, "violations": [mixed["violations"][1]], "summary": "Timing."}
    llm = FakeLLM(_router([intro_only, theme_fail("themes[1].text"), PASS], rewrite))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert [t.split(":")[0] for t in llm.tags()] == ["review", "rewrite", "re-review", "theme-review"]
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert "themes" not in record.items and record.review_notes["third"]["passed"] is True


async def test_other_failures_still_flag_the_brief_as_before() -> None:
    settings = make_settings(**preview())
    storage, prof = _stored(settings)
    timing = {"passed": False, "violations": [{"rule": "timing_call", "field": "intro", "excerpt": "now",
                                                "explanation": "Timing."}], "summary": "Timing."}  # fmt: skip
    llm = FakeLLM(_router([timing, timing], output().model_dump(mode="json")))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "flagged"}


# --- AC5: where it shows ----------------------------------------------------------------------------------------


def test_the_first_theme_leads_the_email() -> None:
    storage, prof = themed_storage()
    brief = finalize_brief(output(), context_for(storage, prof, RUN_DATE, make_settings(**preview())))
    rendered = render_brief(brief, prof, RUN_DATE, make_settings())
    first = brief.themes[0].text
    assert first in rendered.text and first in rendered.html
    assert rendered.text.index(first) < rendered.text.index("Something new today for AAPL")
    assert brief.themes[1].text not in rendered.text  # the email carries one line
    plain = render_brief(
        Brief.model_validate(brief.model_dump(exclude={"themes"})), prof, RUN_DATE, make_settings()
    )
    assert "linked to the same story" not in plain.text + plain.html


def test_compose_request_is_the_same_with_themes_on() -> None:
    storage, prof = themed_storage()
    on = context_for(storage, prof, RUN_DATE, make_settings(**preview()))
    off = context_for(storage, prof, RUN_DATE, make_settings())
    assert compose_request(on, make_settings()).user == compose_request(off, make_settings()).user
