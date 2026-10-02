import re
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from research.agents.claude_client import LLMRequest
from research.agents.composer import (
    COMPOSER_SYSTEM_FORMAT_ONLY,
    COMPOSER_SYSTEM_GOAL_AWARE,
    build_context,
    compose,
    compose_request,
    derive_weights,
    finalize_brief,
    learning_note_enabled,
    rank_candidates,
    select_featured,
)
from research.agents.ticker_analyst import degraded_digest
from research.models import BriefItem, ComposerOutput, Holding, NewsItem
from research.policy import (
    ADVICE_POLICY_FORMAT_ONLY,
    ADVICE_POLICY_GOAL_AWARE,
    COVERAGE_UNAVAILABLE_QUIET,
    LIMITED_COVERAGE_NOTE,
)
from tests.helpers import (
    MARKET_URL,
    REUTERS_URL,
    RUN_DATE,
    USER_ID,
    FakeLLM,
    digest,
    good_brief,
    make_settings,
    profile,
    seeded_storage,
)


def h(
    symbol: str, shares: float | None = None, weight: float | None = None, account: str = "taxable"
) -> Holding:
    return Holding(user_id=USER_ID, symbol=symbol, shares=shares, weight_pct=weight, account_type=account)


def weights_of(ws) -> dict[str, float]:
    return {w.symbol: w.weight_pct for w in ws}


def test_weights_from_shares_times_price() -> None:
    ws = derive_weights([h("AAPL", 10), h("MSFT", 5)], {"AAPL": 200.0, "MSFT": 400.0})
    assert weights_of(ws) == {"AAPL": 50.0, "MSFT": 50.0}
    assert {w.weight_source for w in ws} == {"value"}


def test_explicit_weights_win_and_values_share_the_remainder() -> None:
    ws = derive_weights(
        [h("VTI", weight=40), h("AAPL", 10), h("MSFT", 10)],
        {"AAPL": 200.0, "MSFT": 100.0, "VTI": 250.0},
    )
    assert weights_of(ws) == {"VTI": 40.0, "AAPL": 40.0, "MSFT": 20.0}
    assert [w.symbol for w in ws] == ["AAPL", "VTI", "MSFT"]  # sorted by weight, then symbol


def test_unknown_positions_get_equal_slot_and_accounts_merge() -> None:
    ws = derive_weights(
        [h("AAPL", 5, account="taxable"), h("AAPL", 5, account="ira"), h("MSFT", 10), h("O")],
        {"AAPL": 100.0, "MSFT": 100.0, "O": None},
    )
    by = {w.symbol: w for w in ws}
    assert by["O"].weight_pct == pytest.approx(33.33, abs=0.01)
    assert by["AAPL"].weight_pct == pytest.approx(33.33, abs=0.01)
    assert by["AAPL"].shares == 10 and by["AAPL"].account_types == ["ira", "taxable"]
    assert sum(w.weight_pct for w in ws) == pytest.approx(100, abs=0.05)


def test_no_prices_means_equal_weights() -> None:
    ws = derive_weights([h("A", 1), h("B", 2), h("C", 3), h("D", 4)], {})
    assert set(weights_of(ws).values()) == {25.0}


RANKING_DIGESTS = {
    "VTI": digest("VTI", 1),
    "AAPL": digest("AAPL", 3),
    "MSFT": digest("MSFT", 0),  # quiet: never featured
    "JNJ": digest("JNJ", 3),
    "NVDA": digest("NVDA", 4),  # watchlist, notable
    "TSLA": digest("TSLA", 2),  # watchlist, not notable enough
}


def test_goal_aware_ranking_is_materiality_times_weight() -> None:
    ws = derive_weights(
        [h("VTI", weight=50), h("AAPL", weight=10), h("MSFT", weight=30), h("JNJ", weight=10)], {}
    )
    ranked = rank_candidates(ws, RANKING_DIGESTS, watchlist=["NVDA", "TSLA", "AAPL"], mode="goal_aware")
    assert [(c.symbol, c.score, c.is_watchlist) for c in ranked] == [
        ("VTI", 50.0, False),
        ("AAPL", 30.0, False),
        ("JNJ", 30.0, False),
        ("NVDA", 0.0, True),
    ]
    assert [c.symbol for c in select_featured(ranked, "short")] == ["VTI", "AAPL", "JNJ"]
    assert [c.symbol for c in select_featured(ranked, "standard")] == ["VTI", "AAPL", "JNJ", "NVDA"]


def test_format_only_ranking_ignores_position_size() -> None:
    ws = derive_weights(
        [h("VTI", weight=50), h("AAPL", weight=10), h("MSFT", weight=30), h("JNJ", weight=10)], {}
    )
    ranked = rank_candidates(ws, RANKING_DIGESTS, watchlist=["NVDA", "TSLA"], mode="format_only")
    # Materiality first, symbol breaks ties; the 50% VTI position no longer jumps ahead.
    assert [(c.symbol, c.score) for c in ranked] == [
        ("AAPL", 3.0),
        ("JNJ", 3.0),
        ("VTI", 1.0),
        ("NVDA", 0.0),
    ]
    assert [c.symbol for c in select_featured(ranked, "short")] == ["AAPL", "JNJ", "VTI"]


@pytest.mark.parametrize("mode", ["format_only", "goal_aware"])
def test_finalize_brief_applies_code_owned_fields(mode: str) -> None:
    storage = seeded_storage()
    ctx = build_context(storage, profile(), RUN_DATE, mode=mode)
    assert ctx is not None
    assert [c.symbol for c in ctx.featured] == ["AAPL"]
    assert ctx.quiet == ["MSFT"]

    extra = BriefItem(
        symbol="TSLA",
        headline="Not featured",
        body="x",
        relevance_to_goals="y",
        materiality=5,
        source_urls=[REUTERS_URL],
    )
    model_brief = good_brief(
        title="Wrong title",
        sms_text="word " * 200,
        quiet_holdings=["AAPL"],
    )
    model_brief.items[0].symbol = "aapl"
    model_brief.items[0].materiality = 1
    model_brief.items[0].source_urls = [REUTERS_URL, "https://made-up.example.com/"]
    model_brief.items.append(extra)
    model_brief.market.source_urls = [MARKET_URL, REUTERS_URL]

    output = ComposerOutput.model_validate(
        model_brief.model_dump() | {"goal_notes": [{"symbol": "aapl", "text": "Buybacks return cash."}]}
    )
    brief = finalize_brief(output, ctx)

    assert brief.title == "Your brief for Wed, Sep 16"
    assert [i.symbol for i in brief.items] == ["AAPL"]
    assert brief.items[0].materiality == 3
    assert brief.items[0].source_urls == [REUTERS_URL]
    assert brief.market.source_urls == [MARKET_URL]
    assert brief.quiet_holdings == ["MSFT"]
    assert [(u.symbol, u.date) for u in brief.upcoming] == [("AAPL", "2026-09-24")]
    assert len(brief.sms_text) <= 600 and brief.sms_text.endswith("...")
    if mode == "format_only":
        assert brief.items[0].relevance_to_goals == ""
    else:
        assert brief.items[0].relevance_to_goals == "Buybacks return cash."  # goal_notes, goal_aware only


GOAL_PROFILE = {
    "goals": ["income", "specific_target"],
    "specific_target": {"description": "Down payment", "year": 2030},
    "time_horizon": "3_10y",
    "risk_answers": [2, 2, 3, 2, 1],
    "risk_score": 2,
    "drawdown_reaction": "sell_some",
    "experience": "beginner",
    "interests": ["dividends"],
    "exclusions": "crypto",
    "brief_length": "standard",
    "tone": "plain",
}


def _composer_prompt(mode: str) -> LLMRequest:
    storage = seeded_storage(profile(questionnaire=GOAL_PROFILE))
    ctx = build_context(storage, profile(questionnaire=GOAL_PROFILE), RUN_DATE, mode=mode)
    assert ctx is not None
    return compose_request(ctx, make_settings(personalization_mode=mode))


def _normalized(text: str) -> str:
    """Lower-case with markdown emphasis and code marks removed, so phrases split by `*` can't hide."""
    return " ".join(re.sub(r"[*_`#>]", " ", text).lower().split())


def test_format_only_prompt_has_no_goal_risk_or_weight_content() -> None:
    req = _composer_prompt("format_only")
    assert req.system == COMPOSER_SYSTEM_FORMAT_ONLY
    everything = _normalized(req.system + " " + req.user)
    assert "goal" not in everything  # COMP-001: not even "stated goals" in the shared policy text
    user = _normalized(req.user)
    for forbidden in (
        "income",
        "down payment",
        "2030",
        "time horizon",
        "3 10y",
        "risk",
        "drawdown",
        "sell some",
        "weight",
        "50.0",
    ):
        assert forbidden not in user, forbidden
    for allowed in ('"experience": "beginner"', '"exclusions": "crypto"', '"dividends"', '"aapl"', '"msft"'):
        assert allowed in user
    assert "position size" not in _normalized(req.system).replace("position sizes", "")


def test_policy_texts_differ_only_in_the_personal_relevance_allowance() -> None:
    assert "goal" not in _normalized(ADVICE_POLICY_FORMAT_ONLY)
    assert "stated goals" in _normalized(ADVICE_POLICY_GOAL_AWARE)
    assert "stated goals" in _normalized(COMPOSER_SYSTEM_GOAL_AWARE)


def test_goal_aware_prompt_includes_goals_and_weights() -> None:
    req = _composer_prompt("goal_aware")
    assert req.system == COMPOSER_SYSTEM_GOAL_AWARE
    for expected in (
        '"goals"',
        "Down payment",
        '"time_horizon": "3_10y"',
        '"risk_score_1_to_5": 2',
        '"weight_pct": 50.0',
    ):
        assert expected in req.user


def test_questionnaire_without_goal_fields_is_valid() -> None:
    prof = profile(questionnaire={"experience": "advanced", "goals": None, "risk_answers": None})
    assert prof.questionnaire.goals is None
    storage = seeded_storage(prof)
    for mode in ("format_only", "goal_aware"):
        ctx = build_context(storage, prof, RUN_DATE, mode=mode)
        assert '"experience": "advanced"' in compose_request(ctx, make_settings()).user


@pytest.mark.parametrize("mode", ["format_only", "goal_aware"])
@pytest.mark.parametrize("use_batch", [True, False])
async def test_compose_writes_brief(use_batch: bool, mode: str) -> None:
    storage = seeded_storage()
    seen = {}

    def handler(req, tag):
        seen["user"] = req.user
        return good_brief().model_dump(mode="json")

    llm = FakeLLM(handler)
    settings = make_settings(personalization_mode=mode)
    out = await compose(storage, llm, settings, RUN_DATE, [profile()], use_batch=use_batch)

    assert USER_ID in out
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert record is not None and record.review_status == "pending" and record.status == "draft"
    assert record.items["items"][0]["symbol"] == "AAPL"
    assert bool(llm.batches) is use_batch
    assert ('"portfolio_weight_pct": 50.0' in seen["user"]) is (mode == "goal_aware")
    assert "Title (use exactly): Your brief for Wed, Sep 16" in seen["user"]

    # Rerunning does not recompose an existing brief unless forced.
    await compose(storage, llm, settings, RUN_DATE, [profile()], use_batch=use_batch)
    assert len(llm.calls) == 1


async def test_compose_passes_its_deadline_to_the_batch() -> None:
    llm = FakeLLM(lambda req, tag: good_brief().model_dump(mode="json"))
    deadline = datetime(2026, 9, 16, 6, 15, tzinfo=ZoneInfo("America/New_York"))
    await compose(
        seeded_storage(), llm, make_settings(), RUN_DATE, [profile()], use_batch=True, deadline=deadline
    )
    assert llm.deadlines["compose"] == deadline


@pytest.mark.parametrize(
    ("experience", "chat_glossary", "enabled"),
    [
        ("beginner", False, True),
        ("beginner", True, True),
        ("intermediate", True, True),
        ("intermediate", False, False),
        ("advanced", False, False),
    ],
)
def test_learning_note_follows_glossary_preference(
    experience: str, chat_glossary: bool, enabled: bool
) -> None:
    """COMP-002 / AC3: a learning note only when chat_glossary is on or the reader is a beginner."""
    prof = profile(questionnaire={"experience": experience, "chat_glossary": chat_glossary})
    storage = seeded_storage(prof)
    ctx = build_context(storage, prof, RUN_DATE, mode="format_only")
    assert ctx is not None
    assert learning_note_enabled(prof) is enabled
    assert f'"learning_note_enabled": {str(enabled).lower()}' in compose_request(ctx, make_settings()).user

    brief = finalize_brief(good_brief(), ctx)  # the model wrote a note anyway

    assert (brief.learning_note is not None) is enabled


def test_degraded_digests_render_from_the_model_tag() -> None:
    storage = seeded_storage()
    raw = storage.get_raw_ticker_data(RUN_DATE)
    limited_raw = raw["AAPL"].model_copy(
        update={"filings": [], "news": [NewsItem(headline="Apple news", source="Reuters", url=REUTERS_URL)]}
    )
    limited, limited_tag = degraded_digest(limited_raw, "AAPL", RUN_DATE, "error")
    unavailable, unavailable_tag = degraded_digest(raw["MSFT"], "MSFT", RUN_DATE, "budget")
    for d, tag in ((limited, limited_tag), (unavailable, unavailable_tag)):
        storage.upsert_ticker_digest(RUN_DATE, d, model=tag, input_tokens=None, output_tokens=None)

    ctx = build_context(storage, profile(), RUN_DATE, mode="format_only")
    assert ctx is not None
    assert [(c.symbol, c.limited) for c in ctx.featured] == [("AAPL", True)]
    assert ctx.coverage_unavailable == ["MSFT"] and ctx.quiet == []

    brief = finalize_brief(good_brief(), ctx)

    assert brief.items[0].body.startswith(LIMITED_COVERAGE_NOTE)
    assert brief.quiet_holdings == [COVERAGE_UNAVAILABLE_QUIET.format(symbol="MSFT")]
