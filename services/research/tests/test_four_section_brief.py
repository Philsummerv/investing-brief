"""Story 4.11: the four-section brief built by code, the commentary gate (FR44), and the reviewer checks (FR20)."""

import pytest

from research.agents.composer import build_context, compose, context_for, finalize_brief
from research.agents.reviewer import precheck
from research.agents.ticker_analyst import degraded_digest
from research.db import InMemoryStorage
from research.models import (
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
