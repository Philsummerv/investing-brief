from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from research.agents.claude_client import LLMError
from research.agents.composer import composer_system
from research.agents.reviewer import REVIEWER_SYSTEM, REWRITE_INSTRUCTIONS, review
from research.deliver.deliverer import deliver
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
            "field": "items[0].body",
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
        if req.system == REVIEWER_SYSTEM:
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
    bad.items[0].body = "You should buy more before the dividend is paid."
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
    still_bad.items[0].body = "Consider this ahead of earnings."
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
    brief.items[0].source_urls = []
    storage = _storage_with_brief(brief)
    llm = FakeLLM(_router([PASS], rewrite_output=good_brief().model_dump(mode="json")))
    assert await review(storage, llm, make_settings(), RUN_DATE, [profile()], use_batch=True) == {
        USER_ID: "rewritten"
    }
    notes = storage.get_brief(USER_ID, RUN_DATE).review_notes
    assert notes["first"]["violations"][0]["rule"] == "missing_source"


@pytest.mark.parametrize("mode", ["format_only", "goal_aware"])
async def test_review_and_rewrite_follow_personalization_mode(mode: str) -> None:
    bad = good_brief()
    bad.items[0].body = "You should buy more before the dividend is paid."
    storage = _storage_with_brief(bad)
    llm = FakeLLM(_router([PASS], rewrite_output=good_brief().model_dump(mode="json")))
    settings = make_settings(personalization_mode=mode)

    assert await review(storage, llm, settings, RUN_DATE, [profile()], use_batch=True) == {
        USER_ID: "rewritten"
    }
    rewrite_req = llm.calls[0][1]
    review_req = llm.calls[1][1]
    assert rewrite_req.system.startswith(composer_system(mode))
    assert f"<personalization_mode>{mode}</personalization_mode>" in review_req.user
    assert "format_only" in REVIEWER_SYSTEM  # one stable system prompt covers both modes
    stored = storage.get_brief(USER_ID, RUN_DATE).items["items"][0]["relevance_to_goals"]
    assert (stored == "") is (mode == "format_only")


async def test_review_rounds_share_the_review_deadline() -> None:
    bad = good_brief()
    bad.items[0].body = "You should buy more before the dividend is paid."
    storage = _storage_with_brief(bad)
    llm = FakeLLM(_router([PASS], rewrite_output=good_brief().model_dump(mode="json")))
    expected = datetime(2026, 9, 16, 6, 50, tzinfo=ZoneInfo("America/New_York"))
    await review(storage, llm, make_settings(), RUN_DATE, [profile()], use_batch=True, deadline=expected)
    assert llm.deadlines == {"review": expected, "rewrite": expected, "re-review": expected}
