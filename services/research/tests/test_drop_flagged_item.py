"""Story 4.14: when the safety check objects, drop only that part of the brief (by code) and publish the rest."""

import pytest

from research.agents.claude_client import LLMError
from research.agents.composer import context_for, finalize_brief
from research.agents.reviewer import (
    REWRITE_INSTRUCTIONS,
    _accept_trim,
    _theme_checks,
    precheck,
    review,
    trim_brief,
)
from research.db import InMemoryStorage
from research.models import Brief, Violation
from research.run import _alert_flagged
from tests.helpers import RUN_DATE, USER_ID, FakeLLM, make_settings
from tests.test_themes import SHARED_HEADLINE, output, preview, themed_storage


def _settings(**overrides):
    """These tests cover the code-only drop (Story 4.14); Story 4.15's item rewrite is covered in test_safe_rewrite."""
    return make_settings(**({"review_item_rewrite_enabled": False} | overrides))


PASS = {"passed": True, "violations": [], "summary": "Compliant."}
# What the Oct 13 rewrite invented: TSM and NVDA had items.
FALSE_TEASER = "Your other holdings—NVDA and TSM—have no new developments."


def _v(field: str, rule: str = "missing_attribution", excerpt: str = "vendor commentary") -> dict:
    return {"rule": rule, "field": field, "excerpt": excerpt, "explanation": "x"}


def _fail(*violations: dict) -> dict:
    return {"passed": False, "violations": list(violations), "summary": "x"}


def _stored(settings, **overrides) -> tuple[InMemoryStorage, object, Brief]:
    storage, prof = themed_storage()
    brief = finalize_brief(output(**overrides), context_for(storage, prof, RUN_DATE, settings))
    storage.upsert_brief(USER_ID, RUN_DATE, title=brief.title, items=brief.model_dump(mode="json"))
    return storage, prof, brief


def _router(reviews: list, rewrite: dict | None = None):
    it = iter(reviews)

    def handler(req, tag):
        if req.system.endswith(REWRITE_INSTRUCTIONS):
            assert rewrite is not None, "no rewrite expected"
            return rewrite
        return next(it)

    return handler


def _stages(llm: FakeLLM) -> list[str]:
    return [t.split(":")[0] for t in llm.tags()]


def _holding(items: dict, symbol: str) -> dict:
    return next(h for h in items["holdings"] if h["symbol"] == symbol)


async def test_oct_13_replay_drops_the_one_sector_item_and_publishes_the_rest() -> None:
    settings = _settings()
    storage, prof, brief = _stored(settings, email_teaser=FALSE_TEASER)
    n = [h.symbol for h in brief.holdings].index("NVDA")
    llm = FakeLLM(_router([_fail(_v(f"holdings[{n}].sections.sector[0].summary")), PASS]))

    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}

    assert _stages(llm) == ["review", "re-review"]  # no rewrite call
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert record.status == "ready" and record.review_status == "rewritten"
    nvda = _holding(record.items, "NVDA")
    assert nvda["sections"]["sector"] == [] and len(nvda["sections"]["company"]) == 2
    assert nvda["coverage"] == "full"
    before = brief.model_dump(mode="json")
    for symbol in ("AAPL", "TSM", "MSFT"):
        assert _holding(record.items, symbol) == _holding(before, symbol)  # everything else intact
    teaser = "News today on AAPL, NVDA and TSM. Read the full brief for details. Quiet: MSFT."
    assert record.items["email_teaser"] == teaser and record.items["sms_text"] == teaser
    assert "no new developments" not in record.html and record.sms_text.startswith(teaser)
    notes = record.review_notes
    assert notes["trimmed"] is True
    assert notes["dropped"] == [
        {"field": f"holdings[{n}].sections.sector[0].summary", "rule": "missing_attribution", "symbol": "NVDA",
         "headline": "Tariff review covers NVDA's chips"},
    ]  # fmt: skip


def test_symbol_ref_and_featured_item_fields_name_the_same_holding_item() -> None:
    settings = _settings()
    _, _, brief = _stored(settings)
    i = next(i for i, item in enumerate(brief.items) if item.symbol == "AAPL")
    assert brief.items[i].headline == "AAPL named in a supply deal"
    for field in (
        "holdings[AAPL].sections.company[0].headline",
        "holdings[aapl].company[0]",
        "AAPL.company.0.headline",
        f"items[{i}].body",
    ):
        trim = trim_brief(brief, [Violation(rule="other", field=field, excerpt="x", explanation="x")])
        assert not trim.unmapped, field
        aapl = next(h for h in trim.brief.holdings if h.symbol == "AAPL")
        assert [it.headline for it in aapl.sections["company"]] == ["AAPL files an update"], field
        assert [d["headline"] for d in trim.dropped] == ["AAPL named in a supply deal"], field
        assert all(item.symbol != "AAPL" for item in trim.brief.items), field  # the featured copy goes too


def test_a_holding_that_loses_every_item_is_quiet() -> None:
    _, _, brief = _stored(_settings())
    trim = trim_brief(
        brief,
        [
            Violation(rule="other", field="holdings[TSM].sections.company", excerpt="x", explanation="x"),
            Violation(rule="other", field="TSM.sector.0.summary", excerpt="x", explanation="x"),
        ],
    )
    tsm = next(h for h in trim.brief.holdings if h.symbol == "TSM")
    assert tsm.coverage == "quiet" and tsm.materiality == 0 and not any(tsm.sections.values())
    assert "TSM" in trim.brief.quiet_holdings
    assert trim.brief.email_teaser == (
        "News today on AAPL and NVDA. Read the full brief for details. Quiet: TSM and MSFT."
    )


async def test_a_theme_citing_the_dropped_items_section_goes_and_the_rest_pass_the_theme_check() -> None:
    settings = _settings(**preview())
    storage, prof, brief = _stored(settings)
    assert len(brief.themes) == 2
    ctx = context_for(storage, prof, RUN_DATE, settings)
    trim = trim_brief(brief, [Violation(rule="other", field="NVDA.sector.0", excerpt="x", explanation="x")])
    # The tariff theme cites NVDA.sector.0; the deal theme (AAPL and NVDA Company items) is untouched.
    assert [t.text for t in trim.removed_themes] == [
        f"Today's story “{SHARED_HEADLINE}” mentions AAPL, NVDA and TSM"
    ]
    trimmed = _accept_trim(trim, ctx, notes := {})
    assert _theme_checks(trimmed, ctx) == [] and precheck(trimmed, ctx) == []
    assert notes["themes_removed"] is True and [t.refs for t in trimmed.themes] == [
        ["AAPL.company.0", "NVDA.company.0"]
    ]

    llm = FakeLLM(_router([_fail(_v("holdings[NVDA].sections.sector[0].summary")), PASS]))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert _stages(llm) == ["review", "re-review"]
    assert len(storage.get_brief(USER_ID, RUN_DATE).items["themes"]) == 1


async def test_a_teaser_only_violation_rebuilds_the_teaser_by_code() -> None:
    settings = _settings()
    # Story 4.15: FALSE_TEASER's "your other holdings" is now fixed by the pre-check before any review.
    storage, prof, _ = _stored(settings, email_teaser="NVDA and TSM have no new developments.")
    llm = FakeLLM(_router([_fail(_v("email_teaser", "missing_source", "no new developments")), PASS]))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert _stages(llm) == ["review", "re-review"]
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert record.items["email_teaser"].startswith("News today on AAPL, NVDA and TSM.")
    assert record.review_notes["dropped"] == [] and "email_teaser" in record.review_notes["rebuilt"]
    assert all(h["sections"] for h in record.items["holdings"])  # nothing else changed


async def test_a_market_violation_blanks_the_market_summary_and_the_brief_still_renders() -> None:
    settings = _settings()
    storage, prof, _ = _stored(settings)
    llm = FakeLLM(_router([_fail(_v("market.summary", "prediction_as_fact", "Futures")), PASS]))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert record.items["market"] == {"summary": "", "source_urls": []}
    assert record.status == "ready" and record.html


async def test_a_violation_code_cannot_place_still_gets_the_rewrite_and_a_code_built_teaser() -> None:
    settings = _settings()
    storage, prof, _ = _stored(settings)
    rewrite = output(email_teaser=FALSE_TEASER, sms_text=FALSE_TEASER).model_dump(mode="json")
    llm = FakeLLM(_router([_fail(_v("title", "other", "Your brief")), PASS], rewrite))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert _stages(llm) == ["review", "rewrite", "re-review"]
    record = storage.get_brief(USER_ID, RUN_DATE)
    teaser = "News today on AAPL, NVDA and TSM. Read the full brief for details. Quiet: MSFT."
    assert record.items["email_teaser"] == teaser and record.items["sms_text"] == teaser
    notes = record.review_notes
    assert "trimmed" not in notes and notes["rebuilt"] == ["email_teaser", "sms_text"]


async def test_a_second_failure_gets_one_more_trim_and_a_final_review() -> None:
    settings = _settings()
    storage, prof, _ = _stored(settings)
    reviews = [_fail(_v("NVDA.sector.0")), _fail(_v("AAPL.sector.0")), PASS]
    llm = FakeLLM(_router(reviews))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert _stages(llm) == ["review", "re-review", "final-review"]
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert [d["symbol"] for d in record.review_notes["dropped"]] == ["NVDA", "AAPL"]
    assert record.review_notes["third"]["passed"] is True


async def test_four_failed_rounds_flag_the_brief_and_no_fifth_round_runs() -> None:
    """Story 4.15: REVIEW_MAX_ROUNDS (default 4, was 3) caps the rounds; every round is a full review."""
    settings = _settings()
    storage, prof, _ = _stored(settings)
    reviews = [_fail(_v(f)) for f in ("NVDA.sector.0", "AAPL.sector.0", "TSM.sector.0", "AAPL.company.0")]
    llm = FakeLLM(_router(reviews))  # a fifth review would raise StopIteration
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "flagged"}
    assert _stages(llm) == ["review", "re-review", "final-review", "final-review"]
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert record.status == "draft" and record.review_status == "flagged"
    assert record.review_notes["rejected_rewrite"]["holdings"]
    assert record.review_notes["held"] == "out_of_rounds" and record.review_notes["fourth"]["passed"] is False


async def test_a_second_failure_code_cannot_place_gets_the_unused_rewrite() -> None:
    """Story 4.15: the one rewrite may be spent in any round (was round 1 only)."""
    settings = _settings()
    storage, prof, _ = _stored(settings)
    reviews = [_fail(_v("NVDA.sector.0")), _fail(_v("title", "other", "Your brief")), PASS]
    llm = FakeLLM(_router(reviews, output().model_dump(mode="json")))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert _stages(llm) == ["review", "re-review", "rewrite", "final-review"]


async def test_a_failure_code_cannot_place_after_the_rewrite_is_used_flags_without_a_second_one() -> None:
    settings = _settings()
    storage, prof, _ = _stored(settings)
    title = _fail(_v("title", "other", "Your brief"))
    llm = FakeLLM(_router([title, title], output().model_dump(mode="json")))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "flagged"}
    assert _stages(llm) == ["review", "rewrite", "re-review"]
    assert storage.get_brief(USER_ID, RUN_DATE).review_notes["held"] == "not_fixable"


async def test_a_re_review_outage_after_a_trim_leaves_the_brief_pending() -> None:
    settings = _settings()
    storage, prof, _ = _stored(settings)
    llm = FakeLLM(_router([_fail(_v("NVDA.sector.0")), LLMError("overloaded")]))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "pending"}
    assert storage.get_brief(USER_ID, RUN_DATE).status == "draft"


async def test_a_flagged_brief_raises_one_founder_alert() -> None:
    storage = InMemoryStorage()
    statuses = {USER_ID: "flagged", "other": "rewritten"}
    await _alert_flagged(storage, _settings(), None, RUN_DATE, statuses)  # type: ignore[arg-type]
    await _alert_flagged(storage, _settings(), None, RUN_DATE, statuses)  # type: ignore[arg-type]
    assert list(storage.ops_alerts) == [("brief_flagged", f"{RUN_DATE}:{USER_ID}")]


async def test_the_rewrite_path_keeps_the_themes_when_no_violation_is_about_one() -> None:
    settings = _settings(**preview())
    storage, prof, _ = _stored(settings)
    llm = FakeLLM(
        _router(
            [_fail(_v("NVDA.sector.0"), _v("title", "other", "Your brief")), PASS],
            output().model_dump(mode="json"),
        )
    )
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert _stages(llm) == ["review", "rewrite", "re-review"]
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert len(record.items["themes"]) == 2 and "themes_removed" not in record.review_notes


async def test_when_every_item_is_dropped_the_intro_teaser_and_sms_are_code_built() -> None:
    """QA S1: an intro describing dropped items is not left behind."""
    settings = _settings(
        review_min_items_to_send=0
    )  # Story 4.15's threshold would hold it (test_safe_rewrite)
    storage, prof, _ = _stored(settings, intro="AAPL, NVDA and TSM all had chip news.")
    every = [
        _v(f"holdings[{s}].sections.{k}") for s in ("AAPL", "NVDA", "TSM") for k in ("company", "sector")
    ]
    llm = FakeLLM(_router([_fail(*every), PASS]))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert _stages(llm) == ["review", "re-review"]
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert record.status == "ready"
    assert record.items["intro"] == "Today's brief has no new company news."
    nothing = "No new company news in today's brief."
    assert record.items["email_teaser"] == nothing and record.items["sms_text"] == nothing
    assert all(h["coverage"] == "quiet" for h in record.items["holdings"])
    assert "intro" in record.review_notes["rebuilt"]


def test_an_intro_naming_a_symbol_left_with_no_news_is_rebuilt() -> None:
    _, _, brief = _stored(_settings(), intro="TSM had chip news.")
    tsm = [Violation(rule="other", field=f"holdings[TSM].sections.{k}", excerpt="x", explanation="x")
           for k in ("company", "sector")]  # fmt: skip
    assert trim_brief(brief, tsm).brief.intro == "Today's brief has news on AAPL and NVDA."
    # An intro that doesn't mention what was dropped is kept.
    one = [Violation(rule="other", field="NVDA.sector.0", excerpt="x", explanation="x")]
    assert trim_brief(brief, one).brief.intro == "TSM had chip news."


async def test_blanking_the_market_rebuilds_the_teaser_and_sms() -> None:
    """QA S2: the old teaser may describe the market."""
    settings = _settings()
    storage, prof, _ = _stored(settings, email_teaser="Futures slid on rate fears.", sms_text="Futures slid.")
    llm = FakeLLM(_router([_fail(_v("market.summary", "prediction_as_fact", "Futures")), PASS]))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    record = storage.get_brief(USER_ID, RUN_DATE)
    teaser = "News today on AAPL, NVDA and TSM. Read the full brief for details. Quiet: MSFT."
    assert record.items["email_teaser"] == teaser and record.items["sms_text"] == teaser


@pytest.mark.parametrize("field", ["learning_note.explanation", "themes[0].text"])
async def test_a_trim_that_changes_nothing_falls_back_to_the_rewrite(field: str) -> None:
    """QA S3: the brief has no learning note and no themes, so the trim can't have fixed the problem."""
    settings = _settings()
    storage, prof, brief = _stored(settings)
    assert brief.learning_note is None and not brief.themes
    llm = FakeLLM(_router([_fail(_v(field, "other", "x")), PASS], output().model_dump(mode="json")))
    assert await review(storage, llm, settings, RUN_DATE, [prof], use_batch=False) == {USER_ID: "rewritten"}
    assert _stages(llm) == ["review", "rewrite", "re-review"]
    assert "trimmed" not in storage.get_brief(USER_ID, RUN_DATE).review_notes


async def test_a_dry_run_raises_no_brief_flagged_alert(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    """QA N3."""
    from research import run as run_module
    from tests.test_pipeline import DEMO, DEMO_USER

    async def flagged(*args, **kwargs):
        return {DEMO_USER: "flagged"}

    monkeypatch.setattr(run_module, "review", flagged)
    args = run_module.parse_args(
        ["--stage", "review", "--date", "2026-09-16", "--fixtures", str(DEMO), "--dry-run", "--no-batch",
         "--out", str(tmp_path)]
    )  # fmt: skip
    storage = InMemoryStorage.from_fixture(DEMO)
    await run_module.run_pipeline(args, _settings(), storage, FakeLLM(_router([])), http=None)
    assert storage.ops_alerts == {}
