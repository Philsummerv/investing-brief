import re
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from research.agents.claude_client import LLMError
from research.agents.composer import build_context, composer_system
from research.agents.reviewer import (
    REVIEWER_SYSTEM_FORMAT_ONLY,
    REVIEWER_SYSTEM_GOAL_AWARE,
    REWRITE_INSTRUCTIONS,
    review,
    review_request,
    reviewer_system,
    rewrite_request,
)
from research.deliver.deliverer import deliver
from research.models import Violation
from research.policy import DISCLAIMER_LONG, SMS_FOOTER
from tests.helpers import (
    RUN_DATE,
    USER_ID,
    FakeLLM,
    FakeSenders,
    good_brief,
    make_settings,
    profile,
    seeded_storage,
)

PASS = {"passed": True, "violations": [], "summary": "Compliant."}
FAIL = {
    "passed": False,
    "violations": [
        {
            "rule": "timing_call",
            # Story 4.14: a field the trim can't place (an item would be dropped by code instead of rewritten).
            "field": "title",
            "excerpt": "ahead of earnings",
            "explanation": "Timing.",
        }
    ],
    "summary": "Timing language.",
}


def _storage_with_brief(brief):
    storage = seeded_storage()
    storage.upsert_brief(USER_ID, RUN_DATE, title=brief.title, items=brief.model_dump(mode="json"))
    return storage


def _router(review_outputs: list, rewrite_output=None):
    reviews = iter(review_outputs)

    def handler(req, tag):
        if req.system in (REVIEWER_SYSTEM_FORMAT_ONLY, REVIEWER_SYSTEM_GOAL_AWARE):
            return next(reviews)
        if req.system.endswith(REWRITE_INSTRUCTIONS):
            return rewrite_output
        raise AssertionError(f"unexpected request {tag}")

    return handler


@pytest.mark.parametrize("use_batch", [True, False])
async def test_clean_brief_passes_and_is_rendered(use_batch: bool) -> None:
    storage = _storage_with_brief(good_brief())
    llm = FakeLLM(_router([PASS]))

    result = await review(storage, llm, make_settings(), RUN_DATE, [profile()], use_batch=use_batch)

    assert result == {USER_ID: "passed"}
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert record.status == "ready" and record.review_status == "passed"
    assert DISCLAIMER_LONG in record.html
    assert record.sms_text.endswith(SMS_FOOTER)
    assert record.review_notes["first"]["passed"] is True


async def test_precheck_failure_is_rewritten_then_passes() -> None:
    bad = good_brief()
    bad.title = "You should buy more before the dividend is paid."
    storage = _storage_with_brief(bad)
    llm = FakeLLM(_router([PASS], rewrite_output=good_brief().model_dump(mode="json")))

    result = await review(storage, llm, make_settings(), RUN_DATE, [profile()], use_batch=True)

    assert result == {USER_ID: "rewritten"}
    # The regex pre-check fails the first round without spending a model call on review.
    assert [t.split(":")[0] for t in llm.tags()] == ["rewrite", "re-review"]
    rewrite_prompt = llm.calls[0][1].user
    assert "You should buy more" in rewrite_prompt and "directive_language" in rewrite_prompt
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert record.status == "ready" and record.review_status == "rewritten"
    assert "You should buy" not in record.html
    assert record.review_notes["first"]["source"] == "precheck"


async def test_failed_rewrite_is_flagged_and_never_delivered() -> None:
    storage = _storage_with_brief(good_brief())
    still_bad = good_brief()
    still_bad.title = "Consider this ahead of earnings."
    llm = FakeLLM(_router([FAIL, FAIL], rewrite_output=still_bad.model_dump(mode="json")))

    result = await review(storage, llm, make_settings(), RUN_DATE, [profile()], use_batch=False)

    assert result == {USER_ID: "flagged"}
    record = storage.get_brief(USER_ID, RUN_DATE)
    assert record.review_status == "flagged" and record.status == "draft"
    assert record.html is None
    assert record.review_notes["second"]["violations"][0]["rule"] == "timing_call"

    senders = FakeSenders()
    now = datetime(2026, 9, 16, 12, 0, tzinfo=UTC)
    report = await deliver(storage, make_settings(), [profile()], now=now, senders=senders)
    assert senders.sent == [] and report.sent == []


async def test_rewrite_error_flags() -> None:
    storage = _storage_with_brief(good_brief())
    llm = FakeLLM(_router([FAIL], rewrite_output=LLMError("refused")))
    result = await review(storage, llm, make_settings(), RUN_DATE, [profile()], use_batch=True)
    assert result == {USER_ID: "flagged"}


async def test_review_outage_leaves_brief_pending_for_rerun() -> None:
    storage = _storage_with_brief(good_brief())
    llm = FakeLLM(_router([LLMError("overloaded")]))
    result = await review(storage, llm, make_settings(), RUN_DATE, [profile()], use_batch=True)
    assert result == {USER_ID: "pending"}
    assert storage.get_brief(USER_ID, RUN_DATE).status == "draft"

    llm.handler = _router([PASS])
    assert await review(storage, llm, make_settings(), RUN_DATE, [profile()], use_batch=True) == {
        USER_ID: "passed"
    }


async def test_item_without_sources_fails_precheck() -> None:
    brief = good_brief()
    # A second item, rated 4, so the brief is still worth sending without the first (Story 4.15 threshold).
    brief.items.append(brief.items[0].model_copy(update={"headline": "Apple names a CFO", "materiality": 4}))
    brief.items[0].source_urls = []
    storage = _storage_with_brief(brief)
    llm = FakeLLM(_router([PASS], rewrite_output=good_brief().model_dump(mode="json")))
    settings = make_settings()
    assert await review(storage, llm, settings, RUN_DATE, [profile()], use_batch=True) == {
        USER_ID: "rewritten"
    }
    notes = storage.get_brief(USER_ID, RUN_DATE).review_notes
    # Story 4.14: the unsourced item is dropped by code; no rewrite call. Story 4.15: before the first review is spent.
    assert [t.split(":")[0] for t in llm.tags()] == ["review"] and notes["first"]["passed"] is True
    assert notes["dropped"][0]["field"] == "items[0].source_urls" and notes["trimmed"] is True
    assert notes["dropped"][0]["rule"] == "missing_source"


@pytest.mark.parametrize("mode", ["format_only", "goal_aware"])
async def test_review_and_rewrite_follow_personalization_mode(mode: str) -> None:
    bad = good_brief()
    bad.title = "You should buy more before the dividend is paid."
    storage = _storage_with_brief(bad)
    note = {"symbol": "AAPL", "text": "Buybacks are one way companies return cash, alongside dividends."}
    llm = FakeLLM(
        _router([PASS], rewrite_output=good_brief().model_dump(mode="json") | {"goal_notes": [note]})
    )
    settings = make_settings(personalization_mode=mode)

    assert await review(storage, llm, settings, RUN_DATE, [profile()], use_batch=True) == {
        USER_ID: "rewritten"
    }
    rewrite_req = llm.calls[0][1]
    review_req = llm.calls[1][1]
    assert rewrite_req.system.startswith(composer_system(mode))
    assert f"<personalization_mode>{mode}</personalization_mode>" in review_req.user
    assert review_req.system == reviewer_system(mode)
    stored = storage.get_brief(USER_ID, RUN_DATE).items["items"][0]["relevance_to_goals"]
    assert (stored == "") is (mode == "format_only")


async def test_review_rounds_share_the_review_deadline() -> None:
    bad = good_brief()
    bad.title = "You should buy more before the dividend is paid."
    storage = _storage_with_brief(bad)
    llm = FakeLLM(_router([PASS], rewrite_output=good_brief().model_dump(mode="json")))
    expected = datetime(2026, 9, 16, 6, 50, tzinfo=ZoneInfo("America/New_York"))
    early = lambda: datetime(2026, 9, 16, 6, 0, tzinfo=ZoneInfo("America/New_York"))  # noqa: E731
    await review(
        storage, llm, make_settings(), RUN_DATE, [profile()], use_batch=True, deadline=expected, clock=early
    )
    # QA L4: only the first round is a batch (it gets the deadline); the rewrite and re-review run directly.
    assert llm.deadlines == {"review": expected}
    assert [t.split(":")[0] for t in llm.tags()] == ["rewrite", "re-review"]
    # QA N2: the direct calls carry the deadline too, so each must start and finish before 06:50.
    assert set(llm.direct_deadlines.values()) == {expected}


async def test_later_rounds_stop_at_the_review_deadline_and_the_founder_is_told() -> None:
    bad = good_brief()
    bad.title = "You should buy more before the dividend is paid."
    storage = _storage_with_brief(bad)
    llm = FakeLLM(_router([PASS], rewrite_output=good_brief().model_dump(mode="json")))
    deadline = datetime(2026, 9, 16, 6, 50, tzinfo=ZoneInfo("America/New_York"))
    late = lambda: deadline  # noqa: E731
    result = await review(
        storage, llm, make_settings(), RUN_DATE, [profile()], use_batch=False, deadline=deadline, clock=late
    )
    assert result == {USER_ID: "pending"}
    assert [t.split(":")[0] for t in llm.tags()] == ["rewrite"]  # no re-review after the deadline
    assert storage.get_brief(USER_ID, RUN_DATE).status == "draft"
    from research.run import _alert_flagged

    await _alert_flagged(storage, make_settings(), None, RUN_DATE, result)  # type: ignore[arg-type]
    assert list(storage.ops_alerts) == [("brief_flagged", f"{RUN_DATE}:{USER_ID}:pending")]


def _normalized(text: str) -> str:
    """Lower-case with markdown emphasis and code marks removed, so split phrases can't hide."""
    return " ".join(re.sub(r"[*_`#>]", " ", text).lower().split())


def test_format_only_reviewer_and_rewrite_prompts_have_no_goal_language() -> None:
    prof = profile(
        questionnaire={
            "goals": ["income"],
            "time_horizon": "3_10y",
            "risk_score": 2,
            "experience": "beginner",
        }
    )
    storage = seeded_storage(prof)
    ctx = build_context(storage, prof, RUN_DATE, mode="format_only")
    brief = good_brief(intro="Apple expanded its buyback.")
    brief.items[0].relevance_to_goals = ""
    violation = Violation(rule="timing_call", field="items[0].body", excerpt="x", explanation="Timing.")
    settings = make_settings()
    for req in (review_request(brief, ctx, settings), rewrite_request(brief, [violation], ctx, settings)):
        text = _normalized(req.system + " " + req.user)
        assert "goal" not in text
    assert "stated goals" in _normalized(reviewer_system("goal_aware"))


def test_brief_writing_defaults_to_haiku_and_the_reviewer_verdict_stays_on_sonnet() -> None:
    """Founder decision 2026-10-04: composer and rewrite on Haiku 4.5, research and the verdict on Sonnet."""
    from research.agents.composer import compose_request

    prof = profile()
    ctx = build_context(seeded_storage(prof), prof, RUN_DATE, mode="format_only")
    brief = good_brief()
    violation = Violation(rule="timing_call", field="items[0].body", excerpt="x", explanation="Timing.")
    settings = make_settings()

    compose = compose_request(ctx, settings)
    rewrite = rewrite_request(brief, [violation], ctx, settings)
    verdict = review_request(brief, ctx, settings)
    assert compose.model == rewrite.model == "claude-haiku-4-5"
    assert verdict.model == settings.model_ticker_analyst == settings.model_macro == "claude-sonnet-5"
    for r in (compose, rewrite):
        params = r.base_params()
        assert "thinking" not in params and "effort" not in params.get("output_config", {})
        assert params["output_config"]["format"]["type"] == "json_schema"
    assert verdict.base_params()["thinking"] == {"type": "adaptive"}
