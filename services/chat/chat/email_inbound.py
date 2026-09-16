"""Inbound email parsing (generic JSON webhook), quoted-reply stripping, and the Resend reply sender."""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import re
from dataclasses import dataclass, field
from email.utils import parseaddr
from typing import Any, Protocol

import httpx


@dataclass
class InboundEmail:
    sender: str  # bare address, lowercased
    subject: str
    text: str  # new text only, quoted history removed
    message_id: str | None = None
    references: list[str] = field(default_factory=list)
    auto_submitted: bool = False


_ON_WROTE = re.compile(r"^\s*On\b.*\bwrote:\s*$", re.I)
_ON_START = re.compile(r"^\s*On\s.+", re.I)
_WROTE_END = re.compile(r".*\bwrote:\s*$", re.I)
_ORIGINAL = re.compile(r"^\s*-{2,}\s*(?:Original Message|Forwarded message)\s*-{2,}", re.I)
_UNDERSCORES = re.compile(r"^\s*_{10,}\s*$")
_HEADER_FROM = re.compile(r"^\s*\*?From:\*?\s", re.I)
_HEADER_NEXT = re.compile(r"^\s*\*?(?:Sent|Date|To|Subject|Cc):\*?\s", re.I)
_SENT_FROM = re.compile(r"^\s*Sent from my\b", re.I)


def strip_quoted_reply(text: str) -> str:
    """Keep only what the sender wrote: drop "> " lines and cut at "On ... wrote:" and similar markers."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    kept: list[str] = []
    for i, line in enumerate(lines):
        nxt = lines[i + 1] if i + 1 < len(lines) else ""
        if _ON_WROTE.match(line) or (_ON_START.match(line) and _WROTE_END.match(nxt)):
            break
        if _ORIGINAL.match(line) or _UNDERSCORES.match(line) or line.rstrip() == "--":
            break
        if _HEADER_FROM.match(line) and any(_HEADER_NEXT.match(n) for n in lines[i + 1 : i + 4]):
            break
        if line.lstrip().startswith(">") or _SENT_FROM.match(line):
            continue
        kept.append(line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()


def html_to_text(markup: str) -> str:
    markup = re.sub(r"(?is)<(script|style|blockquote)\b.*?</\1>", "", markup)
    markup = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", markup)
    return html.unescape(re.sub(r"<[^>]+>", "", markup))


def _address(value: Any) -> str:
    if isinstance(value, list):
        value = value[0] if value else ""
    if isinstance(value, dict):
        lowered = {str(k).lower(): v for k, v in value.items()}
        value = lowered.get("email") or lowered.get("address") or ""
    return parseaddr(str(value or ""))[1].strip().lower()


def _headers(payload: dict[str, Any]) -> dict[str, str]:
    raw = payload.get("headers") or {}
    if isinstance(raw, list):  # [{"name": ..., "value": ...}], any key case
        pairs = ({str(k).lower(): v for k, v in h.items()} for h in raw if isinstance(h, dict))
        raw = {p.get("name", ""): p.get("value", "") for p in pairs}
    return {str(k).lower(): str(v) for k, v in raw.items()} if isinstance(raw, dict) else {}


def parse_inbound(payload: dict[str, Any]) -> InboundEmail:
    """Accepts a generic JSON shape (top level or under "data"): from, subject, text/html, message_id, headers.

    Keys are matched case-insensitively, so Postmark's inbound shape (From, Subject, TextBody, HtmlBody,
    Headers[{Name, Value}]) works as-is.
    """
    raw = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    data = {str(k).lower(): v for k, v in raw.items()}
    headers = _headers(data)
    body = data.get("text") or data.get("textbody") or data.get("plain") or data.get("body_plain") or ""
    html_body = data.get("html") or data.get("htmlbody")
    if not body and html_body:
        body = html_to_text(str(html_body))
    # Prefer the RFC Message-ID header: some providers' own "MessageID" is an internal id.
    message_id = headers.get("message-id") or data.get("message_id") or data.get("messageid")
    refs = data.get("references") or headers.get("references") or ""
    references = refs.split() if isinstance(refs, str) else [str(r) for r in refs]
    auto = headers.get("auto-submitted", "no").lower() not in ("", "no") or "x-autoreply" in headers
    return InboundEmail(
        sender=_address(data.get("fromfull") or data.get("from") or headers.get("from")),
        subject=str(data.get("subject") or headers.get("subject") or "").strip(),
        text=strip_quoted_reply(str(body)),
        message_id=str(message_id).strip() if message_id else None,
        references=references,
        auto_submitted=auto,
    )


_AUTOMATED_SENDER = re.compile(r"^(?:mailer-daemon|postmaster|no-?reply|do-?not-?reply|bounces?)\b", re.I)
_AUTO_SUBJECT = re.compile(r"^(?:automatic reply|auto(?:matic)?-?reply|out of (?:the )?office|undeliverable)", re.I)


def looks_automated(msg: InboundEmail, own_addresses: set[str]) -> bool:
    return (
        msg.auto_submitted
        or not msg.sender
        or msg.sender in own_addresses
        or bool(_AUTOMATED_SENDER.match(msg.sender.split("@")[0]))
        or bool(_AUTO_SUBJECT.match(msg.subject))
    )


def reply_subject(subject: str) -> str:
    subject = subject.strip() or "Your Investing Brief question"
    return subject if re.match(r"^re:", subject, re.I) else f"Re: {subject}"


def threading_headers(msg: InboundEmail) -> dict[str, str]:
    if not msg.message_id:
        return {}
    refs = [*msg.references, msg.message_id] if msg.message_id not in msg.references else msg.references
    return {"In-Reply-To": msg.message_id, "References": " ".join(refs)}


def unsubscribe_token(user_id: str, secret: str) -> str:
    """base64url(user_id) without padding + "." + hex(HMAC_SHA256(secret, user_id)), per CONTRACTS."""
    encoded = base64.urlsafe_b64encode(user_id.encode()).decode().rstrip("=")
    signature = hmac.new(secret.encode(), user_id.encode(), hashlib.sha256).hexdigest()
    return f"{encoded}.{signature}"


def unsubscribe_url(app_base_url: str, user_id: str, secret: str) -> str:
    """The GET confirm page; it changes nothing until the user presses the button (link-scanner safe)."""
    return f"{app_base_url.rstrip('/')}/unsubscribe?token={unsubscribe_token(user_id, secret)}"


class EmailSender(Protocol):
    def send(self, *, to: str, subject: str, text: str, headers: dict[str, str]) -> None: ...


class ResendSender:
    def __init__(self, api_key: str, from_addr: str, reply_to: str = "", *, http: httpx.Client | None = None):
        self._api_key = api_key
        self._from = from_addr
        self._reply_to = reply_to
        self._http = http or httpx.Client(timeout=15.0)

    def send(self, *, to: str, subject: str, text: str, headers: dict[str, str]) -> None:
        payload: dict[str, Any] = {"from": self._from, "to": [to], "subject": subject, "text": text}
        if headers:
            payload["headers"] = headers
        if self._reply_to:
            payload["reply_to"] = self._reply_to
        resp = self._http.post(
            "https://api.resend.com/emails", headers={"Authorization": f"Bearer {self._api_key}"}, json=payload
        )
        resp.raise_for_status()
