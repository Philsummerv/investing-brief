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
    app, _ = make_app(storage, settings, FakeClaude())
    client = TestClient(app)
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/health").json() == {"status": "ok"}


def test_api_docs_are_hidden(storage, settings):
    app, _ = make_app(storage, settings, FakeClaude())
    client = TestClient(app)
    for path in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
        assert client.get(path).status_code == 404, path


def test_chat_requires_service_secret(storage, settings):
    app, _ = make_app(storage, settings, FakeClaude([response(text_block("Hi there."))]))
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
    app, _ = make_app(storage, settings, FakeClaude())
    r = TestClient(app).post("/chat", json={"user_id": USER_ID, "message": "x"}, headers={"X-Service-Secret": ""})
    assert r.status_code == 403


def test_chat_unknown_user(storage, settings):
    app, _ = make_app(storage, settings, FakeClaude())
    r = TestClient(app).post(
        "/chat",
        json={"user_id": "22222222-2222-2222-2222-222222222222", "message": "x"},
        headers={"X-Service-Secret": "svc-secret"},
    )
    assert r.status_code == 404


def test_sms_webhook_end_to_end(storage, settings):
    claude = FakeClaude([response(text_block("AAPL filed an 8-K about a new supply agreement. Source: SEC."))])
    app, sms = make_app(storage, settings, claude)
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
    app, _ = make_app(storage, settings, FakeClaude())
    client = TestClient(app)
    r = signed_sms(client, settings, "hi", headers={"X-Twilio-Signature": "bm90LXZhbGlk"})
    assert r.status_code == 403
    # Signed for https, but the proxy says the request came over http: the URL differs, so reject.
    r = signed_sms(client, settings, "hi", headers={"X-Forwarded-Proto": "http"})
    assert r.status_code == 403
    assert storage.messages == []


def test_sms_stop_handled_without_model_call(storage, settings):
    claude = FakeClaude()
    app, _ = make_app(storage, settings, claude)
    r = signed_sms(TestClient(app), settings, "STOP")
    assert r.status_code == 200 and "unsubscribed" in r.text
    assert storage.profiles[USER_ID].sms_opted_out is True
    assert claude.calls == []

    # Opted-out users get no chat reply.
    r = signed_sms(TestClient(app), settings, "what happened today?")
    assert r.text.endswith("<Response></Response>")


def test_sms_unknown_number_gets_generic_reply(storage, settings):
    claude = FakeClaude()
    app, _ = make_app(storage, settings, claude)
    r = signed_sms(TestClient(app), settings, "hello", from_phone="+19995550000")
    assert "doesn't recognize this number" in r.text and SMS_FOOTER in r.text
    assert claude.calls == []


def test_sms_slow_reply_goes_through_rest_api(storage, settings):
    settings.sms_sync_reply_seconds = 0.05
    claude = FakeClaude([response(text_block("Slow but thorough answer."))], delay=0.5)
    app, sms = make_app(storage, settings, claude)

    r = signed_sms(TestClient(app), settings, "Explain today's CPI report")
    assert r.status_code == 200
    assert r.text.endswith("<Response></Response>")

    app.state.executor.shutdown(wait=True)
    [(to, body)] = sms.sent
    assert to == PHONE
    assert "Slow but thorough answer." in body and body.endswith(SMS_FOOTER)


def test_no_inbound_email_endpoint(storage, settings):
    # PRD F8: brief emails are no-reply, so the chat service reads no inbound mail.
    app, _ = make_app(storage, settings, FakeClaude())
    r = TestClient(app).post("/webhooks/email", json={"from": EMAIL, "subject": "Re: brief", "text": "STOP"})
    assert r.status_code == 404
    assert storage.consents == []


def test_postgres_insert_consent_writes_channel_address():
    from chat.db import PostgresStorage

    captured = []
    pg = PostgresStorage.__new__(PostgresStorage)  # no pool: only the SQL and parameters are checked
    pg._exec = lambda sql, params=(): captured.append((" ".join(sql.split()), params))
    pg.insert_consent(USER_ID, "sms_opt_out", "text", "2026-09-16", channel_address=PHONE)
    [(sql, params)] = captured
    assert "(user_id, type, consent_text, version, ip, user_agent, channel_address)" in sql
    assert params == (USER_ID, "sms_opt_out", "text", "2026-09-16", None, None, PHONE)
