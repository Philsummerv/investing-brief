"""Founder alerts with dedupe (docs/CONTRACTS.md#pipeline-runs, NFR21).

`raise_alert` inserts `(kind, dedupe_key)` into `public.ops_alerts` with `on conflict do nothing` and emails
`ADMIN_ALERT_EMAIL` through Resend only when a row was inserted, then sets `sent_at`. Every new alert is also
logged at ERROR with an `ALERT` prefix, so the Cloud Monitoring log-based alert catches it when email is not
configured or fails. Story 6.1 reuses this module for the other alert kinds.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any, Literal, Protocol

import httpx

from research.config import Settings
from research.deliver.email import RESEND_URL

log = logging.getLogger(__name__)

AlertKind = Literal[
    "job_failed",
    "deadline_missed",
    "brief_flagged",
    "budget_80",
    "budget_100",
    "bounce_spike",
    "undelivered",
    "issue_report",
    "other",
]


class AlertStore(Protocol):
    def insert_ops_alert(
        self, *, alert_date: date, kind: str, dedupe_key: str, detail: dict[str, Any]
    ) -> int | None: ...
    def mark_ops_alert_sent(self, alert_id: int, sent_at: datetime) -> None: ...


async def raise_alert(
    store: AlertStore,
    settings: Settings,
    http: httpx.AsyncClient | None,
    *,
    kind: AlertKind,
    dedupe_key: str,
    alert_date: date,
    subject: str,
    body: str,
    detail: dict[str, Any] | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> bool:
    """Returns True when this call created the alert (first time for this kind and key), else False."""
    alert_id = store.insert_ops_alert(
        alert_date=alert_date, kind=kind, dedupe_key=dedupe_key, detail={"subject": subject, **(detail or {})}
    )
    if alert_id is None:
        log.info("alert %s/%s already raised; not sending again", kind, dedupe_key)
        return False
    log.error("ALERT kind=%s key=%s: %s | %s", kind, dedupe_key, subject, body)
    if not settings.admin_alert_email or not settings.resend_api_key or http is None:
        log.warning(
            "alert %s/%s not emailed: ADMIN_ALERT_EMAIL or RESEND_API_KEY is not set", kind, dedupe_key
        )
        return True
    try:
        resp = await http.post(
            RESEND_URL,
            json={
                "from": settings.email_from,
                "to": [settings.admin_alert_email],
                "subject": f"[investingbrief.ai] {subject}",
                "text": body,
            },
            headers={
                "Authorization": f"Bearer {settings.resend_api_key.get_secret_value()}",
                "Idempotency-Key": f"ops-alert-{kind}-{dedupe_key}",
            },
        )
    except httpx.HTTPError as exc:
        log.error("alert %s/%s email failed: %s", kind, dedupe_key, exc.__class__.__name__)
        return True
    if resp.status_code >= 400:
        log.error("alert %s/%s email failed: resend HTTP %d", kind, dedupe_key, resp.status_code)
        return True
    store.mark_ops_alert_sent(alert_id, clock())
    return True
