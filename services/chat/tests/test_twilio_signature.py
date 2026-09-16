import base64
import hashlib
import hmac

from chat.twilio import compute_signature, public_request_url, twiml_message, validate_signature

URL = "https://chat.example.com/webhooks/sms"
PARAMS = [("From", "+14155550123"), ("Body", "Hi & <there>"), ("To", "+18005550100"), ("MessageSid", "SM1")]


def expected_signature(token: str, url: str, params: list[tuple[str, str]]) -> str:
    data = url + "".join(f"{k}{v}" for k, v in sorted(params))
    return base64.b64encode(hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()).decode()


def test_signature_matches_independent_hmac_vector():
    expected = expected_signature("secret-token", URL, PARAMS)
    assert compute_signature("secret-token", URL, PARAMS) == expected
    assert validate_signature("secret-token", URL, PARAMS, expected)


def test_signature_matches_twilio_documentation_example():
    params = [
        ("CallSid", "CA1234567890ABCDE"),
        ("Caller", "+12349013030"),
        ("Digits", "1234"),
        ("From", "+12349013030"),
        ("To", "+18005551212"),
    ]
    url = "https://mycompany.com/myapp.php?foo=1&bar=2"
    assert compute_signature("12345", url, params) == "0/KCTR6DLpKmkAf8muzZqo1nDgQ="


def test_signature_rejects_tampering_and_missing_values():
    good = expected_signature("secret-token", URL, PARAMS)
    tampered = [(k, "sell everything" if k == "Body" else v) for k, v in PARAMS]
    assert not validate_signature("secret-token", URL, tampered, good)
    assert not validate_signature("other-token", URL, PARAMS, good)
    assert not validate_signature("secret-token", URL.replace("https", "http"), PARAMS, good)
    assert not validate_signature("secret-token", URL, PARAMS, None)
    assert not validate_signature("", URL, PARAMS, good)


def test_signature_accepts_default_port_variant():
    signed_with_port = expected_signature("t", "https://chat.example.com:443/webhooks/sms", PARAMS)
    assert validate_signature("t", URL, PARAMS, signed_with_port)


def test_public_url_honors_forwarded_headers():
    headers = {"x-forwarded-proto": "https", "x-forwarded-host": "chat.example.com", "host": "10.0.0.1:8080"}
    url = public_request_url(headers, "http", "10.0.0.1:8080", "/webhooks/sms", "")
    assert url == "https://chat.example.com/webhooks/sms"

    cloud_run = {"x-forwarded-proto": "https", "host": "chat-abc-uc.a.run.app"}
    assert public_request_url(cloud_run, "http", "x", "/webhooks/sms", "a=1") == (
        "https://chat-abc-uc.a.run.app/webhooks/sms?a=1"
    )


def test_public_url_override():
    url = public_request_url({"host": "internal"}, "http", "internal", "/webhooks/sms", "", "https://chat.example.com/")
    assert url == "https://chat.example.com/webhooks/sms"


def test_twiml_escapes_body():
    assert twiml_message("A & B <c>") == (
        '<?xml version="1.0" encoding="UTF-8"?><Response><Message>A &amp; B &lt;c&gt;</Message></Response>'
    )
    assert twiml_message(None).endswith("<Response></Response>")
