"""Story 4.15: fix the flagged parts with safer wording (or drop them) and send, rather than hold the whole brief."""

from research.agents.claude_client import LLMError
from research.agents.composer import code_market_summary, context_for, finalize_brief, upcoming_events
from research.agents.reviewer import (
    ITEMS_ONLY_NOTE,
    REVIEWER_SYSTEM_FORMAT_ONLY,
    REWRITE_INSTRUCTIONS,
    precheck,
    review,
    trim_brief,
    worth_sending,
)
from research.models import Brief, IndexMove, MarketDigest, MarketSection, UpcomingEvent, Violation
from research.policy import clean_event
from research.run import _alert_flagged
from tests.helpers import RUN_DATE, USER_ID, FakeLLM, make_settings
from tests.test_themes import output, themed_storage, ticker_digest

PASS = {"passed": True, "violations": [], "summary": "Compliant."}
INDICES = [
    IndexMove(name="S&P 500 (SPY)", change_pct=-1.11),
    IndexMove(name="Nasdaq-100 (QQQ)", change_pct=-2.5),
]
INDEX_LINE = "Latest session moves for major index funds (quote data: Finnhub): S&P 500 (SPY) -1.11%, Nasdaq-100 (QQQ) -2.50%."
# The 2026-10-19 brief, held after three rounds that each found a different problem.
OCT_19_INTRO = (
    "Tech stocks led a broad market decline. Several of your holdings are in focus this week as earnings and "
    "structural developments unfold."
)
OCT_19_MARKET = (
    "U.S. equity benchmarks fell broadly, with the Nasdaq-100 down 2.5%. Tech stocks led the weakness."
)
OCT_19_EVENT = "Q3 2026 earnings release, after market close, consensus EPS estimate approximately $3.10"


def _v(field: str, rule: str = "missing_attribution", excerpt: str = "vendor commentary") -> dict:
    return {"rule": rule, "field": field, "excerpt": excerpt, "explanation": "x"}


def _fail(*violations: dict) -> dict:
    return {"passed": False, "violations": list(violations), "summary": "x"}


def _storage(*, quotes_only_market: bool = False, event: str | None = None):
    storage, prof = themed_storage()
    if quotes_only_market:  # the live market digests since 2026-10-09: index quotes, no news sources
        storage.upsert_market_digest(
            RUN_DATE,
            MarketDigest(headline="Market", summary="Index funds fell.", indices=INDICES, calendar=[], themes=[],
                         sources=[]),
            model="claude-sonnet-5",
        )  # fmt: skip
    if event:
        digest = ticker_digest("AAPL", deal=True).model_copy(
            update={"upcoming": [UpcomingEvent(date="2026-09-20", event=event)]}
        )
        storage.upsert_ticker_digest(RUN_DATE, digest, model="claude-opus-5", input_tokens=1, output_tokens=1)
    return storage, prof


def _store(storage, brief: Brief) -> None:
    storage.upsert_brief(USER_ID, RUN_DATE, title=brief.title, items=brief.model_dump(mode="json"))


def _router(reviews: list, rewrite=None, seen: list | None = None):
    it = iter(reviews)

    def handler(req, tag):
        if req.system.endswith(REWRITE_INSTRUCTIONS):
            assert rewrite is not None, "no rewrite expected"
            if seen is not None:
                seen.append(req)
            if isinstance(rewrite, Exception):
                raise rewrite
            return rewrite
        return next(it)

    return handler


def _stages(llm: FakeLLM) -> list[str]:
    return [t.split(":")[0] for t in llm.tags()]


def _holding(items: dict, symbol: str) -> dict:
    return next(h for h in items["holdings"] if h["symbol"] == symbol)


# --- AC4: the root causes of the held briefs are fixed at compose, by code --------------------------------------------


def test_a_market_summary_with_no_source_is_the_credited_index_line() -> None:
    settings = make_settings()
    storage, prof = _storage(quotes_only_market=True)
    ctx = context_for(storage, prof, RUN_DATE, settings)
    brief = finalize_brief(output(market=MarketSection(summary=OCT_19_MARKET, source_urls=[])), ctx)
    assert brief.market == MarketSection(summary=INDEX_LINE, source_urls=[])
    assert precheck(brief, ctx) == []
    # A summary that cites the market digest's sources is the model's, as before.
    storage, prof = _storage()
    ctx = context_for(storage, prof, RUN_DATE, settings)
    assert finalize_brief(output(), ctx).market.summary == "Futures were little changed."
    assert code_market_summary(None) == ""


def test_an_intro_about_your_holdings_is_replaced_by_the_code_intro_in_format_only() -> None:
    storage, prof = _storage()
    ctx = context_for(storage, prof, RUN_DATE, make_settings())
    assert (
        finalize_brief(output(intro=OCT_19_INTRO), ctx).intro
        == "Today's brief has news on AAPL, NVDA and TSM."
    )
    assert finalize_brief(output(), ctx).intro == "Chipmakers had news."
    goal_aware = context_for(storage, prof, RUN_DATE, make_settings(personalization_mode="goal_aware"))
    assert finalize_brief(output(intro=OCT_19_INTRO), goal_aware).intro == OCT_19_INTRO


def test_an_estimate_clause_is_removed_from_an_upcoming_event() -> None:
    assert clean_event(OCT_19_EVENT) == "Q3 2026 earnings release, after market close"
    assert clean_event("Earnings report after the close") == "Earnings report after the close"
    assert clean_event("Ex-dividend date ($0.26 per share)") == "Ex-dividend date ($0.26 per share)"
    assert clean_event("Consensus estimate update") == ""
    digests = {"AAPL": ticker_digest("AAPL", deal=True).model_copy(
        update={"upcoming": [UpcomingEvent(date="2026-09-20", event=OCT_19_EVENT),
                             UpcomingEvent(date="2026-09-21", event="Analyst estimates")]})}  # fmt: skip
    events = upcoming_events(digests, ["AAPL"], RUN_DATE)
    assert [e.event for e in events] == ["Q3 2026 earnings release, after market close"]


def test_the_precheck_catches_all_three_oct_19_problems_in_a_stored_brief() -> None:
    storage, prof = _storage(quotes_only_market=True)
    ctx = context_for(storage, prof, RUN_DATE, make_settings())
    brief = finalize_brief(output(), ctx).model_copy(
        update={"intro": OCT_19_INTRO, "market": MarketSection(summary=OCT_19_MARKET, source_urls=[]),
                "upcoming": [_event()]}
    )  # fmt: skip
    assert {v.field for v in precheck(brief, ctx)} == {"intro", "market.source_urls", "upcoming[0].event"}
    goal_aware = context_for(storage, prof, RUN_DATE, make_settings(personalization_mode="goal_aware"))
    assert "intro" not in {v.field for v in precheck(brief, goal_aware)}


def _event():
    from research.models import BriefUpcoming

    return BriefUpcoming(date="2026-09-20", symbol="GOOG", event=OCT_19_EVENT)


async def test_oct_19_replay_is_fixed_by_code_and_sent_after_one_review() -> None:
    """2026-10-19: three rounds each found a new problem (intro, consensus EPS, unsourced market) and the brief was
    held. Now code fixes all three before the first review is spent."""
    settings = make_settings()
    storage, prof = _storage(quotes_only_market=True)
    ctx = context_for(storage, prof, RUN_DATE, settings)
    brief = finalize_brief(output(), ctx).model_copy(
        update={"intro": OCT_19_INTRO, "market": MarketSection(summary=OCT_19_MARKET, source_urls=[]),
                "upcoming": [_event()]}
    )  # fmt: skip
    _store(storage, brief)
    llm = FakeLLM(_router([PASS]))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert _stages(llm) == ["review"]  # one review call, no rewrite
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert record.status == "ready"
    assert record.items["intro"] == "Today's brief has news on AAPL, NVDA and TSM."
    assert record.items["market"] == {"summary": INDEX_LINE, "source_urls": []}
    assert record.items["upcoming"] == []
    notes = record.review_notes
    assert [d["field"] for d in notes["dropped"]] == ["upcoming[0].event"]
    assert {"intro", "market"} <= set(notes["rebuilt"])
    assert "your holdings" not in record.html.lower()


# --- AC2: a flagged item is re-worded by the cheap model, or dropped --------------------------------------------------


async def test_a_flagged_item_is_reworded_and_only_that_item_is_taken_from_the_rewrite() -> None:
    settings = make_settings()
    storage, prof = _storage()
    brief = finalize_brief(output(), context_for(storage, prof, RUN_DATE, settings))
    _store(storage, brief)
    rewrite = output(
        intro="You should buy AAPL now.",  # ignored: only the flagged item is taken
        item_rewrites=[{"ref": "NVDA.sector.0", "headline": "Reuters: tariff review covers NVDA's chips",
                        "summary": "Reuters reports the review widened."}],
    ).model_dump(mode="json")  # fmt: skip
    seen: list = []
    llm = FakeLLM(_router([_fail(_v("holdings[NVDA].sections.sector[0].summary")), PASS], rewrite, seen))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert _stages(llm) == ["review", "rewrite", "re-review"]
    assert seen[0].model == settings.model_composer and ITEMS_ONLY_NOTE in seen[0].user  # the cheap model
    record = storage.get_brief(USER_ID, RUN_DATE)
    nvda = _holding(record.items, "NVDA")["sections"]["sector"]
    assert [(i["headline"], i["summary"]) for i in nvda] == [
        ("Reuters: tariff review covers NVDA's chips", "Reuters reports the review widened.")
    ]
    before = _holding(brief.model_dump(mode="json"), "NVDA")["sections"]["sector"][0]
    assert {k: nvda[0][k] for k in ("importance", "source_urls")} == {
        k: before[k] for k in ("importance", "source_urls")
    }
    assert record.items["intro"] == brief.intro  # the rest is the reviewed brief
    for symbol in ("AAPL", "TSM"):
        assert _holding(record.items, symbol) == _holding(brief.model_dump(mode="json"), symbol)
    notes = record.review_notes
    assert notes["rewritten_items"] == [
        {
            "ref": "NVDA.sector.0",
            "field": "holdings[NVDA].sections.sector[0].summary",
            "rule": "missing_attribution",
        }
    ]
    assert "dropped" not in notes


async def test_a_flagged_item_the_rewrite_leaves_out_is_dropped() -> None:
    settings = make_settings()
    storage, prof = _storage()
    _store(storage, finalize_brief(output(), context_for(storage, prof, RUN_DATE, settings)))
    llm = FakeLLM(_router([_fail(_v("NVDA.sector.0")), PASS], output().model_dump(mode="json")))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert _holding(record.items, "NVDA")["sections"]["sector"] == []
    assert [d["field"] for d in record.review_notes["dropped"]] == ["NVDA.sector.0"]


async def test_a_failed_item_rewrite_drops_the_item_instead_of_holding_the_brief() -> None:
    settings = make_settings()
    storage, prof = _storage()
    _store(storage, finalize_brief(output(), context_for(storage, prof, RUN_DATE, settings)))
    llm = FakeLLM(_router([_fail(_v("NVDA.sector.0")), PASS], LLMError("refused")))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    notes = storage.get_brief(USER_ID, RUN_DATE).review_notes
    assert "refused" in notes["rewrite_error"] and [d["field"] for d in notes["dropped"]] == ["NVDA.sector.0"]


async def test_a_second_item_failure_after_the_rewrite_is_dropped_not_rewritten_again() -> None:
    settings = make_settings()
    storage, prof = _storage()
    _store(storage, finalize_brief(output(), context_for(storage, prof, RUN_DATE, settings)))
    reviews = [_fail(_v("NVDA.sector.0")), _fail(_v("AAPL.sector.0")), PASS]
    llm = FakeLLM(_router(reviews, output().model_dump(mode="json")))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert _stages(llm) == ["review", "rewrite", "re-review", "final-review"]  # one rewrite per brief
    assert [d["symbol"] for d in storage.get_brief(USER_ID, RUN_DATE).review_notes["dropped"]] == [
        "NVDA",
        "AAPL",
    ]


# --- AC2 / AC3: the worth-sending threshold, and the code-built fallbacks -------------------------------------------


def test_worth_sending_threshold() -> None:
    settings = make_settings()
    storage, prof = _storage()
    brief = finalize_brief(output(), context_for(storage, prof, RUN_DATE, settings))
    v = lambda f: Violation(rule="other", field=f, excerpt="x", explanation="x")  # noqa: E731
    sections = [f"holdings[{s}].sections.{k}" for s in ("AAPL", "NVDA", "TSM") for k in ("company", "sector")]
    nothing = trim_brief(brief, [v(f) for f in sections]).brief
    assert not worth_sending(nothing, brief, settings)
    # One item rated 4 left is worth sending; one rated 2 is not.
    deal_only = trim_brief(brief, [v(f) for f in sections if f != "holdings[AAPL].sections.company"]
                           + [v("AAPL.company.1")]).brief  # fmt: skip
    assert [i.importance for h in deal_only.holdings for s in h.sections.values() for i in s] == [4]
    assert worth_sending(deal_only, brief, settings)
    update_only = trim_brief(brief, [v(f) for f in sections if f != "holdings[TSM].sections.company"]).brief
    assert not worth_sending(update_only, brief, settings)
    assert worth_sending(update_only, brief, make_settings(review_min_importance_to_send=2))
    # Two items left are enough, and a brief that lost no items is always sent.
    assert worth_sending(trim_brief(brief, [v(f) for f in sections[2:]]).brief, brief, settings)
    assert worth_sending(brief, brief, settings)


async def test_a_brief_left_with_too_little_is_held_without_another_review() -> None:
    settings = make_settings()
    storage, prof = _storage()
    _store(storage, finalize_brief(output(), context_for(storage, prof, RUN_DATE, settings)))
    every = [
        _v(f"holdings[{s}].sections.{k}") for s in ("AAPL", "NVDA", "TSM") for k in ("company", "sector")
    ]
    llm = FakeLLM(_router([_fail(*every)], output().model_dump(mode="json")))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "flagged"}
    assert _stages(llm) == ["review", "rewrite"]  # no re-review spent on an empty brief
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert record.status == "draft" and record.review_notes["held"] == "not_worth_sending"
    await _alert_flagged(storage, settings, None, RUN_DATE, {USER_ID: "flagged"})  # type: ignore[arg-type]
    assert list(storage.ops_alerts) == [("brief_flagged", f"{RUN_DATE}:{USER_ID}")]


def test_a_flagged_market_summary_becomes_the_index_line_then_empty() -> None:
    storage, prof = _storage(quotes_only_market=True)
    ctx = context_for(storage, prof, RUN_DATE, make_settings())
    brief = finalize_brief(output(), ctx).model_copy(
        update={"market": MarketSection(summary="Futures will rise.", source_urls=[])}
    )
    flag = [
        Violation(rule="prediction_as_fact", field="market.summary", excerpt="will rise", explanation="x")
    ]
    once = trim_brief(brief, flag, ctx).brief
    assert once.market.summary == INDEX_LINE
    assert trim_brief(once, flag, ctx).brief.market.summary == ""


def test_the_reviewer_is_asked_for_every_violation_and_knows_the_index_credit() -> None:
    assert "list every violation you find in this one pass" in REVIEWER_SYSTEM_FORMAT_ONLY
    assert '"quote data: Finnhub"' in REVIEWER_SYSTEM_FORMAT_ONLY  # the example in the prompt


# --- QA fixes -----------------------------------------------------------------------------------------------------


async def test_a_late_full_rewrite_does_not_bring_back_a_dropped_event() -> None:
    """QA M1 (a): round 1 drops an upcoming event, round 2 flags `title`, so the full rewrite runs."""
    settings = make_settings()
    storage, prof = _storage(event="Investor Day")
    brief = finalize_brief(output(), context_for(storage, prof, RUN_DATE, settings))
    assert [e.event for e in brief.upcoming] == ["Investor Day"]
    _store(storage, brief)
    reviews = [
        _fail(_v("upcoming[0].event", "other", "Investor Day")),
        _fail(_v("title", "other", "x")),
        PASS,
    ]
    llm = FakeLLM(_router(reviews, output().model_dump(mode="json")))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert _stages(llm) == ["review", "re-review", "rewrite", "final-review"]
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert record.items["upcoming"] == [] and "Investor Day" not in record.html
    assert [d["field"] for d in record.review_notes["dropped"]] == ["upcoming[0].event"]


async def test_a_late_full_rewrite_does_not_bring_back_a_dropped_item() -> None:
    """QA M1 (b): with the item rewrite off, round 1 drops NVDA.sector.0; round 2 flags `title`."""
    settings = make_settings(review_item_rewrite_enabled=False)
    storage, prof = _storage()
    _store(storage, finalize_brief(output(), context_for(storage, prof, RUN_DATE, settings)))
    reworded = output(
        intro="Chip news today.",
        item_rewrites=[
            {"ref": "AAPL.company.0", "headline": "Apple joins a supply deal", "summary": "A deal."}
        ],
    ).model_dump(mode="json")
    reviews = [_fail(_v("NVDA.sector.0")), _fail(_v("title", "other", "x")), PASS]
    llm = FakeLLM(_router(reviews, reworded))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert _holding(record.items, "NVDA")["sections"]["sector"] == []
    assert "Tariff review covers NVDA" not in record.html
    # The rewrite's wording lands on the item its ref names in the brief it was given.
    assert _holding(record.items, "AAPL")["sections"]["company"][0]["headline"] == "Apple joins a supply deal"
    assert record.items["intro"] == "Chip news today."
    assert record.items["email_teaser"].startswith("News today on")  # rebuilt by code after the rewrite


def test_estimate_cleaning_keeps_event_names_and_leaves_no_figures() -> None:
    """QA M2, the exact strings."""
    assert clean_event("Q3 earnings; consensus revenue $1,250 million") == "Q3 earnings"
    assert clean_event("Earnings call - analysts expect EPS of $2.10, up 5%") == "Earnings call"
    assert clean_event("Investor and Analyst Day") == "Investor and Analyst Day"
    assert clean_event("Guidance update at annual meeting") == "Guidance update at annual meeting"
    assert clean_event("Earnings, EPS expected $3.10") == "Earnings"
    assert clean_event("Ex-dividend date ($1,000.5 per share)") == "Ex-dividend date ($1,000.5 per share)"


def test_personal_references_cover_watchlists_and_stocks_you_follow() -> None:
    """QA L5."""
    from research.policy import PERSONAL_REFERENCE

    for text in (
        "on your watchlist",
        "stocks you follow",
        "the names you own",
        "your positions",
        "your portfolio",
    ):
        assert PERSONAL_REFERENCE.search(text), text
    assert not PERSONAL_REFERENCE.search("the companies in today's brief")


def test_the_market_line_credits_the_configured_provider() -> None:
    """QA L2."""
    storage, prof = _storage(quotes_only_market=True)
    ctx = context_for(storage, prof, RUN_DATE, make_settings(market_data_provider="stub"))
    brief = finalize_brief(output(market=MarketSection(summary="x", source_urls=[])), ctx)
    assert brief.market.summary.startswith(
        "Latest session moves for major index funds (quote data: test quotes):"
    )
    assert precheck(brief, ctx) == []


async def test_index_quotes_leave_out_unknown_and_stale_moves() -> None:
    """QA L2: no "+0.00%" for a move Finnhub didn't report, and no quote older than about a trading day."""
    from datetime import UTC, datetime

    from research.agents.macro import index_quotes
    from research.models import Quote

    now = datetime(2026, 10, 21, 8, 0, tzinfo=UTC)
    quotes = {
        "SPY": Quote(price=500, prev_close=495, change_pct=1.01, as_of="2026-10-20T20:00:00+00:00"),
        "QQQ": Quote(
            price=400, prev_close=0, change_pct=0.0, as_of="2026-10-20T20:00:00+00:00"
        ),  # move unknown
        "DIA": Quote(price=420, prev_close=421, change_pct=-0.24, as_of="2026-10-10T20:00:00+00:00"),  # stale
        "IWM": Quote(price=220, prev_close=219, change_pct=0.46, as_of=""),  # no timestamp: kept
    }

    class Market:
        async def quote(self, symbol: str):
            return quotes[symbol]

    moves = await index_quotes(make_settings(), None, Market(), now=now)  # type: ignore[arg-type]
    assert [m.name for m in moves] == ["S&P 500 (SPY)", "Russell 2000 (IWM)"]


def test_review_min_items_to_send_must_be_at_least_one() -> None:
    """QA L1: a brief with every item dropped is never sent."""
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        make_settings(review_min_items_to_send=0)


async def test_a_review_outage_after_an_item_rewrite_leaves_the_brief_pending() -> None:
    """QA missing test: nothing is sent when the round after the rewrite can't run."""
    settings = make_settings()
    storage, prof = _storage()
    _store(storage, finalize_brief(output(), context_for(storage, prof, RUN_DATE, settings)))
    llm = FakeLLM(
        _router([_fail(_v("NVDA.sector.0")), LLMError("overloaded")], output().model_dump(mode="json"))
    )
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "pending"}
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert record.status == "draft" and record.review_status == "pending"


async def test_one_review_round_holds_a_failing_brief_without_a_rewrite() -> None:
    """QA missing test: REVIEW_MAX_ROUNDS=1."""
    settings = make_settings(review_max_rounds=1)
    storage, prof = _storage()
    _store(storage, finalize_brief(output(), context_for(storage, prof, RUN_DATE, settings)))
    llm = FakeLLM(_router([_fail(_v("NVDA.sector.0"))]))  # a rewrite would fail the router
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "flagged"}
    assert _stages(llm) == ["review"]
    assert storage.get_brief(USER_ID, RUN_DATE).review_notes["held"] == "out_of_rounds"
