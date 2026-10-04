import base64
import hashlib
import hmac
import html
import json

from research.deliver.render import (
    GSM_MULTI_SEGMENT,
    SMS_MAX_SEGMENTS,
    link_token,
    render_brief,
    render_sms,
    sms_segments,
    unsubscribe_token,
)
from research.models import BriefUpcoming
from research.policy import (
    DISCLAIMER_LONG,
    DISCLAIMER_SHORT,
    GSM7_BASIC,
    GSM7_EXTENDED,
    MAILBOX_NOTICE,
    SMS_FOOTER,
)
from tests.helpers import REUTERS_URL, RUN_DATE, USER_ID, good_brief, make_settings, profile

BRIEF_URL = "https://app.example.com/briefs/2026-09-16"


def is_gsm7(text: str) -> bool:
    return all(c in GSM7_BASIC or c in GSM7_EXTENDED for c in text)


def test_email_includes_disclaimer_unsubscribe_page_and_address() -> None:
    settings = make_settings()
    rendered = render_brief(good_brief(), profile(), RUN_DATE, settings)
    token = unsubscribe_token(USER_ID, "test-secret")

    for body in (rendered.html, rendered.text):
        assert DISCLAIMER_LONG in body
        assert DISCLAIMER_SHORT in body
        # The footer links to the confirmation page; only the List-Unsubscribe header uses /api.
        assert f"https://app.example.com/unsubscribe?token={token}" in body
        assert "/api/unsubscribe" not in body
        assert settings.email_physical_address in body
        assert BRIEF_URL in body
        # PRD F8 teaser: the holdings with news by headline, not the full items or their sources.
        assert "Apple expands buyback" in body
        assert REUTERS_URL not in body
    assert "<table" in rendered.html and 'style="' in rendered.html
    assert "Good morning, Pat." in rendered.text


def test_email_is_no_reply_and_points_to_web_chat() -> None:
    # PRD F8: no "reply to this email" wording; questions go to the web chat.
    rendered = render_brief(good_brief(), profile(), RUN_DATE, make_settings())
    for body in (rendered.html, rendered.text):
        assert "reply to this email" not in body.lower()
        assert "https://app.example.com/chat" in body
        assert MAILBOX_NOTICE in html.unescape(body)


def test_html_escapes_model_text() -> None:
    brief = good_brief()
    brief.items[0].headline = "<script>alert(1)</script>"
    html = render_brief(brief, profile(), RUN_DATE, make_settings()).html
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_sms_body_matches_contract_concatenation() -> None:
    sms = render_sms("Apple expanded its buyback.", BRIEF_URL)
    assert sms == f"Apple expanded its buyback.\n{BRIEF_URL}\n{SMS_FOOTER}"
    assert sms_segments(sms) == 1


def test_sms_is_gsm7_after_punctuation_and_emoji() -> None:
    sms = render_sms("Apple’s “big” day — buyback up… \U0001f680\U0001f4c8 ok", BRIEF_URL)
    first_line = sms.split("\n")[0]
    assert first_line == 'Apple\'s "big" day - buyback up...  ok'
    assert is_gsm7(sms)
    # 37 + 1 + 41 + 1 + 60 = 140 GSM-7 characters: one segment. The raw UCS-2 text would need three.
    assert len(sms) == 140 and sms_segments(sms) == 1
    raw = "Apple’s “big” day — buyback up… \U0001f680\U0001f4c8 ok\n" + BRIEF_URL + "\n" + SMS_FOOTER
    assert sms_segments(raw) == 3


def test_long_sms_is_trimmed_to_segment_cap() -> None:
    teaser = ("Apple’s board approved a larger buyback — reviews were positive… " * 12)[:900]
    sms = render_sms(teaser, BRIEF_URL)
    assert sms.endswith(f"\n{BRIEF_URL}\n{SMS_FOOTER}")
    assert is_gsm7(sms)
    assert len(sms) <= GSM_MULTI_SEGMENT * SMS_MAX_SEGMENTS
    assert sms_segments(sms) <= SMS_MAX_SEGMENTS
    assert sms.split("\n")[0].endswith("...")


def test_600_char_teaser_fits_without_trimming() -> None:
    teaser = ("word " * 120)[:600].strip()
    sms = render_sms(teaser, BRIEF_URL)
    assert sms.startswith(teaser)
    assert sms_segments(sms) <= SMS_MAX_SEGMENTS


def test_brief_sms_is_rendered_with_link() -> None:
    rendered = render_brief(good_brief(), profile(), RUN_DATE, make_settings())
    assert rendered.sms.startswith("Apple expanded its buyback")
    assert BRIEF_URL in rendered.sms
    assert DISCLAIMER_LONG not in rendered.sms


def test_teaser_layout_order_and_no_full_brief_content() -> None:
    """FR45: title, teaser, holdings with something new, "Read your full brief online", chat link, then the footer."""
    brief = good_brief(
        email_teaser="Something new today for AAPL.",
        quiet_holdings=["MSFT", "VTI"],
        upcoming=[BriefUpcoming(date="2026-09-24", symbol="AAPL", event="Earnings report after the close")],
    )
    rendered = render_brief(brief, profile(), RUN_DATE, make_settings())
    markers = ["Your brief for Wed, Sep 16", "Something new today for AAPL.", "Apple expands buyback",
               "Read your full brief online", "Ask a question in chat", DISCLAIMER_LONG,
               "Your briefs live on the website", MAILBOX_NOTICE]  # fmt: skip
    for body in (html.unescape(rendered.html), rendered.text):
        positions = [body.index(m) for m in markers]
        assert positions == sorted(positions), positions
        # Founder decision 2026-10-02: no "Report an issue" link until its page (Story 4.6) exists.
        for absent in ("Nothing notable today", "Coming up", "Learn: Buyback", "Markets", "Futures were",
                       "Report an issue", "/report"):  # fmt: skip
            assert absent not in body


def test_links_are_signed_r_links_only_when_tracking_is_enabled_and_the_secret_is_set() -> None:
    """QA B1: the secret alone (already generated and mounted by deploy.sh) must not switch links to /r/."""
    for settings in (
        make_settings(),
        make_settings(link_signing_secret="link-secret"),  # secret present, flag off (the default)
        make_settings(link_tracking_enabled=True),  # flag on, no secret
    ):
        direct = render_brief(good_brief(), profile(), RUN_DATE, settings, brief_id="b-1")
        assert (
            f"Read your full brief online: {BRIEF_URL}" in direct.text
            and "/r/" not in direct.text + direct.html
        )
    assert make_settings().link_tracking_enabled is False

    settings = make_settings(link_signing_secret="link-secret", link_tracking_enabled=True)
    signed = render_brief(good_brief(), profile(), RUN_DATE, settings, brief_id="b-1")
    token = link_token("link-secret", "b-1", "brief", BRIEF_URL)
    assert f"Read your full brief online: https://app.example.com/r/{token}" in signed.text
    payload = json.loads(base64.urlsafe_b64decode(token.split(".")[0] + "=="))
    assert payload == {"v": 1, "b": "b-1", "k": "brief", "u": BRIEF_URL}
    chat = link_token("link-secret", "b-1", "chat", "https://app.example.com/chat")
    assert f"https://app.example.com/r/{chat}" in signed.text
    # The signature is HMAC-SHA256 over the base64url payload (docs/CONTRACTS.md#engagement).
    encoded, signature = token.split(".")
    assert signature == hmac.new(b"link-secret", encoded.encode(), hashlib.sha256).hexdigest()
