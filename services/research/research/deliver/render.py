"""Render a brief to email HTML, plain text/markdown, and SMS. Disclaimers are always inserted here."""

from __future__ import annotations

import base64
import hashlib
import hmac
from dataclasses import dataclass
from datetime import date
from urllib.parse import quote

from jinja2 import Environment, PackageLoader, StrictUndefined, select_autoescape

from research.config import Settings
from research.models import Brief, Profile
from research.policy import (
    DISCLAIMER_LONG,
    DISCLAIMER_SHORT,
    GSM7_BASIC,
    GSM7_EXTENDED,
    MAILBOX_NOTICE,
    SMS_FOOTER,
    to_gsm7,
)

GSM_SINGLE_SEGMENT = 160
GSM_MULTI_SEGMENT = 153
SMS_MAX_SEGMENTS = 5
MIN_SMS_BODY = 40

_env = Environment(
    loader=PackageLoader("research.deliver", "templates"),
    autoescape=select_autoescape(enabled_extensions=("html", "html.j2")),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)


class RenderError(Exception):
    pass


@dataclass
class Rendered:
    html: str
    text: str
    sms: str


def unsubscribe_token(user_id: str, secret: str) -> str:
    """base64url(user_id) + "." + hex(HMAC_SHA256(secret, user_id)), per docs/CONTRACTS.md."""
    encoded = base64.urlsafe_b64encode(user_id.encode()).decode().rstrip("=")
    signature = hmac.new(secret.encode(), user_id.encode(), hashlib.sha256).hexdigest()
    return f"{encoded}.{signature}"


def brief_url(app_base_url: str, d: date) -> str:
    return f"{app_base_url.rstrip('/')}/briefs/{d.isoformat()}"


def unsubscribe_page_url(app_base_url: str, user_id: str, secret: str) -> str:
    """Footer link: a confirmation page. GET must not unsubscribe (mail scanners pre-fetch links)."""
    token = quote(unsubscribe_token(user_id, secret), safe=".")
    return f"{app_base_url.rstrip('/')}/unsubscribe?token={token}"


def one_click_unsubscribe_url(app_base_url: str, user_id: str, secret: str) -> str:
    """RFC 8058 List-Unsubscribe target; the web app unsubscribes on POST."""
    token = quote(unsubscribe_token(user_id, secret), safe=".")
    return f"{app_base_url.rstrip('/')}/api/unsubscribe?token={token}"


def gsm_length(text: str) -> int:
    return sum(2 if c in GSM7_EXTENDED else 1 for c in text)


def sms_segments(text: str) -> int:
    if any(c not in GSM7_BASIC and c not in GSM7_EXTENDED for c in text):
        n = len(text)
        return 1 if n <= 70 else -(-n // 67)
    n = gsm_length(text)
    return 1 if n <= GSM_SINGLE_SEGMENT else -(-n // GSM_MULTI_SEGMENT)


def render_sms(sms_text: str, url: str) -> str:
    """to_gsm7(sms_text + newline + brief_url + newline + SMS_FOOTER), per docs/CONTRACTS.md.

    The teaser is trimmed only if the message would exceed SMS_MAX_SEGMENTS.
    """
    teaser = to_gsm7(sms_text.strip())
    suffix = to_gsm7("\n" + url + "\n" + SMS_FOOTER)
    budget = max(GSM_MULTI_SEGMENT * SMS_MAX_SEGMENTS - gsm_length(suffix), MIN_SMS_BODY)
    if gsm_length(teaser) > budget:
        cut = teaser
        while gsm_length(cut) > budget - 3:
            cut = cut[:-1]
        cut = cut.rsplit(" ", 1)[0] if " " in cut else cut
        teaser = cut.rstrip(",;:- ") + "..."
    return teaser + suffix


def render_brief(brief: Brief, profile: Profile, d: date, settings: Settings) -> Rendered:
    if not settings.unsubscribe_signing_secret:
        raise RenderError("UNSUBSCRIBE_SIGNING_SECRET is not set")
    secret = settings.unsubscribe_signing_secret.get_secret_value()
    ctx = {
        "brief": brief,
        "greeting_name": (profile.display_name or "").split(" ")[0],
        "brief_url": brief_url(settings.app_base_url, d),
        "unsubscribe_url": unsubscribe_page_url(settings.app_base_url, profile.user_id, secret),
        "settings_url": f"{settings.app_base_url.rstrip('/')}/settings",
        "chat_url": f"{settings.app_base_url.rstrip('/')}/chat",
        "mailbox_notice": MAILBOX_NOTICE,
        "physical_address": settings.email_physical_address,
        "disclaimer_short": DISCLAIMER_SHORT,
        "disclaimer_long": DISCLAIMER_LONG,
    }
    return Rendered(
        html=_env.get_template("brief_email.html.j2").render(**ctx),
        text=_env.get_template("brief_email.txt.j2").render(**ctx),
        sms=render_sms(brief.sms_text, ctx["brief_url"]),
    )
