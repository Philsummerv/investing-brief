"""Render a brief to email HTML, plain text, and SMS. Disclaimers are always inserted here.

PRD v0.5 (F8, FR45): the email is a one-way teaser (title, `email_teaser`, the holdings with something new, a
"Read your full brief online" link, an "Ask a question in chat" link, and the footer). The full four-section
brief is only on the web brief page (docs/CONTRACTS.md#brief-email); the website is the product, the email is
an optional notification (PRD F26).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import date
from urllib.parse import quote, urlsplit

from jinja2 import Environment, PackageLoader, StrictUndefined, select_autoescape

from research.config import Settings
from research.models import Brief, Profile
from research.policy import (
    DISCLAIMER_LONG,
    DISCLAIMER_SHORT,
    GSM7_BASIC,
    GSM7_EXTENDED,
    MAILBOX_NOTICE,
    PROMOTIONS_TIP,
    SMS_FOOTER,
    to_gsm7,
)

MAX_TEASER_HOLDINGS = 5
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


def link_token(secret: str, brief_id: str, kind: str, url: str) -> str:
    """docs/CONTRACTS.md#engagement: base64url(json) + "." + hex(HMAC_SHA256(secret, base64url(json)))."""
    payload = json.dumps({"v": 1, "b": brief_id, "k": kind, "u": url}, separators=(",", ":"))
    encoded = base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=")
    signature = hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).hexdigest()
    return f"{encoded}.{signature}"


def tracked_link(settings: Settings, brief_id: str | None, kind: str, url: str) -> str:
    """A signed first-party /r/ link only when LINK_TRACKING_ENABLED is true, LINK_SIGNING_SECRET is set, and the brief
    has an id; otherwise the URL itself. The founder's decision (2026-10-02): straight links until the web /r/ route
    (Story 4.6) exists, whether or not the secret happens to be mounted."""
    if not settings.link_tracking_enabled or not settings.link_signing_secret or not brief_id:
        return url
    token = link_token(settings.link_signing_secret.get_secret_value(), brief_id, kind, url)
    return f"{settings.app_base_url.rstrip('/')}/r/{token}"


def teaser_holdings(brief: Brief) -> list[tuple[str, str]]:
    """(symbol, top headline) for the holdings with something new, in brief order, at most 5 (FR45)."""
    if brief.holdings:
        out = []
        for h in brief.holdings:
            items = [item for items in h.sections.values() for item in items]
            if h.coverage in ("full", "limited") and items:
                top = max(items, key=lambda i: i.importance or 0)
                out.append((h.symbol, top.headline))
        return out[:MAX_TEASER_HOLDINGS]
    return [(item.symbol, item.headline) for item in brief.items][:MAX_TEASER_HOLDINGS]  # briefs before v0.5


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


def render_brief(
    brief: Brief,
    profile: Profile,
    d: date,
    settings: Settings,
    *,
    brief_id: str | None = None,
    first_email: bool = False,
) -> Rendered:
    if not settings.unsubscribe_signing_secret:
        raise RenderError("UNSUBSCRIBE_SIGNING_SECRET is not set")
    secret = settings.unsubscribe_signing_secret.get_secret_value()
    base = settings.app_base_url.rstrip("/")
    page = brief_url(settings.app_base_url, d)
    sources = brief.themes[0].source_urls if brief.themes else []
    theme_url = next((u for u in sources if u.startswith(("https://", "http://"))), "")
    ctx = {
        "brief": brief,
        "teaser": brief.email_teaser or brief.intro,
        # Story 11.1 AC5: the first connect-the-dots line leads the email, above the teaser (absent: nothing changes).
        "theme": brief.themes[0].text if brief.themes else "",
        # QA THM-006: the theme's source, linked after the line (the publisher's site name as the link text).
        "theme_url": theme_url,
        "theme_source": (urlsplit(theme_url).hostname or "").removeprefix("www."),
        "holdings": teaser_holdings(brief),
        "greeting_name": (profile.display_name or "").split(" ")[0],
        "full_brief_url": tracked_link(settings, brief_id, "brief", page),
        "chat_url": tracked_link(settings, brief_id, "chat", f"{base}/chat"),
        "unsubscribe_url": unsubscribe_page_url(settings.app_base_url, profile.user_id, secret),
        "settings_url": f"{base}/settings",
        "mailbox_notice": MAILBOX_NOTICE,
        # The deliverer sets first_email when the user has never been sent a brief email.
        "promotions_tip": PROMOTIONS_TIP if first_email else "",
        "physical_address": settings.email_physical_address,
        "disclaimer_short": DISCLAIMER_SHORT,
        "disclaimer_long": DISCLAIMER_LONG,
    }
    return Rendered(
        html=_env.get_template("brief_email.html.j2").render(**ctx),
        text=_env.get_template("brief_email.txt.j2").render(**ctx),
        sms=render_sms(brief.sms_text, page),
    )
