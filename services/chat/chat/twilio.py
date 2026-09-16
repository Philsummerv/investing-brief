"""Twilio helpers: request signature validation, TwiML, and the REST sender for slow replies."""

from __future__ import annotations

import base64
import hashlib
import hmac
from collections.abc import Iterable, Mapping
from typing import Protocol
from urllib.parse import urlsplit, urlunsplit
from xml.sax.saxutils import escape

import httpx

from chat.policy import to_gsm7


def compute_signature(auth_token: str, url: str, params: Iterable[tuple[str, str]]) -> str:
    """Twilio's algorithm: the full URL, then each POST param name+value sorted by name, HMAC-SHA1, base64."""
    payload = url + "".join(k + v for k, v in sorted(params, key=lambda kv: (kv[0], kv[1])))
    digest = hmac.new(auth_token.encode("utf-8"), payload.encode("utf-8"), hashlib.sha1).digest()
    return base64.b64encode(digest).decode("ascii")


def _port_variants(url: str) -> list[str]:
    """Twilio may sign with or without the default port, so accept both forms."""
    parts = urlsplit(url)
    default_port = {"https": 443, "http": 80}.get(parts.scheme)
    host = parts.hostname or ""
    if parts.port is None and default_port:
        with_port = parts._replace(netloc=f"{host}:{default_port}")
        return [url, urlunsplit(with_port)]
    if parts.port == default_port:
        return [url, urlunsplit(parts._replace(netloc=host))]
    return [url]


def validate_signature(auth_token: str, url: str, params: Iterable[tuple[str, str]], signature: str | None) -> bool:
    if not auth_token or not signature:
        return False
    items = list(params)
    return any(
        hmac.compare_digest(compute_signature(auth_token, candidate, items), signature)
        for candidate in _port_variants(url)
    )


def public_request_url(
    headers: Mapping[str, str], scheme: str, host: str, path: str, query: str, public_base_url: str = ""
) -> str:
    """The URL Twilio called, as seen from outside Cloud Run's TLS-terminating proxy."""
    suffix = path + (f"?{query}" if query else "")
    if public_base_url:
        return public_base_url.rstrip("/") + suffix
    proto = (headers.get("x-forwarded-proto") or scheme).split(",")[0].strip()
    fwd_host = (headers.get("x-forwarded-host") or headers.get("host") or host).split(",")[0].strip()
    return f"{proto}://{fwd_host}{suffix}"


def twiml_message(body: str | None) -> str:
    inner = f"<Message>{escape(to_gsm7(body))}</Message>" if body else ""
    return f'<?xml version="1.0" encoding="UTF-8"?><Response>{inner}</Response>'


class SmsSender(Protocol):
    def send(self, to: str, body: str) -> None: ...


class TwilioRestSender:
    def __init__(self, account_sid: str, auth_token: str, from_number: str, *, http: httpx.Client | None = None):
        self._sid = account_sid
        self._token = auth_token
        self._from = from_number
        self._http = http or httpx.Client(timeout=15.0)

    def send(self, to: str, body: str) -> None:
        resp = self._http.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{self._sid}/Messages.json",
            auth=(self._sid, self._token),
            data={"To": to, "From": self._from, "Body": to_gsm7(body)},
        )
        resp.raise_for_status()
