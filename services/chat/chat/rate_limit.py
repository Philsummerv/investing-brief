"""Per-user daily message caps (PRD D11): one across all channels, and a lower one for SMS."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from chat.db import Channel, Storage


@dataclass
class RateLimitResult:
    allowed: bool
    used: int
    cap: int
    scope: str = "all"  # "all" channels, or "sms"


def check_daily_limit(
    storage: Storage, user_id: str, day: date, cap: int, *, channel: Channel | None = None, sms_cap: int | None = None
) -> RateLimitResult:
    """Call before storing the new message: counts user messages already sent on the user's local day."""
    used = storage.count_user_messages_on(user_id, day)
    if used >= cap:
        return RateLimitResult(allowed=False, used=used, cap=cap)
    if channel == "sms" and sms_cap is not None:
        sms_used = storage.count_user_messages_on(user_id, day, channel="sms")
        if sms_used >= sms_cap:
            return RateLimitResult(allowed=False, used=sms_used, cap=sms_cap, scope="sms")
    return RateLimitResult(allowed=True, used=used, cap=cap)


def limit_reached_text(result: RateLimitResult) -> str:
    if result.scope == "sms":
        return (
            f"You've reached today's limit of {result.cap} text messages. You can keep chatting by email or on the "
            "web, and the text limit resets tomorrow."
        )
    return (
        f"You've reached today's limit of {result.cap} chat messages. The limit resets tomorrow, and your brief "
        "will still arrive as usual."
    )
