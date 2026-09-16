import base64
import hashlib
import hmac

from fastapi.testclient import TestClient

from chat.policy import DISCLAIMER_SHORT, DISCLAIMER_SMS, SMS_FOOTER
from chat.twilio import compute_signature
from tests.conftest import EMAIL, PHONE, USER_ID, FakeClaude, make_app, response, text_block

SMS_URL = "https://chat.example.com/webhooks/sms"


def signed_sms(client, settings, body, from_phone=PHONE, headers=None):
    form = {"From": from_phone, "To": "+18005550100", "Body": body, "MessageSid": "SM123"}
    signature = compute_signature(settings.twilio_auth_token, SMS_URL, list(form.items()))
    all_headers = {
        "X-Twilio-Signature": signature,
        "X-Forwarded-Proto": "https",
        "Host": "chat.example.com",
        **(headers or {}),
    }
    return client.post("/webhooks/sms", data=form, headers=all_headers)


def test_healthz(storage, settings):
    app, _, _ = make_app(storage, settings, FakeClaude())
    assert TestClient(app).get("/healthz").json() == {"status": "ok"}


def test_chat_requires_service_secret(storage, settings):
    app, _, _ = make_app(storage, settings, FakeClaude([response(text_block("Hi there."))]))
    client = TestClient(app)
    body = {"user_id": USER_ID, "message": "What is a P/E ratio?"}

    assert client.post("/chat", json=body).status_code == 403
    assert client.post("/chat", json=body, headers={"X-Service-Secret": "wrong"}).status_code == 403
    assert client.post("/chat", json={"bogus": 1}, headers={"X-Service-Secret": "nope"}).status_code == 403

    ok = client.post("/chat", json=body, headers={"X-Service-Secret": "svc-secret"})
    assert ok.status_code == 200
    assert ok.json() == {"reply": "Hi there.", "disclaimer": DISCLAIMER_SHORT}


def test_chat_fails_closed_when_secret_unset(storage, settings):
    settings.chat_service_shared_secret = ""
    app, _, _ = make_app(storage, settings, FakeClaude())
    r = TestClient(app).post("/chat", json={"user_id": USER_ID, "message": "x"}, headers={"X-Service-Secret": ""})
    assert r.status_code == 403


def test_chat_unknown_user(storage, settings):
    app, _, _ = make_app(storage, settings, FakeClaude())
    r = TestClient(app).post(
        "/chat",
        json={"user_id": "22222222-2222-2222-2222-222222222222", "message": "x"},
        headers={"X-Service-Secret": "svc-secret"},
    )
    assert r.status_code == 404


def test_sms_webhook_end_to_end(storage, settings):
    claude = FakeClaude([response(text_block("AAPL filed an 8-K about a new supply agreement. Source: SEC."))])
    app, sms, _ = make_app(storage, settings, claude)
    client = TestClient(app)

    r = signed_sms(client, settings, "What was the AAPL news?")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/xml")
    assert "<Response><Message>" in r.text
    assert DISCLAIMER_SMS in r.text and DISCLAIMER_SHORT not in r.text and SMS_FOOTER in r.text
    assert "AAPL filed an 8-K" in r.text
    assert sms.sent == []
    assert [m.role for m in storage.messages] == ["user", "assistant"]


def test_sms_webhook_rejects_bad_signature(storage, settings):
    app, _, _ = make_app(storage, settings, FakeClaude())
    client = TestClient(app)
    r = signed_sms(client, settings, "hi", headers={"X-Twilio-Signature": "bm90LXZhbGlk"})
    assert r.status_code == 403
    # Signed for https, but the proxy says the request came over http: the URL differs, so reject.
    r = signed_sms(client, settings, "hi", headers={"X-Forwarded-Proto": "http"})
    assert r.status_code == 403
    assert storage.messages == []


def test_sms_stop_handled_without_model_call(storage, settings):
    claude = FakeClaude()
    app, _, _ = make_app(storage, settings, claude)
    r = signed_sms(TestClient(app), settings, "STOP")
    assert r.status_code == 200 and "unsubscribed" in r.text
    assert storage.profiles[USER_ID].sms_opted_out is True
    assert claude.calls == []

    # Opted-out users get no chat reply.
    r = signed_sms(TestClient(app), settings, "what happened today?")
    assert r.text.endswith("<Response></Response>")


def test_sms_unknown_number_gets_generic_reply(storage, settings):
    claude = FakeClaude()
    app, _, _ = make_app(storage, settings, claude)
    r = signed_sms(TestClient(app), settings, "hello", from_phone="+19995550000")
    assert "doesn't recognize this number" in r.text and SMS_FOOTER in r.text
    assert claude.calls == []


def test_sms_slow_reply_goes_through_rest_api(storage, settings):
    settings.sms_sync_reply_seconds = 0.05
    claude = FakeClaude([response(text_block("Slow but thorough answer."))], delay=0.5)
    app, sms, _ = make_app(storage, settings, claude)

    r = signed_sms(TestClient(app), settings, "Explain today's CPI report")
    assert r.status_code == 200
    assert r.text.endswith("<Response></Response>")

    app.state.executor.shutdown(wait=True)
    [(to, body)] = sms.sent
    assert to == PHONE
    assert "Slow but thorough answer." in body and body.endswith(SMS_FOOTER)


def test_email_webhook(storage, settings):
    claude = FakeClaude([response(text_block("An ex-dividend date is the cutoff for receiving a dividend."))])
    app, _, email = make_app(storage, settings, claude)
    client = TestClient(app)
    payload = {
        "from": f"Investor <{EMAIL.upper()}>",
        "subject": "Your brief for Tue, Sep 16",
        "text": "What is an ex-dividend date?\n\nOn Tue, Sep 16, 2026 Investing Brief wrote:\n> brief",
        "message_id": "<m1@mail.example.com>",
    }

    assert client.post("/webhooks/email", json=payload).status_code == 403
    assert client.post("/webhooks/email", json=payload, headers={"X-Webhook-Secret": "bad"}).status_code == 403

    r = client.post("/webhooks/email", json=payload, headers={"X-Webhook-Secret": "email-secret"})
    assert r.status_code == 202 and r.json() == {"status": "accepted"}
    [sent] = email.sent
    assert sent["to"] == EMAIL
    assert sent["subject"] == "Re: Your brief for Tue, Sep 16"
    assert sent["headers"] == {"In-Reply-To": "<m1@mail.example.com>", "References": "<m1@mail.example.com>"}
    assert sent["text"].startswith(DISCLAIMER_SHORT)
    assert "not a registered investment adviser" in sent["text"]
    assert claude.calls[0]["messages"][-1] == {"role": "user", "content": "What is an ex-dividend date?"}


def test_email_webhook_unknown_and_automated_senders(storage, settings):
    claude = FakeClaude()
    app, _, email = make_app(storage, settings, claude)
    client = TestClient(app)
    headers = {"X-Webhook-Secret": "email-secret"}

    unknown = {"from": "stranger@example.org", "subject": "hi", "text": "hello"}
    assert client.post("/webhooks/email", json=unknown, headers=headers).json() == {"status": "unknown_sender"}
    bounce = {"from": "mailer-daemon@example.org", "subject": "Undeliverable", "text": "x"}
    assert client.post("/webhooks/email", json=bounce, headers=headers).json() == {"status": "ignored"}
    assert email.sent == [] and claude.calls == []


def test_email_stop_unsubscribes(storage, settings):
    claude = FakeClaude()
    app, _, email = make_app(storage, settings, claude)
    payload = {"from": EMAIL, "subject": "Re: brief", "text": "Unsubscribe\n\nOn Tue someone wrote:\n> x"}
    TestClient(app).post("/webhooks/email", json=payload, headers={"X-Webhook-Secret": "email-secret"})
    assert storage.profiles[USER_ID].email_unsubscribed is True
    assert storage.consents[-1]["type"] == "email_unsubscribe"
    assert "unsubscribed" in email.sent[0]["text"] and claude.calls == []


def test_email_ambiguous_opt_out_goes_to_chat_with_unsubscribe_link(storage, settings):
    questions = ["Should I stop buying index funds?", "Please remove me", "cancel", "stop sending me news about TSLA"]
    claude = FakeClaude([response(text_block(f"answer {i}")) for i in range(len(questions))])
    app, _, email = make_app(storage, settings, claude)
    client = TestClient(app)
    headers = {"X-Webhook-Secret": "email-secret"}

    for text in questions:
        client.post("/webhooks/email", json={"from": EMAIL, "subject": "Re: brief", "text": text}, headers=headers)
    assert storage.profiles[USER_ID].email_unsubscribed is False and storage.consents == []
    assert [c["messages"][-1]["content"] for c in claude.calls] == questions

    token = base64.urlsafe_b64encode(USER_ID.encode()).decode().rstrip("=")
    signature = hmac.new(b"unsub-secret", USER_ID.encode(), hashlib.sha256).hexdigest()
    link = f"https://app.example.com/unsubscribe?token={token}.{signature}"
    assert all(f"Unsubscribe from Investing Brief emails: {link}" in sent["text"] for sent in email.sent)


def test_email_unambiguous_opt_out_confirms_with_turn_back_on_link(storage, settings):
    claude = FakeClaude()
    app, _, email = make_app(storage, settings, claude)
    opt_out = {
        "from": EMAIL,
        "subject": "Re: brief",
        "text": "Please take me off your mailing list.\n\nOn Tue x wrote:\n> y",
    }
    TestClient(app).post("/webhooks/email", json=opt_out, headers={"X-Webhook-Secret": "email-secret"})

    assert storage.profiles[USER_ID].email_unsubscribed is True
    [consent] = storage.consents
    assert consent["type"] == "email_unsubscribe" and consent["channel_address"] == EMAIL
    [sent] = email.sent
    assert sent["text"].startswith(
        "You're unsubscribed from the Investing Brief daily email. Changed your mind? Turn emails back on: "
        "https://app.example.com/settings#email"
    )
    assert "/unsubscribe?token=" not in sent["text"] and claude.calls == []


def test_email_webhook_postmark_shape_with_basic_auth(storage, settings):
    claude = FakeClaude([response(text_block("P/E compares price with earnings."))])
    app, _, email = make_app(storage, settings, claude)
    client = TestClient(app)
    payload = {
        "From": f"Investor <{EMAIL}>",
        "FromFull": {"Email": EMAIL, "Name": "Investor"},
        "Subject": "RE: Your brief",
        "TextBody": "What's a P/E ratio?\n\n> quoted brief",
        "MessageID": "postmark-internal-id",
        "Headers": [{"Name": "Message-ID", "Value": "<pm1@mail.example.com>"}],
    }
    bad = "Basic " + base64.b64encode(b"postmark:wrong").decode()
    assert client.post("/webhooks/email", json=payload, headers={"Authorization": bad}).status_code == 403

    good = "Basic " + base64.b64encode(b"postmark:email-secret").decode()
    r = client.post("/webhooks/email", json=payload, headers={"Authorization": good})
    assert r.status_code == 202
    [sent] = email.sent
    assert sent["to"] == EMAIL and sent["subject"] == "RE: Your brief"
    assert sent["headers"]["In-Reply-To"] == "<pm1@mail.example.com>"
    assert claude.calls[0]["messages"][-1]["content"] == "What's a P/E ratio?"


def test_email_opt_out_channel_address_is_lower_cased_sender(storage, settings):
    app, _, _ = make_app(storage, settings, FakeClaude())
    payload = {"from": "Investor <INVESTOR@Example.COM>", "subject": "Re: brief", "text": "STOP"}
    TestClient(app).post("/webhooks/email", json=payload, headers={"X-Webhook-Secret": "email-secret"})
    [consent] = storage.consents
    assert consent["type"] == "email_unsubscribe" and consent["channel_address"] == "investor@example.com"


def test_postgres_insert_consent_writes_channel_address():
    from chat.db import PostgresStorage

    captured = []
    pg = PostgresStorage.__new__(PostgresStorage)  # no pool: only the SQL and parameters are checked
    pg._exec = lambda sql, params=(): captured.append((" ".join(sql.split()), params))
    pg.insert_consent(USER_ID, "sms_opt_out", "text", "2026-09-16", channel_address=PHONE)
    [(sql, params)] = captured
    assert "(user_id, type, consent_text, version, ip, user_agent, channel_address)" in sql
    assert params == (USER_ID, "sms_opt_out", "text", "2026-09-16", None, None, PHONE)
