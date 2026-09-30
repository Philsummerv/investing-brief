"""Send email through Resend's REST API. Brief emails are no-reply (PRD F8): `EMAIL_FROM`, no Reply-To."""

from __future__ import annotations

import httpx

from research.config import Settings

RESEND_URL = "https://api.resend.com/emails"


class DeliveryError(Exception):
    pass


async def send_email(
    http: httpx.AsyncClient,
    settings: Settings,
    *,
    to: str,
    subject: str,
    html: str,
    text: str,
    unsubscribe_url: str,
    idempotency_key: str,
) -> str:
    """Returns the Resend message id."""
    if not settings.resend_api_key:
        raise DeliveryError("RESEND_API_KEY is not set")
    payload = {
        "from": settings.email_from,
        "to": [to],
        "subject": subject,
        "html": html,
        "text": text,
        "headers": {
            "List-Unsubscribe": f"<{unsubscribe_url}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        },
    }
    try:
        resp = await http.post(
            RESEND_URL,
            json=payload,
            headers={
                "Authorization": f"Bearer {settings.resend_api_key.get_secret_value()}",
                "Idempotency-Key": idempotency_key,
            },
        )
    except httpx.HTTPError as exc:
        raise DeliveryError(f"resend transport error: {exc.__class__.__name__}") from exc
    if resp.status_code >= 400:
        raise DeliveryError(f"resend HTTP {resp.status_code}: {resp.text[:300]}")
    message_id = resp.json().get("id")
    if not message_id:
        raise DeliveryError("resend response missing id")
    return str(message_id)
