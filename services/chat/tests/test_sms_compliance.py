import json

import pytest
from fastapi.testclient import TestClient

from chat.assistant import format_reply
from chat.keywords import Keyword, classify_keyword, handle_sms_keyword, is_email_opt_out, is_plain_language_opt_out
from chat.policy import (
    DISCLAIMER_SHORT,
    DISCLAIMER_SMS,
    POLICY_PROMPTS,
    SMS_FOOTER,
    SMS_MAX_SEPTETS,
    build_system_prompt,
    gsm7_length,
    to_gsm7,
)
from chat.tools import ToolContext, execute_tool
from chat.twilio import TwilioRestSender, twiml_message
from tests.conftest import PHONE, TODAY, USER_ID, FakeClaude, make_app, make_assistant, response, text_block
from tests.test_app import signed_sms

# --- keywords -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("REVOKE", Keyword.STOP),
        ("opt out", Keyword.STOP),
        ("Opt  Out!", Keyword.STOP),
        ("OPTOUT", Keyword.STOP),
        ("yes", Keyword.START),
        ("Info", Keyword.HELP),
    ],
)
def test_expanded_keywords(text, expected):
    assert classify_keyword(text) is expected


@pytest.mark.parametrize(
    "text",
    [
        "stop texting me",
        "Please stop texting me!!",
        "stop messaging me",
        "Stop sending me texts",
        "stop sending these",
        "don't text me",
        "Don’t text me anymore",
        "do not text me",
        "never message me again",
        "remove me",
        "Remove me from this list please",
        "take me off your list",
        "no more texts",
        "No more messages, thanks",
        "unsubscribe me",
        "opt me out",
        "leave me alone",
    ],
)
def test_plain_language_opt_out(text):
    assert is_plain_language_opt_out(text)
    assert classify_keyword(text) is Keyword.STOP


@pytest.mark.parametrize(
    "text",
    [
        "should I stop buying index funds?",
        "Why did NVDA stop falling today?",
        "should I stop sending money to my IRA?",
        "what does it mean to remove a stock from an index?",
        "how do I take profits off the table?",
        "no more questions, thanks!",
        "please don't remove me",
        "don't stop texting me, this is great",
        "What is a stop-loss order?",
        "Endless questions: what's an ETF?",
        "is it time to end my position in X",
        "Is it time to END my position in AAPL?",
        "should I cancel my limit order?",
        # Plain-language phrases only count in short messages (<= 60 chars).
        "I read the brief and wanted to ask why remove me from consideration is a phrase in the filing?",
    ],
)
def test_not_an_opt_out(text):
    assert not is_plain_language_opt_out(text)
    assert classify_keyword(text) is not Keyword.STOP


def test_plain_language_opt_out_records_consent(storage, settings):
    result = handle_sms_keyword(storage, settings, PHONE, "Please stop texting me")
    assert result is not None and result.keyword is Keyword.STOP
    assert storage.profiles[USER_ID].sms_opted_out is True
    assert storage.consents[-1]["type"] == "sms_opt_out"
    assert storage.consents[-1]["channel_address"] == PHONE
    assert "Please stop texting me" in storage.consents[-1]["consent_text"]


def test_yes_only_opts_back_in_when_opted_out(storage, settings):
    assert handle_sms_keyword(storage, settings, PHONE, "yes") is None  # ordinary chat reply
    storage.profiles[USER_ID].sms_opted_out = True
    result = handle_sms_keyword(storage, settings, PHONE, "YES")
    assert result is not None and result.keyword is Keyword.START
    assert storage.profiles[USER_ID].sms_opted_out is False


# --- GSM-7 ------------------------------------------------------------------------


def test_to_gsm7_replacements_and_drops():
    text = "Rates rose — “a lot” – it’s…" + chr(0xA0) + "up 2%\t🚀 naïve ok ✓"
    assert to_gsm7(text) == 'Rates rose - "a lot" - it\'s... up 2%  naive ok '
    keep = "@£$¥ èé Ä ß ^{}\\[~]|€ newline\nok"
    assert to_gsm7(keep) == keep
    assert to_gsm7(DISCLAIMER_SMS) == DISCLAIMER_SMS
    assert to_gsm7(SMS_FOOTER) == SMS_FOOTER


def test_every_outbound_sms_path_is_gsm7():
    assert twiml_message("Hi — “there”").endswith('<Message>Hi - "there"</Message></Response>')
    formatted = format_reply("It’s up — see “Q3”…", "sms", first_of_day=True)
    assert formatted.startswith(DISCLAIMER_SMS)
    assert formatted == to_gsm7(formatted)

    sent = {}

    class FakeHttp:
        def post(self, url, auth, data):
            sent.update(data)
            return type("R", (), {"raise_for_status": lambda self: None})()

    TwilioRestSender("AC1", "tok", "+18005550100", http=FakeHttp()).send(PHONE, "Hello — world 🚀")
    assert sent["Body"] == "Hello - world "


def test_sms_chat_reply_uses_sms_disclaimer_and_gsm7(storage, settings):
    client = FakeClaude([response(text_block("Apple’s 8-K — a supplier deal “worth noting”."))])
    reply = make_assistant(storage, settings, client).respond(storage.get_profile(USER_ID), "sms", "news?")
    assert reply.text == f'{DISCLAIMER_SMS}\n\nApple\'s 8-K - a supplier deal "worth noting".\n\n{SMS_FOOTER}'


# --- SMS_ENABLED=false --------------------------------------------------------------


def test_sms_disabled_handles_keywords_but_never_calls_model(storage, settings):
    settings.sms_enabled = False
    claude = FakeClaude()
    app, sms, _ = make_app(storage, settings, claude)
    client = TestClient(app)

    r = signed_sms(client, settings, "Should I sell AAPL?")
    assert r.status_code == 200
    assert (
        "SMS chat isn't available yet - reply by email or on the web" in r.text
        and "https://app.example.com/chat" in r.text
    )
    assert claude.calls == [] and storage.messages == []

    r = signed_sms(client, settings, "HELP")
    assert "help@example.com" in r.text

    r = signed_sms(client, settings, "stop texting me")
    assert "unsubscribed" in r.text and storage.profiles[USER_ID].sms_opted_out is True

    r = signed_sms(client, settings, "what's new?")
    assert r.text.endswith("<Response></Response>")  # nothing further after an opt-out
    assert claude.calls == [] and sms.sent == []


# --- personalization mode -----------------------------------------------------------


def test_format_only_prompt_excludes_goals_and_risk(storage):
    profile = storage.get_profile(USER_ID)
    profile.questionnaire.update(
        {"drawdown_reaction": "hold", "account_types": ["roth_ira"], "interests": ["tech"], "exclusions": "crypto"}
    )
    policy, user = build_system_prompt(profile, "web", TODAY, "format_only")
    assert policy["text"] == POLICY_PROMPTS["format_only"]
    assert "Beginner investor" in user["text"]
    assert "plain, everyday words" in user["text"]
    assert "one-line plain definition" in user["text"]
    assert 'topic="dividends"' in user["text"]
    for leaked in (
        "Stated goals",
        "growth",
        "Time horizon",
        "risk tolerance: 3",
        "20% portfolio drop",
        "roth_ira",
        "Interests",
        "crypto",
    ):
        assert leaked not in user["text"]
    assert "do not know this user's goals" in policy["text"]


def test_goal_aware_prompt_includes_goals_and_risk(storage):
    profile = storage.get_profile(USER_ID)
    policy, user = build_system_prompt(profile, "web", TODAY, "goal_aware")
    assert policy["text"] == POLICY_PROMPTS["goal_aware"]
    assert "Stated goals: growth" in user["text"]
    assert "more than 10 years" in user["text"]
    assert "risk tolerance: 3" in user["text"]
    assert "Relate events to the goals" in policy["text"]


def test_assistant_passes_mode_to_prompt(storage, settings):
    for mode, expected in (("format_only", False), ("goal_aware", True)):
        settings.personalization_mode = mode
        client = FakeClaude([response(text_block("ok"))])
        make_assistant(storage, settings, client).respond(storage.get_profile(USER_ID), "email", "hi")
        assert ("Stated goals" in client.calls[0]["system"][1]["text"]) is expected


def test_holdings_tool_hides_position_sizes_in_format_only(storage):
    from chat.db import Holding

    storage.holdings[USER_ID] = [
        Holding(symbol="VTI", name="Vanguard Total Stock Market ETF", shares=10, weight_pct=60.0, account_type="ira"),
        Holding(symbol="AAPL", name="Apple Inc.", shares=5, weight_pct=40.0),
    ]
    base = {"storage": storage, "profile": storage.get_profile(USER_ID), "today": TODAY}

    content, _ = execute_tool(ToolContext(**base, personalization_mode="format_only"), "get_holdings", {})
    data = json.loads(content)
    assert data["holdings"] == [
        {"symbol": "AAPL", "account_type": "taxable"},
        {"symbol": "VTI", "account_type": "ira"},
    ]
    assert data["watchlist"] == ["MSFT"]

    content, _ = execute_tool(ToolContext(**base, personalization_mode="goal_aware"), "get_holdings", {})
    rows = json.loads(content)["holdings"]
    assert rows[0]["symbol"] == "VTI" and rows[0]["weight_pct"] == 60.0 and rows[0]["shares"] == 10


def test_sms_length_cap_counts_extension_characters(storage, settings):
    # "{" and "}" are GSM-7 extension characters (2 septets each); the whole SMS must stay <= 3 segments.
    client = FakeClaude([response(text_block("{curly} " * 200)), response(text_block("x" * 1000))])
    assistant = make_assistant(storage, settings, client)
    for _ in range(2):
        reply = assistant.respond(storage.get_profile(USER_ID), "sms", "tell me everything")
        assert reply.text.startswith(DISCLAIMER_SMS) and reply.text.endswith(SMS_FOOTER)
        assert gsm7_length(reply.text) <= SMS_MAX_SEPTETS
        assert to_gsm7(reply.text) == reply.text


def test_web_reply_never_prefixed_but_email_first_reply_is(storage, settings):
    client = FakeClaude([response(text_block(t)) for t in ("w1", "w2", "e1", "e2")])
    assistant = make_assistant(storage, settings, client)
    user = storage.get_profile(USER_ID)
    assert [assistant.respond(user, "web", q).text for q in ("a", "b")] == ["w1", "w2"]
    email = [assistant.respond(user, "email", q).text for q in ("a", "b")]
    assert email == [f"{DISCLAIMER_SHORT}\n\ne1", "e2"]


# --- inbound email opt-out (CONTRACTS "Inbound email", PO F6) ------------------------


@pytest.mark.parametrize(
    "text",
    [
        "STOP",
        "unsubscribe.",
        "Stopall",
        "opt out",
        "OPTOUT!",
        "Unsubscribe me",
        "Please unsubscribe",
        "please unsubscribe me from these",
        "Stop emailing me",
        "stop sending me these emails",
        "Stop sending the emails",
        "No more emails, thanks",
        "opt me out",
        "Remove me from your mailing list",
        "remove me from this list please",
        "Take me off the list",
        "take me off your emails",
        "Not interested, unsubscribe me",
    ],
)
def test_email_opt_out_positives(text):
    assert is_email_opt_out(text)


@pytest.mark.parametrize(
    "text",
    [
        "cancel",
        "END",
        "quit",
        "revoke",
        "remove me",
        "take me off",
        "leave me alone",
        "no more texts",
        "stop texting me",
        "stop sending me news about TSLA",
        "stop sending me these alerts about NVDA",
        "how do I unsubscribe?",
        "Unsubscribe me?",
        "don't unsubscribe me",
        "Please do not unsubscribe me",
        "remove me from consideration",
        "take me off guard with that CPI number",
        "should I stop buying index funds",
        "is it time to end my position in X",
        "I read every issue and never want to opt out, but please unsubscribe my old work address later",
    ],
)
def test_email_opt_out_negatives(text):
    assert not is_email_opt_out(text)


def test_sms_opt_out_list_is_unchanged_by_email_rules():
    for text in ("cancel", "remove me", "leave me alone", "END"):
        assert classify_keyword(text) is Keyword.STOP and not is_email_opt_out(text)
