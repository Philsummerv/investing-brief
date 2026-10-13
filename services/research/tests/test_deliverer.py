from datetime import UTC, datetime
from urllib.parse import parse_qs

import httpx
import pytest
import respx

from research.deliver.deliverer import HttpSenders, deliver, eligible_channels
from research.deliver.render import render_brief
from research.policy import DISCLAIMER_LONG, PROMOTIONS_TIP
from tests.helpers import RUN_DATE, USER_ID, FakeSenders, good_brief, make_settings, profile, seeded_storage

AFTER_7_ET = datetime(2026, 9, 16, 11, 30, tzinfo=UTC)  # 07:30 EDT
BEFORE_7_ET = datetime(2026, 9, 16, 10, 30, tzinfo=UTC)  # 06:30 EDT
SMS_ON = make_settings(sms_enabled=True)


def ready_storage(prof=None, review_status: str = "passed"):
    prof = prof or profile()
    storage = seeded_storage(prof)
    brief = good_brief()
    record = storage.upsert_brief(
        prof.user_id, RUN_DATE, title=brief.title, items=brief.model_dump(mode="json")
    )
    rendered = render_brief(brief, prof, RUN_DATE, SMS_ON)
    storage.update_brief(
        record.id,
        html=rendered.html,
        markdown=rendered.text,
        sms_text=rendered.sms,
        review_status=review_status,
        status="ready",
    )
    return storage, record.id


async def test_sends_both_channels_once_and_is_idempotent() -> None:
    storage, brief_id = ready_storage()
    senders = FakeSenders()

    report = await deliver(storage, SMS_ON, [profile()], now=AFTER_7_ET, senders=senders)

    assert sorted(report.sent) == [(USER_ID, "email"), (USER_ID, "sms")]
    email = dict(senders.sent)["email"]
    assert email["to"] == "pat@example.com" and DISCLAIMER_LONG in email["html"]
    assert email["idempotency_key"] == f"brief-{brief_id}-email"
    assert "/api/unsubscribe?token=" in email["unsubscribe_url"]
    assert {d.status for d in storage.list_deliveries(brief_id)} == {"sent"}
    assert storage.get_brief(USER_ID, RUN_DATE).status == "delivered"

    again = await deliver(storage, SMS_ON, [profile()], now=AFTER_7_ET, senders=senders)
    assert again.sent == [] and len(senders.sent) == 2
    assert len(storage.list_deliveries(brief_id)) == 2


async def test_first_brief_email_carries_the_promotions_tip_once() -> None:
    storage, brief_id = ready_storage()
    senders = FakeSenders()

    await deliver(storage, make_settings(), [profile()], now=AFTER_7_ET, senders=senders)
    first = dict(senders.sent)["email"]
    assert PROMOTIONS_TIP.replace("'", "&#39;") in first["html"] and PROMOTIONS_TIP in first["text"]

    # A later brief for the same user: the stored copy goes out, without the tip.
    day2 = RUN_DATE.replace(day=17)
    later = storage.upsert_brief(USER_ID, day2, title="Day two", items=good_brief().model_dump(mode="json"))
    rendered = render_brief(good_brief(), profile(), day2, make_settings())
    storage.update_brief(
        later.id,
        html=rendered.html,
        markdown=rendered.text,
        sms_text=rendered.sms,
        review_status="passed",
        status="ready",
    )
    await deliver(
        storage, make_settings(), [profile()], now=datetime(2026, 9, 17, 11, 30, tzinfo=UTC), senders=senders
    )
    second = senders.sent[-1][1]
    assert second["subject"] == "Day two"
    assert PROMOTIONS_TIP not in second["text"] and "Promotions" not in second["html"]


async def test_waits_for_user_local_delivery_time() -> None:
    storage, _ = ready_storage()
    senders = FakeSenders()
    await deliver(storage, SMS_ON, [profile()], now=BEFORE_7_ET, senders=senders)
    assert senders.sent == []

    west = profile(timezone="America/Los_Angeles")  # 04:30 PDT
    storage, _ = ready_storage(west)
    await deliver(storage, SMS_ON, [west], now=AFTER_7_ET, senders=senders)
    assert senders.sent == []


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"sms_opted_out": True}, ["email"]),
        ({"phone_verified": False}, ["email"]),
        ({"email_unsubscribed": True}, ["sms"]),
        ({"delivery_channel": "sms", "phone_e164": None}, []),
        ({"delivery_channel": "email"}, ["email"]),
    ],
)
def test_eligible_channels_respect_opt_outs(overrides: dict, expected: list[str]) -> None:
    channels, _ = eligible_channels(profile(**overrides), sms_enabled=True)
    assert channels == expected


async def test_sms_disabled_flag_skips_sms() -> None:
    assert make_settings().sms_enabled is False  # default per CONTRACTS
    channels, reasons = eligible_channels(profile(), sms_enabled=False)
    assert channels == ["email"] and reasons == ["sms: disabled (SMS_ENABLED=false)"]

    storage, brief_id = ready_storage()
    senders = FakeSenders()
    await deliver(storage, make_settings(), [profile()], now=AFTER_7_ET, senders=senders)
    assert [c for c, _ in senders.sent] == ["email"]
    assert [d.channel for d in storage.list_deliveries(brief_id)] == ["email"]
    assert storage.get_brief(USER_ID, RUN_DATE).status == "delivered"

    sms_only = profile(delivery_channel="sms")
    storage, _ = ready_storage(sms_only)
    report = await deliver(storage, make_settings(), [sms_only], now=AFTER_7_ET, senders=senders)
    assert report.skipped and storage.get_brief(USER_ID, RUN_DATE).status == "skipped"


async def test_sms_skipped_when_the_number_itself_is_opted_out() -> None:
    """Arch §16 row 21 / SMS-001: a STOP recorded for the number (any account or none) blocks SMS."""
    prof = profile()
    storage, brief_id = ready_storage(prof)
    storage.opted_out_numbers.add(prof.phone_e164)
    senders = FakeSenders()
    report = await deliver(storage, SMS_ON, [prof], now=AFTER_7_ET, senders=senders)
    assert [c for c, _ in senders.sent] == ["email"]
    assert [d.channel for d in storage.list_deliveries(brief_id)] == ["email"]

    channels, reasons = eligible_channels(prof, sms_enabled=True, number_opted_out=lambda phone: True)
    assert channels == ["email"] and reasons == ["sms: number opted out"]
    assert report.sent


def test_number_opt_out_is_not_queried_while_sms_is_disabled() -> None:
    def never(phone: str) -> bool:
        raise AssertionError("must not query sms_number_opted_out when SMS is off")

    channels, reasons = eligible_channels(profile(), sms_enabled=False, number_opted_out=never)
    assert channels == ["email"] and reasons == ["sms: disabled (SMS_ENABLED=false)"]


async def test_opted_out_sms_is_not_sent() -> None:
    prof = profile(sms_opted_out=True)
    storage, _ = ready_storage(prof)
    senders = FakeSenders()
    await deliver(storage, SMS_ON, [prof], now=AFTER_7_ET, senders=senders)
    assert [c for c, _ in senders.sent] == ["email"]


async def test_no_eligible_channel_marks_skipped() -> None:
    prof = profile(delivery_channel="email", email_unsubscribed=True)
    storage, _ = ready_storage(prof)
    senders = FakeSenders()
    report = await deliver(storage, SMS_ON, [prof], now=AFTER_7_ET, senders=senders)
    assert senders.sent == [] and report.skipped
    assert storage.get_brief(USER_ID, RUN_DATE).status == "skipped"


async def test_unreviewed_brief_is_not_sent() -> None:
    storage, _ = ready_storage(review_status="pending")
    senders = FakeSenders()
    await deliver(storage, SMS_ON, [profile()], now=AFTER_7_ET, senders=senders)
    assert senders.sent == []


async def test_failures_retry_until_max_attempts() -> None:
    prof = profile(delivery_channel="email")
    storage, brief_id = ready_storage(prof)
    senders = FakeSenders(fail={"email"})
    settings = make_settings(sms_enabled=True, delivery_max_attempts=2)

    await deliver(storage, settings, [prof], now=AFTER_7_ET, senders=senders)
    assert storage.get_brief(USER_ID, RUN_DATE).status == "ready"
    await deliver(storage, settings, [prof], now=AFTER_7_ET, senders=senders)
    assert storage.get_brief(USER_ID, RUN_DATE).status == "failed"
    await deliver(storage, settings, [prof], now=AFTER_7_ET, senders=senders)
    assert [d.status for d in storage.list_deliveries(brief_id)] == ["failed", "failed"]


async def test_concurrent_run_is_locked_out() -> None:
    storage, brief_id = ready_storage()
    storage.acquire_lock(f"deliver:{brief_id}")
    senders = FakeSenders()
    await deliver(storage, SMS_ON, [profile()], now=AFTER_7_ET, senders=senders)
    assert senders.sent == []


@respx.mock
async def test_http_senders_call_resend_and_twilio() -> None:
    resend = respx.post("https://api.resend.com/emails").mock(
        return_value=httpx.Response(200, json={"id": "re_1"})
    )
    twilio = respx.post("https://api.twilio.com/2010-04-01/Accounts/AC123/Messages.json").mock(
        return_value=httpx.Response(201, json={"sid": "SM1"})
    )
    settings = SMS_ON
    async with httpx.AsyncClient() as http:
        senders = HttpSenders(http, settings)
        assert (
            await senders.email(
                to="pat@example.com",
                subject="S",
                html="<p>h</p>",
                text="t",
                unsubscribe_url="https://u",
                idempotency_key="k",
            )
            == "re_1"
        )
        assert await senders.sms(to="+14155550123", body="hello — “world” 🚀") == "SM1"

    payload = resend.calls.last.request
    body = httpx.Response(200, content=payload.content).json()
    # PRD F8: no-reply sender, no Reply-To header.
    assert "reply_to" not in body and body["from"] == settings.email_from
    assert body["headers"]["List-Unsubscribe"] == "<https://u>"
    assert payload.headers["Idempotency-Key"] == "k"
    form = parse_qs(twilio.calls.last.request.content.decode())
    assert form["Body"] == ['hello - "world" ']  # GSM-7 right before sending
