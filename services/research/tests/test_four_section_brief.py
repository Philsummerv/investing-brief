"""Story 4.11: the four-section brief built by code, the commentary gate (FR44), and the reviewer checks (FR20)."""

import pytest

from research.agents.composer import _rewritten, build_context, compose, context_for, finalize_brief
from research.agents.reviewer import precheck
from research.agents.ticker_analyst import degraded_digest
from research.db import InMemoryStorage
from research.models import (
    BriefSectionItem,
    ComposerOutput,
    Fundamentals,
    MarketSection,
    NewsItem,
    SectionItem,
    Sections,
    Source,
    TickerDigest,
)
from tests.helpers import (
    MARKET_URL,
    REUTERS_URL,
    RUN_DATE,
    USER_ID,
    FakeLLM,
    make_settings,
    profile,
    seeded_storage,
)

FOUNDER = "founder@example.com"
VIEW_URL = "https://www.marketwatch.com/story/analyst-view-apple"
FED_URL = "https://apnews.com/article/fed-holds-rates"
FIGURES = Fundamentals(pe_ratio=35.1, eps_ttm=6.59, as_of="2026-09-16", source="finnhub")


def item(headline: str, importance: int | None, src: int = 0, **extra) -> SectionItem:
    return SectionItem(
        headline=headline, summary=f"{headline}.", importance=importance, category=extra.pop("category", "news"),
        source_ids=[src], **extra,
    )  # fmt: skip


def four_section_digest(symbol: str = "AAPL") -> TickerDigest:
    sections = Sections(
        company=[
            item("Files 8-K", 1, category="filing"),
            item("Expands buyback", 3, published_at="2026-09-15"),
        ],
        sector=[],
        macro=[item("Fed holds rates", 2, 2, category="macro", link_to_company="It issues bonds.")],
        commentary=[item("Analyst upgrade", 5, 1, category="analyst", attribution="MarketWatch")],
    )
    return TickerDigest(
        symbol=symbol, headline=f"{symbol} news", materiality=5, price_context="", developments=[], upcoming=[],
        sources=[
            Source(id=0, title="Reuters", url=REUTERS_URL, publisher="Reuters"),
            Source(id=1, title="View", url=VIEW_URL, publisher="MarketWatch"),
            Source(id=2, title="Fed", url=FED_URL, publisher="AP"),
        ],
        sections=sections, fundamentals=FIGURES,
    )  # fmt: skip


def storage_for(email: str = "user@example.com", **questionnaire) -> tuple[InMemoryStorage, object]:
    prof = profile(email=email, questionnaire={"experience": "beginner", **questionnaire})
    storage = seeded_storage(prof)
    storage.upsert_ticker_digest(
        RUN_DATE, four_section_digest(), model="claude-opus-5", input_tokens=1, output_tokens=1
    )
    return storage, prof


def output(**overrides) -> ComposerOutput:
    data = {
        "title": "ignored",
        "intro": "Apple had news.",
        "market": MarketSection(summary="Futures were little changed.", source_urls=[MARKET_URL]),
        "email_teaser": "Something new today for AAPL.",
        "sms_text": "Apple had news.",
        "learning_note": None,
        "item_rewrites": [],
    }
    return ComposerOutput(**(data | overrides))


def test_holdings_follow_the_contract_while_commentary_is_off() -> None:
    storage, prof = storage_for(FOUNDER)  # admins get no exception (founder decision 2026-10-01)
    ctx = context_for(storage, prof, RUN_DATE, make_settings())
    brief = finalize_brief(output(), ctx)

    aapl, msft = brief.holdings
    assert (aapl.symbol, msft.symbol) == ("AAPL", "MSFT")  # news first, quiet last
    assert list(aapl.sections) == ["company", "sector", "macro", "commentary"]
    assert aapl.sections["commentary"] == []  # the page shows "This part of the brief is coming soon."
    assert [i.headline for i in aapl.sections["company"]] == [
        "Expands buyback",
        "Files 8-K",
    ]  # importance desc
    assert aapl.sections["sector"] == []  # rendered "Nothing new"
    assert aapl.sections["macro"][0].link_to_company == "It issues bonds."
    assert aapl.sections["macro"][0].source_urls == [FED_URL]
    assert aapl.materiality == 3  # the 5/5 commentary item never counts while it's off (FR18)
    assert aapl.coverage == "full" and aapl.fundamentals == FIGURES
    assert msft.coverage == "quiet" and msft.materiality == 0
    assert brief.email_teaser == "Something new today for AAPL."
    # Deprecated fields, derived by code.
    assert [(i.symbol, i.headline, i.materiality) for i in brief.items] == [("AAPL", "Expands buyback", 3)]
    assert brief.quiet_holdings == ["MSFT"]
    assert VIEW_URL not in brief.model_dump_json()


@pytest.mark.parametrize(("email", "enabled"), [(FOUNDER, False), ("user@example.com", False),
                                              (FOUNDER, True), ("user@example.com", True)])  # fmt: skip
def test_commentary_follows_the_flag_for_every_reader(email: str, enabled: bool) -> None:
    storage, prof = storage_for(email)
    settings = make_settings(commentary_section_enabled=enabled)
    brief = finalize_brief(output(), context_for(storage, prof, RUN_DATE, settings))
    aapl = brief.holdings[0]
    assert "commentary" in aapl.sections
    if enabled:
        assert aapl.sections["commentary"][0].attribution == "MarketWatch"
        assert aapl.materiality == 5
    else:
        assert aapl.sections["commentary"] == [] and aapl.materiality == 3


def test_rewrites_change_wording_only_never_code_owned_fields() -> None:
    storage, prof = storage_for(FOUNDER)
    ctx = context_for(storage, prof, RUN_DATE, make_settings(commentary_section_enabled=True))
    rewrites = [
        {"ref": "AAPL.company.0", "headline": "Apple buys back more stock", "summary": "Shorter."},
        {"ref": "AAPL.commentary.0", "headline": "Upgrade", "summary": "A firm raised its rating."},
        {"ref": "NOPE.company.9", "headline": "x", "summary": "y"},
    ]
    brief = finalize_brief(output(item_rewrites=rewrites), ctx)

    digest = four_section_digest()
    urls = {s.id: s.url for s in digest.sources}
    aapl = brief.holdings[0]
    assert aapl.sections["company"][0].headline == "Apple buys back more stock"
    assert aapl.sections["commentary"][0].summary == "A firm raised its rating."
    for key, items in aapl.sections.items():
        expected = sorted(getattr(digest.sections, key), key=lambda i: -(i.importance or 0))
        assert len(items) == len(expected)
        for got, want in zip(items, expected, strict=True):
            assert (got.importance, got.category, got.link_to_company, got.attribution) == (
                want.importance, want.category, want.link_to_company, want.attribution,
            )  # fmt: skip
            assert got.source_urls == [urls[i] for i in want.source_ids]


def test_short_briefs_cap_items_per_section_and_teaser_falls_back_to_code() -> None:
    storage, prof = storage_for(brief_length="short")
    d = four_section_digest()
    d.sections.company.append(item("Third item", 2))
    storage.upsert_ticker_digest(RUN_DATE, d, model="claude-opus-5", input_tokens=1, output_tokens=1)
    brief = finalize_brief(output(email_teaser=""), context_for(storage, prof, RUN_DATE, make_settings()))
    assert len(brief.holdings[0].sections["company"]) == 2
    assert brief.email_teaser.startswith("Something new today for AAPL")
    assert len(brief.email_teaser) <= 400


def test_degraded_and_missing_digests_keep_their_coverage() -> None:
    storage, prof = storage_for()
    raw = storage.get_raw_ticker_data(RUN_DATE)
    limited_raw = raw["AAPL"].model_copy(
        update={"news": [NewsItem(headline="Apple news", source="Reuters", url=REUTERS_URL)]}
    )
    limited, tag = degraded_digest(limited_raw, "AAPL", RUN_DATE, "error")
    storage.upsert_ticker_digest(RUN_DATE, limited, model=tag, input_tokens=None, output_tokens=None)
    del storage.digests[("MSFT", RUN_DATE)]

    brief = finalize_brief(output(), build_context(storage, prof, RUN_DATE, mode="format_only"))

    aapl, msft = brief.holdings
    assert (
        aapl.coverage == "limited" and aapl.sections["company"][0].importance is None
    )  # shown as "Unable to determine accurate importance rating" (D21)
    assert msft.coverage == "unavailable" and all(v == [] for v in msft.sections.values())
    assert brief.items[0].body.startswith("Limited coverage today")


def test_precheck_four_section_rules() -> None:
    storage, prof = storage_for(FOUNDER)
    founder_ctx = context_for(storage, prof, RUN_DATE, make_settings(commentary_section_enabled=True))
    brief = finalize_brief(output(), founder_ctx)
    assert precheck(brief, founder_ctx) == []

    off_ctx = context_for(storage, prof, RUN_DATE, make_settings())  # same brief, flag now off
    assert any("FR44" in v.explanation for v in precheck(brief, off_ctx))

    bad = brief.model_copy(deep=True)
    sections = bad.holdings[0].sections
    sections["macro"][0].link_to_company = ""
    sections["commentary"][0].attribution = " "
    sections["company"][0].importance = 9
    sections["company"][1].source_urls = []
    rules = {v.rule for v in precheck(bad, founder_ctx)}
    assert {"missing_link", "missing_attribution", "importance_framing", "missing_source"} <= rules

    advice = brief.model_copy(deep=True)
    advice.email_teaser = "You should buy AAPL now."
    advice.holdings[0].sections["company"][0].summary = "It is a strong buy."
    fields = {v.field for v in precheck(advice, founder_ctx)}
    assert "email_teaser" in fields and "holdings[AAPL].sections.company[0].summary" in fields


async def test_compose_writes_holdings_and_teaser_with_the_gate() -> None:
    storage, prof = storage_for("user@example.com")
    seen = {}

    def handler(req, tag):
        seen["user"] = req.user
        return output().model_dump(mode="json")

    await compose(storage, FakeLLM(handler), make_settings(), RUN_DATE, [prof], use_batch=False)

    assert "Analyst upgrade" not in seen["user"]  # no commentary tokens while the flag is off
    assert '"ref": "AAPL.company.0"' in seen["user"]
    items = storage.get_brief(USER_ID, RUN_DATE).items
    assert items["email_teaser"] == "Something new today for AAPL."
    assert list(items["holdings"][0]["sections"]) == ["company", "sector", "macro", "commentary"]
    assert items["holdings"][0]["sections"]["commentary"] == []


def test_rewrites_can_fix_link_and_attribution_wording_with_guardrails() -> None:
    """QA S3: links and attributions can be re-worded, but never emptied, moved to another section, or re-credited."""
    storage, prof = storage_for(FOUNDER)
    ctx = context_for(storage, prof, RUN_DATE, make_settings(commentary_section_enabled=True))
    rewrites = [
        {"ref": "AAPL.macro.0", "headline": "Fed holds rates", "summary": "Rates unchanged.",
         "link_to_company": "Apple has bonds outstanding."},
        {"ref": "AAPL.company.0", "headline": "Buyback", "summary": "More buybacks.", "link_to_company": "ignored"},
        {"ref": "AAPL.commentary.0", "headline": "Upgrade", "summary": "A rating change.",
         "attribution": "Someone else"},
    ]  # fmt: skip
    aapl = finalize_brief(output(item_rewrites=rewrites), ctx).holdings[0]
    assert aapl.sections["macro"][0].link_to_company == "Apple has bonds outstanding."
    assert aapl.sections["company"][0].link_to_company == ""  # links only on macro and sector items
    assert aapl.sections["commentary"][0].attribution == "MarketWatch"  # must still name the source

    kept = finalize_brief(
        output(
            item_rewrites=[
                {
                    "ref": "AAPL.commentary.0",
                    "headline": "Upgrade",
                    "summary": "s",
                    "attribution": "MarketWatch analysts",
                }
            ]
        ),  # fmt: skip
        ctx,
    ).holdings[0]
    assert kept.sections["commentary"][0].attribution == "MarketWatch analysts"


async def test_macro_prediction_in_a_link_drops_that_item_and_the_brief_is_not_held() -> None:
    """QA S3 end to end: the reviewer flags a stock prediction in a macro item's link; since Story 4.14 that item is
    dropped by code (no rewrite call); the re-review passes; the brief goes out as "rewritten" without it. (Story 4.15's
    item rewrite is switched off here; tests/test_safe_rewrite.py covers it.)"""
    from research.agents.reviewer import review, reviewer_system

    storage, prof = storage_for(FOUNDER)
    settings = make_settings(review_item_rewrite_enabled=False)
    await compose(storage, FakeLLM(lambda req, tag: output().model_dump(mode="json")), settings, RUN_DATE, [prof],
                  use_batch=False)  # fmt: skip
    record = storage.get_brief(USER_ID, RUN_DATE)
    items = dict(record.items)
    items["holdings"][0]["sections"]["macro"][0]["link_to_company"] = "This will push Apple's stock higher."
    storage.update_brief(record.id, items=items)

    reviews = iter([
        {"passed": False, "summary": "prediction", "violations": [{
            "rule": "macro_prediction", "field": "holdings[AAPL].sections.macro[0].link_to_company",
            "excerpt": "push Apple's stock higher", "explanation": "Predicts a stock effect"}]},
        {"passed": True, "violations": [], "summary": "ok"},
    ])  # fmt: skip

    def handler(req, tag):
        assert req.system == reviewer_system("format_only"), "no rewrite expected"
        if tag.startswith("re-review"):  # the re-review sees the brief without the item
            assert "push Apple's stock higher" not in req.user
        return next(reviews)

    statuses = await review(storage, FakeLLM(handler), settings, RUN_DATE, [prof], use_batch=False)

    assert statuses == {USER_ID: "rewritten"}
    stored = storage.get_brief(USER_ID, RUN_DATE)
    assert stored.status == "ready"
    assert stored.items["holdings"][0]["sections"]["macro"] == []
    assert stored.items["holdings"][0]["sections"]["company"]  # the rest of AAPL is kept
    assert [d["symbol"] for d in stored.review_notes["dropped"]] == ["AAPL"]


def test_reviewer_evidence_covers_every_holding_not_just_featured_ones() -> None:
    """QA S2: a short brief features at most 3 holdings, but every holding's items are checked against evidence."""
    from research.agents.reviewer import review_request

    storage, prof = storage_for(FOUNDER, brief_length="short")
    for symbol in ("NVDA", "AMD", "INTC"):
        storage.holdings.append(storage.holdings[0].model_copy(update={"symbol": symbol}))
        storage.upsert_ticker_digest(RUN_DATE, four_section_digest(symbol), model="claude-opus-5",
                                     input_tokens=1, output_tokens=1)  # fmt: skip
    ctx = context_for(storage, prof, RUN_DATE, make_settings())
    assert len(ctx.featured) == 3 and len([h for h in ctx.holdings if h.coverage == "full"]) == 4
    brief = finalize_brief(output(), ctx)
    evidence = review_request(brief, ctx, make_settings()).user.split("<evidence>")[1]
    for symbol in ("AAPL", "NVDA", "AMD", "INTC", "MSFT"):
        assert f'"symbol": "{symbol}"' in evidence
    assert "Analyst upgrade" not in evidence  # commentary stays out of the evidence while switched off


def test_attribution_rewrite_needs_an_original_source() -> None:
    """QA NIT: an empty original attribution is "in" every string, so it must never allow a new credit."""
    bare = BriefSectionItem(
        headline="h", summary="s", importance=3, category="analyst", source_urls=[VIEW_URL]
    )
    got = _rewritten(bare, "commentary", {"headline": "h2", "summary": "s2", "attribution": "Someone"})
    assert (got.headline, got.attribution) == ("h2", "")


def test_rewrite_refs_are_skipped_when_the_digest_changed_after_compose() -> None:
    """QA L3: refs are positions. If analyze is rerun between compose and review, a ref can point at a different
    item. The rewrite (and the brief's earlier wording) then is skipped for that item instead of landing on another
    item's sources; refs whose item is unchanged still apply."""
    storage, prof = storage_for(FOUNDER)
    settings = make_settings()
    composed = finalize_brief(output(), context_for(storage, prof, RUN_DATE, settings))
    assert composed.holdings[0].sections["company"][0].headline == "Expands buyback"

    rerun = four_section_digest()
    merger = item("Announces merger", 5, published_at="2026-09-16")
    rerun.sections.company.insert(0, merger)  # now company.0
    storage.upsert_ticker_digest(RUN_DATE, rerun, model="claude-opus-5", input_tokens=1, output_tokens=1)
    ctx = context_for(storage, prof, RUN_DATE, settings)

    rewrites = [
        {"ref": "AAPL.company.0", "headline": "Buyback grows", "summary": "Apple adds to its buyback."},
        {"ref": "AAPL.macro.0", "headline": "Fed steady", "summary": "Rates unchanged.",
         "link_to_company": "Apple has bonds outstanding."},
    ]  # fmt: skip
    aapl = finalize_brief(output(item_rewrites=rewrites), ctx, base=composed).holdings[0]
    company = aapl.sections["company"]
    assert [i.headline for i in company] == ["Announces merger", "Expands buyback", "Files 8-K"]
    assert "Buyback grows" not in aapl.model_dump_json()  # never re-labels the merger item
    assert aapl.sections["macro"][0].headline == "Fed steady"
    assert aapl.sections["macro"][0].link_to_company == "Apple has bonds outstanding."


def test_quote_and_technicals_are_copied_into_the_holding_by_code() -> None:
    """PRD F27: the stock card's price move and price-history figures come straight from data."""
    from research.models import Quote, Technicals

    storage, prof = storage_for()
    d = four_section_digest()
    quote = Quote(
        price=231.5, prev_close=226.4, change_pct=2.25, change=5.1, as_of="2026-09-16T20:00:00+00:00"
    )
    tech = Technicals(sma_50=221.4, sma_200=205.9, rsi_14=63.2, as_of="2026-09-15", source="finnhub")
    d = d.model_copy(update={"quote": quote, "technicals": tech})
    storage.upsert_ticker_digest(RUN_DATE, d, model="claude-opus-5", input_tokens=1, output_tokens=1)
    aapl = finalize_brief(output(), context_for(storage, prof, RUN_DATE, make_settings())).holdings[0]
    assert aapl.quote == quote and aapl.technicals == tech


def test_published_at_is_copied_into_brief_items_by_code() -> None:
    """Story 4.12: every brief item carries its digest item's publication time (never model-written)."""
    storage, prof = storage_for()
    brief = finalize_brief(output(), context_for(storage, prof, RUN_DATE, make_settings()))
    aapl = brief.holdings[0]
    by_headline = {i.headline: i.published_at for items in aapl.sections.values() for i in items}
    assert by_headline["Expands buyback"] == "2026-09-15"
    assert by_headline["Files 8-K"] is None  # no date in the digest: none in the brief
    assert brief.items[0].headline == "Expands buyback" and brief.items[0].published_at == "2026-09-15"
