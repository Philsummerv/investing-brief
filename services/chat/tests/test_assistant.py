import json
from types import SimpleNamespace

from chat.assistant import FALLBACK_BETA, blocks_for_echo, format_reply, to_sms_body
from chat.policy import (
    DISCLAIMER_SHORT,
    DISCLAIMER_SMS,
    SAFE_REFRAME,
    SAFE_REFRAME_SMS,
    SMS_BODY_MAX_CHARS,
    SMS_FOOTER,
    SMS_MAX_SEPTETS,
    find_directive_language,
    gsm7_length,
    to_gsm7,
)
from chat.rate_limit import check_daily_limit
from tests.conftest import (
    TODAY,
    USER_ID,
    FakeClaude,
    make_assistant,
    response,
    text_block,
    tool_use_block,
)


def profile(storage):
    return storage.get_profile(USER_ID)


# --- disclaimer --------------------------------------------------------------


def test_disclaimer_only_on_first_reply_of_day_per_channel(storage, settings):
    client = FakeClaude(
        [response(text_block("First answer.")), response(text_block("Second answer.")), response(text_block("Email."))]
    )
    assistant = make_assistant(storage, settings, client)

    first = assistant.respond(profile(storage), "email", "What is a dividend?")
    second = assistant.respond(profile(storage), "email", "And a yield?")
    web = assistant.respond(profile(storage), "web", "What is P/E?")

    assert first.text == f"{DISCLAIMER_SHORT}\n\nFirst answer."
    assert second.text == "Second answer."
    # The web UI shows DISCLAIMER_SHORT permanently, so web replies carry it only in the `disclaimer` field.
    assert web.text == "Email." and web.disclaimer == DISCLAIMER_SHORT
    assert first.disclaimer == DISCLAIMER_SHORT


def test_messages_stored_with_usage_and_history_is_replayed_without_disclaimer(storage, settings):
    client = FakeClaude([response(text_block("One.")), response(text_block("Two."))])
    assistant = make_assistant(storage, settings, client)
    assistant.respond(profile(storage), "email", "q1")
    assistant.respond(profile(storage), "email", "q2")

    roles = [(m.role, m.content) for m in storage.messages]
    assert roles == [
        ("user", "q1"),
        ("assistant", f"{DISCLAIMER_SHORT}\n\nOne."),
        ("user", "q2"),
        ("assistant", "Two."),
    ]
    stored = storage.messages[1]
    assert stored.model == "claude-opus-5" and stored.input_tokens == 150 and stored.output_tokens == 20

    second_call = client.calls[1]
    assert second_call["messages"] == [
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": "One."},
        {"role": "user", "content": "q2"},
    ]


def test_request_shape(storage, settings):
    client = FakeClaude([response(text_block("ok"))])
    make_assistant(storage, settings, client).respond(profile(storage), "web", "hi")
    call = client.calls[0]
    assert call["model"] == "claude-opus-5"
    assert call["thinking"] == {"type": "adaptive"}
    assert call["fallbacks"] == "default" and call["betas"] == [FALLBACK_BETA]
    assert {t["name"] for t in call["tools"]} == {
        "get_todays_brief",
        "get_holdings",
        "get_ticker_digest",
        "search_knowledge_base",
    }
    assert not any(t.get("type", "").startswith("web_search") for t in call["tools"])


def test_request_shape_sonnet_omits_fallbacks(storage, settings):
    settings = settings.model_copy(update={"model_chat": "claude-sonnet-5"})
    client = FakeClaude([response(text_block("ok"), model="claude-sonnet-5")])
    make_assistant(storage, settings, client).respond(profile(storage), "web", "hi")
    call = client.calls[0]
    assert call["model"] == "claude-sonnet-5"
    assert "fallbacks" not in call and "betas" not in call
    policy_block, user_block = call["system"]
    assert policy_block["cache_control"] == {"type": "ephemeral"}
    assert TODAY.isoformat() in user_block["text"]


# --- SMS formatting ------------------------------------------------------------


def test_sms_reply_is_plain_short_and_ends_with_footer(storage, settings):
    long_markdown = "**Key point:** " + " ".join(["Apple reported results and guidance changed."] * 30)
    client = FakeClaude([response(text_block(long_markdown)), response(text_block("Short one."))])
    assistant = make_assistant(storage, settings, client)

    first = assistant.respond(profile(storage), "sms", "What happened with AAPL?")
    assert first.text.startswith(DISCLAIMER_SMS)
    assert first.disclaimer == DISCLAIMER_SMS
    assert first.text.endswith(SMS_FOOTER)
    body = first.text[len(DISCLAIMER_SMS) :].strip()[: -len(SMS_FOOTER)].strip()
    assert len(body) <= SMS_BODY_MAX_CHARS
    assert "**" not in body and body.endswith("...")
    assert to_gsm7(first.text) == first.text
    assert gsm7_length(first.text) <= SMS_MAX_SEPTETS == 459

    second = assistant.respond(profile(storage), "sms", "thanks")
    # Every SMS reply carries DISCLAIMER_SMS, not just the first of the day.
    assert second.text == f"{DISCLAIMER_SMS}\n\nShort one.\n\n{SMS_FOOTER}"
    assert f"under {SMS_BODY_MAX_CHARS} characters" in client.calls[0]["system"][1]["text"]


def test_to_sms_body_strips_markdown():
    text = "## Heading\n- **Bold** item\n- see [the filing](https://sec.gov/x)\n`code`"
    assert to_sms_body(text) == "Heading\nBold item\nsee the filing (https://sec.gov/x)\ncode"


def test_format_reply_web_and_email_have_no_footer():
    assert format_reply("x", "web", first_of_day=False) == "x"
    assert format_reply("x", "email", first_of_day=True) == f"{DISCLAIMER_SHORT}\n\nx"


# --- output guard ---------------------------------------------------------------


def test_guard_regenerates_once_with_system_reminder(storage, settings):
    client = FakeClaude(
        [
            response(text_block("Honestly, you should sell AAPL before earnings.")),
            response(text_block("Here are some things to weigh before earnings, with sources.")),
        ]
    )
    reply = make_assistant(storage, settings, client).respond(profile(storage), "web", "Should I sell AAPL?")

    assert reply.status == "guard_regenerated"
    assert reply.text.endswith("Here are some things to weigh before earnings, with sources.")
    retry_messages = client.calls[1]["messages"]
    assert retry_messages[-1]["role"] == "system"
    assert "you_should_trade" in retry_messages[-1]["content"]
    assert retry_messages[-2] == {"role": "user", "content": "Should I sell AAPL?"}


def test_guard_falls_back_to_canned_reframe(storage, settings):
    client = FakeClaude(
        [
            response(text_block("AAPL is a strong buy with a price target of $300.")),
            response(text_block("I'd recommend buying more; allocate 20% to it.")),
        ]
    )
    reply = make_assistant(storage, settings, client).respond(profile(storage), "sms", "is AAPL a buy?")
    assert reply.status == "guard_fallback"
    assert SAFE_REFRAME_SMS in reply.text and reply.text.endswith(SMS_FOOTER)
    assert gsm7_length(reply.text) <= SMS_MAX_SEPTETS
    assert len(client.calls) == 2


def test_refusal_uses_canned_reframe(storage, settings):
    client = FakeClaude([response(stop_reason="refusal")])
    reply = make_assistant(storage, settings, client).respond(profile(storage), "web", "hmm")
    assert reply.status == "refused" and SAFE_REFRAME in reply.text


def test_api_error_returns_apology(storage, settings):
    client = FakeClaude([])  # raises on first call
    reply = make_assistant(storage, settings, client).respond(profile(storage), "web", "hi")
    assert reply.status == "error" and "trouble" in reply.text
    assert storage.messages[-1].role == "assistant"


def test_guard_patterns():
    assert find_directive_language("You should buy more NVDA.")
    assert find_directive_language("I would recommend selling it.")
    assert find_directive_language("Allocate 15% to bonds.")
    assert find_directive_language("TSLA is a buy here.")
    assert find_directive_language("Now is a good time to buy.")
    assert find_directive_language("That fund offers guaranteed returns.")
    assert not find_directive_language(SAFE_REFRAME)
    assert not find_directive_language("I can't give price targets, but here is what analysts' rating changes mean.")
    assert not find_directive_language("I can't tell you whether TSLA is a buy.")
    assert not find_directive_language("A dividend is a payment to shareholders. Yields rose 5% this year.")


# --- tool loop ------------------------------------------------------------------


def test_tool_loop_returns_all_results_in_one_user_message(storage, settings):
    thinking = SimpleNamespace(type="thinking", thinking="", signature="sig")
    client = FakeClaude(
        [
            response(
                thinking,
                text_block("Let me check."),
                tool_use_block("get_holdings", id="t1"),
                tool_use_block("get_ticker_digest", {"symbol": "TSLA"}, id="t2"),
                stop_reason="tool_use",
            ),
            response(text_block("You hold AAPL. I don't have TSLA data since you don't hold or watch it.")),
        ]
    )
    reply = make_assistant(storage, settings, client).respond(profile(storage), "web", "How is TSLA doing?")
    assert reply.status == "ok"

    second = client.calls[1]["messages"]
    assistant_turn, tool_turn = second[-2], second[-1]
    assert assistant_turn["role"] == "assistant"
    assert [b.type for b in assistant_turn["content"]] == ["thinking", "text", "tool_use", "tool_use"]
    assert tool_turn["role"] == "user"
    results = {r["tool_use_id"]: r for r in tool_turn["content"]}
    assert set(results) == {"t1", "t2"}
    assert (
        results["t1"]["is_error"] is False and json.loads(results["t1"]["content"])["holdings"][0]["symbol"] == "AAPL"
    )
    assert results["t2"]["is_error"] is True

    stored = storage.messages[-1].content_blocks
    assert stored["status"] == "ok" and len(stored["turns"]) == 3


def test_tool_loop_forces_final_answer_on_last_iteration(storage, settings):
    settings.chat_max_iterations = 2
    client = FakeClaude(
        [
            response(tool_use_block("get_holdings"), stop_reason="tool_use"),
            response(text_block("Done.")),
        ]
    )
    make_assistant(storage, settings, client).respond(profile(storage), "web", "hi")
    assert client.calls[0]["tool_choice"] == {"type": "auto"}
    assert client.calls[1]["tool_choice"] == {"type": "none"}


def test_blocks_for_echo_drops_declined_attempt_before_fallback():
    content = [
        SimpleNamespace(type="thinking"),
        SimpleNamespace(type="tool_use"),
        SimpleNamespace(type="text", text="partial"),
        SimpleNamespace(type="fallback"),
        SimpleNamespace(type="thinking"),
        SimpleNamespace(type="text", text="served"),
    ]
    assert [b.type for b in blocks_for_echo(content)] == ["text", "thinking", "text"]
    plain = [SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text="x")]
    assert blocks_for_echo(plain) == plain


# --- rate limit -----------------------------------------------------------------


def test_rate_limit_counts_user_messages_across_channels(storage, settings):
    settings.chat_daily_message_cap = 2
    client = FakeClaude([response(text_block("a")), response(text_block("b"))])
    assistant = make_assistant(storage, settings, client)

    assert check_daily_limit(storage, USER_ID, TODAY, 2).allowed
    assistant.respond(profile(storage), "web", "one")
    assistant.respond(profile(storage), "sms", "two")
    result = check_daily_limit(storage, USER_ID, TODAY, 2)
    assert not result.allowed and result.used == 2

    blocked = assistant.respond(profile(storage), "sms", "three")
    assert blocked.status == "rate_limited"
    assert "limit of 2" in blocked.text and blocked.text.endswith(SMS_FOOTER)
    assert len(client.calls) == 2  # no model call when over the cap
    assert storage.messages[-2].content == "three"  # still stored for audit


def test_sms_sub_cap_blocks_sms_but_not_other_channels(storage, settings):
    settings.chat_daily_message_cap = 30
    settings.chat_sms_daily_message_cap = 2
    client = FakeClaude([response(text_block(t)) for t in ("s1", "s2", "e1", "w1")])
    assistant = make_assistant(storage, settings, client)
    user = profile(storage)

    assert [assistant.respond(user, "sms", q).status for q in ("q1", "q2")] == ["ok", "ok"]
    result = check_daily_limit(storage, USER_ID, TODAY, 30, channel="sms", sms_cap=2)
    assert not result.allowed and result.scope == "sms" and result.used == 2

    blocked = assistant.respond(user, "sms", "q3")
    assert blocked.status == "rate_limited"
    assert "limit of 2 text messages" in blocked.text and "email or on the web" in blocked.text
    assert blocked.text.startswith(DISCLAIMER_SMS) and blocked.text.endswith(SMS_FOOTER)
    assert len(client.calls) == 2

    # Email and web still work, and still count toward the 30/day cross-channel cap.
    assert assistant.respond(user, "email", "q4").status == "ok"
    assert assistant.respond(user, "web", "q5").status == "ok"
    assert check_daily_limit(storage, USER_ID, TODAY, 30).used == 5
    assert check_daily_limit(storage, USER_ID, TODAY, 5, channel="email", sms_cap=2).scope == "all"
