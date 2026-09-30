"""Regression tests for QA findings SMS-001, SMS-002, SMS-003, KB-001, KB-003 and the model-aware guard retry
(CHAT-TOOLS-001 is in test_tools.py)."""

import json
import logging
import time

import pytest
from fastapi.testclient import TestClient

from chat.assistant import MID_CONVERSATION_SYSTEM_MODELS, with_guard_reminder
from chat.db import InMemoryStorage, NewKbChunk, PostgresStorage
from chat.keywords import ConsentNotPersistedError, Keyword, classify_keyword, handle_sms_keyword
from chat.tools import ToolContext, execute_tool
from tests.conftest import (
    PHONE,
    TODAY,
    USER_ID,
    FakeClaude,
    make_app,
    make_assistant,
    response,
    text_block,
)
from tests.test_app import signed_sms

# --- SMS-003: an opt-out is never dropped silently ------------------------------------


class FlakyStorage(InMemoryStorage):
    """Fails the named storage calls a set number of times, then (optionally) hangs or succeeds."""

    def __init__(self, source: InMemoryStorage, failures: dict[str, int], delay: float = 0.0) -> None:
        super().__init__()
        self.__dict__.update({k: v for k, v in source.__dict__.items() if k != "_lock"})
        self.failures = dict(failures)
        self.delay = delay

    def _maybe_fail(self, name: str) -> None:
        if self.delay:
            time.sleep(self.delay)
        if self.failures.get(name, 0) > 0:
            self.failures[name] -= 1
            raise ConnectionError(f"{name}: database unavailable")

    def get_profile_by_phone(self, phone_e164, *, verified_only=True):
        self._maybe_fail("get_profile_by_phone")
        return super().get_profile_by_phone(phone_e164, verified_only=verified_only)

    def set_sms_opted_out(self, user_id, opted_out):
        self._maybe_fail("set_sms_opted_out")
        super().set_sms_opted_out(user_id, opted_out)

    def insert_consent(self, *args, **kwargs):
        self._maybe_fail("insert_consent")
        super().insert_consent(*args, **kwargs)


def test_stop_succeeds_after_one_storage_failure(storage, settings, caplog):
    flaky = FlakyStorage(storage, {"set_sms_opted_out": 1})
    app, sms, _ = make_app(flaky, settings, FakeClaude())
    r = signed_sms(TestClient(app), settings, "STOP")
    assert r.status_code == 200 and "unsubscribed" in r.text
    assert flaky.profiles[USER_ID].sms_opted_out is True
    assert [c["type"] for c in flaky.consents] == ["sms_opt_out"]
    assert "retrying once" in caplog.text and "ALERT" not in caplog.text


@pytest.mark.parametrize("failing", ["set_sms_opted_out", "insert_consent", "get_profile_by_phone"])
def test_stop_storage_failure_returns_500_without_confirmation(storage, settings, caplog, failing):
    flaky = FlakyStorage(storage, {failing: 99})
    claude = FakeClaude()
    app, sms, _ = make_app(flaky, settings, claude)
    with caplog.at_level(logging.ERROR):
        r = signed_sms(TestClient(app), settings, "stop texting me")
    assert r.status_code == 500
    assert "unsubscribed" not in r.text and "<Message>" not in r.text
    assert flaky.consents == [] and sms.sent == [] and claude.calls == []
    assert "ALERT sms_consent_not_persisted" in caplog.text
    assert PHONE not in caplog.text  # the phone number is masked in logs


def test_start_storage_failure_returns_500(storage, settings):
    storage.profiles[USER_ID].sms_opted_out = True
    flaky = FlakyStorage(storage, {"insert_consent": 99})
    app, _, _ = make_app(flaky, settings, FakeClaude())
    r = signed_sms(TestClient(app), settings, "START")
    assert r.status_code == 500 and "resubscribed" not in r.text


def test_keyword_timeout_returns_500_and_never_confirms_later(storage, settings, caplog):
    settings.sms_sync_reply_seconds = 0.05
    flaky = FlakyStorage(storage, {}, delay=0.3)
    app, sms, _ = make_app(flaky, settings, FakeClaude())
    with caplog.at_level(logging.ERROR):
        r = signed_sms(TestClient(app), settings, "STOP")
    assert r.status_code == 500
    assert "ALERT sms_keyword_timeout" in caplog.text
    app.state.executor.shutdown(wait=True)
    # The slow run finished and saved the opt-out, but the confirmation is left to Twilio's retry.
    assert flaky.profiles[USER_ID].sms_opted_out is True and sms.sent == []


def test_help_needs_no_storage(storage, settings):
    flaky = FlakyStorage(storage, {"get_profile_by_phone": 99})
    app, _, _ = make_app(flaky, settings, FakeClaude())
    r = signed_sms(TestClient(app), settings, "HELP")
    assert r.status_code == 200 and "help@example.com" in r.text


def test_handle_sms_keyword_raises_instead_of_confirming(storage, settings):
    flaky = FlakyStorage(storage, {"set_sms_opted_out": 2})
    with pytest.raises(ConsentNotPersistedError):
        handle_sms_keyword(flaky, settings, PHONE, "STOP")
    assert flaky.consents == []


# --- SMS-002: common opt-out phrasings ---------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "please stop",
        "STOP please",
        "Stop now",
        "STOP ALL",
        "stop all please",
        "opt-out",
        "Opt-Out!",
        "opt out please",
        "unsubscribe please",
        "please unsubscribe",
        "I said stop",
        "stop 🙏",
        "🛑 STOP 🛑",
        "“STOP”",
        "‘stop’",
        "«STOP»",
        '"stop"',
        "STOP!!!",
        "stop.",
        "  stop \n",
        "ＳＴＯＰ",  # full-width letters, folded by NFKC
        "Cancel please",
        "quit now",
        "Revoke!",
        "please stop texting me 🙏",
    ],
)
def test_sms_002_opt_out_variants(text):
    assert classify_keyword(text) is Keyword.STOP


@pytest.mark.parametrize(
    "text",
    [
        "should I stop buying index funds?",
        "is it time to end my position in X",
        "What is a stop-loss order?",
        "should I cancel my limit order?",
        "don't stop",
        "please don't remove me",
        "don't stop texting me, this is great",
        "stop all good thanks",
        "thank you",
        "all",
        "Why did NVDA stop falling today?",
        "Endless questions: what's an ETF?",
        "stop " * 20 + "buying",
    ],
)
def test_sms_002_negatives_still_pass(text):
    assert classify_keyword(text) is not Keyword.STOP


@pytest.mark.parametrize(("text", "keyword"), [("“START”", Keyword.START), ("help 🙏", Keyword.HELP)])
def test_start_and_help_normalized(text, keyword):
    assert classify_keyword(text) is keyword


# --- KB-001: chat_focus is only a tie-breaker ---------------------------------------------


class NoEmbedder:
    def embed(self, texts, input_type):
        return [[1.0, 0.0] for _ in texts]


def kb_ctx(storage, **kw):
    return ToolContext(storage=storage, profile=storage.get_profile(USER_ID), today=TODAY, **kw)


def test_kb_001_best_off_focus_match_beats_weak_on_focus_chunk(storage):
    # The user's chat_focus is "dividends".
    storage.kb_replace_corpus(
        "2026-09-16",
        [
            NewKbChunk("g", "Bond yields and duration", None, "macro", "bond yield duration bond duration yield rates"),
            NewKbChunk("g", "Dividend yield", None, "dividends", "a dividend yield is a ratio"),
        ],
    )
    content, _ = execute_tool(kb_ctx(storage), "search_knowledge_base", {"query": "bond yield duration"})
    titles = [r["title"] for r in json.loads(content)["results"]]
    assert titles == ["Bond yields and duration", "Dividend yield"]


def test_kb_001_focus_breaks_exact_ties(storage):
    storage.kb_replace_corpus(
        "2026-09-16",
        [
            # Only the full-text list finds this one (no embedding) -> rank 0 there.
            NewKbChunk("g", "Alpha explainer", None, "macro", "alpha"),
            # Only the vector list finds this one (no keyword match) -> rank 0 there. Same fused score.
            NewKbChunk("g", "Payout dates", None, "dividends", "record date", embedding=[1.0, 0.0]),
        ],
    )
    content, _ = execute_tool(kb_ctx(storage, embedder=NoEmbedder()), "search_knowledge_base", {"query": "alpha"})
    assert [r["title"] for r in json.loads(content)["results"]] == ["Payout dates", "Alpha explainer"]


# --- KB-003: newest ingested corpus version, not text-sorted max ---------------------------


def test_kb_003_latest_ingested_version_wins(storage):
    storage.kb_replace_corpus("2026-09-16", [NewKbChunk("g", "Dated corpus", None, "general", "diversification")])
    storage.kb_replace_corpus("test", [NewKbChunk("g", "Smoke test corpus", None, "general", "diversification")])
    storage.kb_replace_corpus("2026-09-20", [NewKbChunk("g", "Newer dated corpus", None, "general", "diversification")])

    content, _ = execute_tool(kb_ctx(storage), "search_knowledge_base", {"query": "diversification"})
    assert [r["title"] for r in json.loads(content)["results"]] == ["Newer dated corpus"]  # not "test" ('t' > '2')

    pinned, _ = execute_tool(
        kb_ctx(storage, corpus_version="test"), "search_knowledge_base", {"query": "diversification"}
    )
    assert [r["title"] for r in json.loads(pinned)["results"]] == ["Smoke test corpus"]


def test_kb_003_postgres_version_filter_uses_created_at():
    from chat.db import PostgresStorage

    captured = []
    pg = PostgresStorage.__new__(PostgresStorage)  # no pool: only the SQL is checked
    pg._all = lambda sql, params=(): captured.append(" ".join(sql.split())) or []
    pg.kb_search_fts("dividend", topic=None, limit=5, corpus_version=None)
    pg.kb_search_vector([0.1] * 3, topic=None, limit=5, corpus_version=None)
    for sql in captured:
        assert "order by max(created_at) desc limit 1" in sql
        assert "max(corpus_version)" not in sql


# --- SMS-001: STOP/START from a number with no profile is recorded against the number -------------

UNKNOWN = "+19999999999"


def test_sms_001_stop_from_unknown_number_records_consent_via_webhook(storage, settings):
    app, sms, _ = make_app(storage, settings, FakeClaude())
    r = signed_sms(TestClient(app), settings, "STOP", from_phone=UNKNOWN)
    assert r.status_code == 200 and "unsubscribed" in r.text
    [consent] = storage.consents
    assert (consent["user_id"], consent["type"], consent["channel_address"]) == (None, "sms_opt_out", UNKNOWN)
    assert '"STOP"' in consent["consent_text"] and UNKNOWN in consent["consent_text"]
    assert storage.profiles[USER_ID].sms_opted_out is False


def test_sms_001_start_from_unknown_number_records_opt_in(storage, settings):
    handle_sms_keyword(storage, settings, UNKNOWN, "STOP")
    result = handle_sms_keyword(storage, settings, UNKNOWN, "START")
    assert result is not None and result.keyword is Keyword.START
    assert [(c["user_id"], c["type"], c["channel_address"]) for c in storage.consents] == [
        (None, "sms_opt_out", UNKNOWN),
        (None, "sms_opt_in", UNKNOWN),
    ]


def test_sms_001_unknown_number_opt_out_is_never_dropped_silently(storage, settings, caplog):
    flaky = FlakyStorage(storage, {"insert_consent": 99})
    app, sms, _ = make_app(flaky, settings, FakeClaude())
    with caplog.at_level(logging.ERROR):
        r = signed_sms(TestClient(app), settings, "STOP", from_phone=UNKNOWN)
    assert r.status_code == 500 and "unsubscribed" not in r.text
    assert flaky.consents == [] and sms.sent == []
    assert "ALERT sms_consent_not_persisted" in caplog.text and UNKNOWN not in caplog.text


def test_sms_001_unknown_number_opt_out_retries_once(storage, settings):
    flaky = FlakyStorage(storage, {"insert_consent": 1})
    app, _, _ = make_app(flaky, settings, FakeClaude())
    r = signed_sms(TestClient(app), settings, "STOP", from_phone=UNKNOWN)
    assert r.status_code == 200 and [c["user_id"] for c in flaky.consents] == [None]


@pytest.mark.parametrize(
    ("type_", "channel_address"),
    [("email_unsubscribe", "a@example.com"), ("sms", UNKNOWN), ("sms_opt_out", None), ("sms_opt_in", "")],
)
def test_sms_001_consent_without_user_matches_subject_check(storage, type_, channel_address):
    # Mirrors consents_subject_check in migration 20260916030000_qa_fixes.sql.
    with pytest.raises(ValueError):
        storage.insert_consent(None, type_, "text", "v", channel_address=channel_address)
    assert storage.consents == []


def test_sms_001_postgres_inserts_null_user_for_unknown_number():
    captured = []
    pg = PostgresStorage.__new__(PostgresStorage)  # no pool: only the SQL and parameters are checked
    pg._exec = lambda sql, params=(): captured.append((" ".join(sql.split()), params))
    pg.insert_consent(None, "sms_opt_out", "text", "2026-09-16", channel_address=UNKNOWN)
    [(sql, params)] = captured
    assert sql.startswith("insert into public.consents (user_id, type, consent_text, version, ip, user_agent,")
    assert "user_hash" not in sql  # the trigger leaves it null when user_id is null
    assert params == (None, "sms_opt_out", "text", "2026-09-16", None, None, UNKNOWN)
    with pytest.raises(ValueError):
        pg.insert_consent(None, "email_unsubscribe", "text", "2026-09-16", channel_address="a@example.com")
    assert len(captured) == 1


# --- Guard retry: role "system" in messages only on allowlisted models ---------------------------


def guard_client():
    return FakeClaude(
        [
            response(text_block("Honestly, you should sell AAPL before earnings.")),
            response(text_block("Here are some things to weigh before earnings, with sources.")),
        ]
    )


@pytest.mark.parametrize("model", sorted(MID_CONVERSATION_SYSTEM_MODELS))
def test_guard_retry_uses_system_message_on_allowlisted_models(storage, settings, model):
    settings.model_chat = model
    client = guard_client()
    reply = make_assistant(storage, settings, client).respond(storage.get_profile(USER_ID), "web", "Sell AAPL?")
    assert reply.status == "guard_regenerated"
    first, retry = client.calls
    assert retry["model"] == model
    assert retry["messages"][-1]["role"] == "system" and "you_should_trade" in retry["messages"][-1]["content"]
    assert retry["system"] == first["system"]  # cached prefix untouched


@pytest.mark.parametrize("model", ["claude-sonnet-5", "claude-opus-4-6", "claude-haiku-4-5", "claude-opus-5-20260401"])
def test_guard_retry_uses_top_level_system_on_other_models(storage, settings, model):
    settings.model_chat = model
    client = guard_client()
    reply = make_assistant(storage, settings, client).respond(storage.get_profile(USER_ID), "web", "Sell AAPL?")
    assert reply.status == "guard_regenerated"
    first, retry = client.calls
    assert all(m["role"] != "system" for m in retry["messages"])
    assert retry["messages"] == first["messages"]
    assert retry["system"][: len(first["system"])] == first["system"]
    [extra] = retry["system"][len(first["system"]) :]
    assert extra["type"] == "text" and "you_should_trade" in extra["text"] and "cache_control" not in extra


def test_with_guard_reminder_does_not_mutate_inputs():
    system = [{"type": "text", "text": "policy"}]
    messages = [{"role": "user", "content": "hi"}]
    for model in ("claude-opus-5", "claude-sonnet-5"):
        with_guard_reminder(model, system, messages, "reminder")
    assert system == [{"type": "text", "text": "policy"}] and messages == [{"role": "user", "content": "hi"}]
