"""Senders that record messages in memory instead of calling Resend or Twilio (RESEARCH_FAKE_SENDERS=1)."""

from __future__ import annotations

import logging
import uuid
from typing import Any

log = logging.getLogger(__name__)


class RecordingSenders:
    """Implements `research.deliver.deliverer.Senders`. Returns fake provider ids prefixed `fake-`."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, dict[str, Any]]] = []

    async def email(
        self, *, to: str, subject: str, html: str, text: str, unsubscribe_url: str, idempotency_key: str
    ) -> str:
        self.sent.append(
            ("email", {"to": to, "subject": subject, "html": html, "text": text,
                       "unsubscribe_url": unsubscribe_url, "idempotency_key": idempotency_key})
        )  # fmt: skip
        provider_id = f"fake-email-{uuid.uuid4()}"
        log.info("fake sender: email to %s recorded as %s", to, provider_id)
        return provider_id

    async def sms(self, *, to: str, body: str) -> str:
        self.sent.append(("sms", {"to": to, "body": body}))
        provider_id = f"fake-sms-{uuid.uuid4()}"
        log.info("fake sender: sms to %s recorded as %s", to, provider_id)
        return provider_id
