"""Send SMS through Twilio's REST API (no SDK)."""

from __future__ import annotations

import httpx

from research.config import Settings
from research.deliver.email import DeliveryError
from research.policy import to_gsm7

TWILIO_MESSAGES_URL = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"


async def send_sms(http: httpx.AsyncClient, settings: Settings, *, to: str, body: str) -> str:
    """Returns the Twilio message SID."""
    if not (settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_from_number):
        raise DeliveryError("Twilio credentials are not set")
    try:
        resp = await http.post(
            TWILIO_MESSAGES_URL.format(sid=settings.twilio_account_sid),
            data={"To": to, "From": settings.twilio_from_number, "Body": to_gsm7(body)},
            auth=(settings.twilio_account_sid, settings.twilio_auth_token.get_secret_value()),
        )
    except httpx.HTTPError as exc:
        raise DeliveryError(f"twilio transport error: {exc.__class__.__name__}") from exc
    if resp.status_code >= 400:
        raise DeliveryError(f"twilio HTTP {resp.status_code}: {resp.text[:300]}")
    sid = resp.json().get("sid")
    if not sid:
        raise DeliveryError("twilio response missing sid")
    return str(sid)
