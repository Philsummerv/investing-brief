"""Deliver briefs that are ready and due in each user's local time. Safe to run every 15 minutes."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

import httpx
from pydantic import ValidationError

from research.calendar_utils import user_local_now
from research.config import Settings
from research.db import Storage
from research.deliver import email as email_mod
from research.deliver import sms as sms_mod
from research.deliver.email import DeliveryError
from research.deliver.render import RenderError, one_click_unsubscribe_url, render_brief
from research.models import Brief, BriefRecord, Profile

log = logging.getLogger(__name__)

DELIVERABLE_REVIEW = frozenset({"passed", "rewritten"})
SUCCESS = frozenset({"sent", "delivered"})


class Senders(Protocol):
    async def email(
        self, *, to: str, subject: str, html: str, text: str, unsubscribe_url: str, idempotency_key: str
    ) -> str: ...

    async def sms(self, *, to: str, body: str) -> str: ...


class HttpSenders:
    def __init__(self, http: httpx.AsyncClient, settings: Settings) -> None:
        self._http = http
        self._settings = settings

    async def email(
        self, *, to: str, subject: str, html: str, text: str, unsubscribe_url: str, idempotency_key: str
    ) -> str:
        return await email_mod.send_email(
            self._http,
            self._settings,
            to=to,
            subject=subject,
            html=html,
            text=text,
            unsubscribe_url=unsubscribe_url,
            idempotency_key=idempotency_key,
        )

    async def sms(self, *, to: str, body: str) -> str:
        return await sms_mod.send_sms(self._http, self._settings, to=to, body=body)


@dataclass
class DeliveryReport:
    sent: list[tuple[str, str]] = field(default_factory=list)
    failed: list[tuple[str, str, str]] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)


def eligible_channels(
    profile: Profile,
    *,
    sms_enabled: bool,
    number_opted_out: Callable[[str], bool] | None = None,
) -> tuple[list[str], list[str]]:
    """Returns (channels to send, reasons channels were excluded) per the CONTRACTS opt-out rules.

    `number_opted_out` checks the number itself (`public.sms_number_opted_out`, SMS-001): a STOP from that
    phone, even one sent before it was linked to this account, blocks SMS until a later START or web consent.
    It is only consulted when everything else allows SMS, so it stays inert while SMS_ENABLED=false.
    """
    wanted = ["email", "sms"] if profile.delivery_channel == "both" else [profile.delivery_channel]
    channels: list[str] = []
    reasons: list[str] = []
    if "email" in wanted:
        if profile.email_unsubscribed:
            reasons.append("email: unsubscribed")
        elif not profile.email:
            reasons.append("email: no address")
        else:
            channels.append("email")
    if "sms" in wanted:
        if not sms_enabled:
            reasons.append("sms: disabled (SMS_ENABLED=false)")
        elif profile.sms_opted_out:
            reasons.append("sms: opted out")
        elif not profile.phone_e164 or not profile.phone_verified:
            reasons.append("sms: phone not verified")
        elif number_opted_out is not None and number_opted_out(profile.phone_e164):
            reasons.append("sms: number opted out")
        else:
            channels.append("sms")
    return channels, reasons


def is_due(profile: Profile, record: BriefRecord | None, now: datetime) -> bool:
    if record is None or record.status != "ready" or record.review_status not in DELIVERABLE_REVIEW:
        return False
    local = user_local_now(profile.timezone, now)
    return record.date == local.date() and local.time() >= profile.delivery_time


async def deliver_brief(
    storage: Storage,
    settings: Settings,
    profile: Profile,
    record: BriefRecord,
    senders: Senders,
    report: DeliveryReport,
) -> None:
    channels, reasons = eligible_channels(
        profile, sms_enabled=settings.sms_enabled, number_opted_out=storage.sms_number_opted_out
    )
    uid = profile.user_id
    if not channels:
        storage.update_brief(record.id, status="skipped")
        report.skipped.append((uid, "; ".join(reasons) or "no channel"))
        return

    html, text, sms = record.html, record.markdown, record.sms_text
    if not (html and text and sms):
        try:
            rendered = render_brief(Brief.model_validate(record.items), profile, record.date, settings)
        except (RenderError, ValidationError) as exc:
            log.error("deliver: cannot render brief %s: %s", record.id, exc)
            report.failed.append((uid, "render", str(exc)))
            return
        html, text, sms = rendered.html, rendered.text, rendered.sms

    if "email" in channels and not storage.has_sent_email(uid):
        # First brief email: add the one-time Gmail Promotions tip; on failure send the stored copy.
        try:
            first = render_brief(
                Brief.model_validate(record.items),
                profile,
                record.date,
                settings,
                brief_id=record.id,
                first_email=True,
            )
            html, text = first.html, first.text
        except (RenderError, ValidationError) as exc:
            log.warning("deliver: no first-email tip for brief %s: %s", record.id, exc)

    history = storage.list_deliveries(record.id)
    done: list[str] = []
    exhausted: list[str] = []
    for channel in channels:
        attempts = [d for d in history if d.channel == channel]
        if any(d.status in SUCCESS for d in attempts):
            done.append(channel)
            continue
        if len(attempts) >= settings.delivery_max_attempts:
            exhausted.append(channel)
            continue
        try:
            if channel == "email":
                provider_id = await senders.email(
                    to=profile.email or "",
                    subject=record.title or "Your investingbrief.ai brief",
                    html=html,
                    text=text,
                    unsubscribe_url=one_click_unsubscribe_url(
                        settings.app_base_url,
                        uid,
                        settings.unsubscribe_signing_secret.get_secret_value()
                        if settings.unsubscribe_signing_secret
                        else "",
                    ),
                    idempotency_key=f"brief-{record.id}-email",
                )
            else:
                provider_id = await senders.sms(to=profile.phone_e164 or "", body=sms)
        except DeliveryError as exc:
            storage.insert_delivery(
                brief_id=record.id,
                user_id=uid,
                channel=channel,
                status="failed",
                provider_id=None,
                error=str(exc),
            )
            report.failed.append((uid, channel, str(exc)))
            if len(attempts) + 1 >= settings.delivery_max_attempts:
                exhausted.append(channel)
            continue
        storage.insert_delivery(
            brief_id=record.id,
            user_id=uid,
            channel=channel,
            status="sent",
            provider_id=provider_id,
            error=None,
        )
        report.sent.append((uid, channel))
        done.append(channel)

    if len(done) + len(exhausted) == len(channels):
        storage.update_brief(record.id, status="delivered" if done else "failed")


async def deliver(
    storage: Storage,
    settings: Settings,
    profiles: Sequence[Profile],
    *,
    now: datetime,
    senders: Senders,
) -> DeliveryReport:
    report = DeliveryReport()
    for profile in profiles:
        local_date = user_local_now(profile.timezone, now).date()
        record = storage.get_brief(profile.user_id, local_date)
        if not is_due(profile, record, now):
            continue
        assert record is not None
        lock = f"deliver:{record.id}"
        if not storage.acquire_lock(lock):
            log.info("deliver: brief %s is being delivered by another run", record.id)
            continue
        try:
            fresh = storage.get_brief(profile.user_id, local_date)
            if fresh and is_due(profile, fresh, now):
                await deliver_brief(storage, settings, profile, fresh, senders, report)
        finally:
            storage.release_lock(lock)
    log.info(
        "deliver: sent=%d failed=%d skipped=%d", len(report.sent), len(report.failed), len(report.skipped)
    )
    return report
