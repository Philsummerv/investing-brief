from __future__ import annotations

import threading
import time
from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from chat.app import Services, create_app
from chat.assistant import Assistant
from chat.config import Settings
from chat.db import Holding, InMemoryStorage, Profile

USER_ID = "11111111-1111-1111-1111-111111111111"
PHONE = "+14155550123"
EMAIL = "investor@example.com"
# 14:00 UTC is 10:00 in New York, so the user's local date is 2026-09-16.
NOW = datetime(2026, 9, 16, 14, 0, tzinfo=UTC)
TODAY = date(2026, 9, 16)


def text_block(text: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=text)


def tool_use_block(name: str, input: dict[str, Any] | None = None, id: str = "toolu_1") -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", id=id, name=name, input=input or {})


def response(*blocks: SimpleNamespace, stop_reason: str = "end_turn", model: str = "claude-opus-5") -> SimpleNamespace:
    return SimpleNamespace(
        content=list(blocks),
        stop_reason=stop_reason,
        model=model,
        usage=SimpleNamespace(
            input_tokens=100, output_tokens=20, cache_creation_input_tokens=0, cache_read_input_tokens=50
        ),
    )


class FakeMessages:
    def __init__(self, responses: list[SimpleNamespace], delay: float = 0.0) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []
        self.delay = delay
        self._lock = threading.Lock()

    def create(self, **kwargs: Any) -> SimpleNamespace:
        if self.delay:
            time.sleep(self.delay)
        with self._lock:
            # Snapshot messages: the loop keeps appending to its list after the call.
            self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
            if not self.responses:
                raise AssertionError("FakeClaude ran out of scripted responses")
            return self.responses.pop(0)


class FakeClaude:
    def __init__(self, responses: list[SimpleNamespace] | None = None, delay: float = 0.0) -> None:
        self.beta = SimpleNamespace(messages=FakeMessages(responses or [], delay))

    @property
    def calls(self) -> list[dict[str, Any]]:
        return self.beta.messages.calls


class FakeSmsSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send(self, to: str, body: str) -> None:
        self.sent.append((to, body))


class FakeEmailSender:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    def send(self, *, to: str, subject: str, text: str, headers: dict[str, str]) -> None:
        self.sent.append({"to": to, "subject": subject, "text": text, "headers": headers})


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        database_url="postgresql://unused",
        app_base_url="https://app.example.com",
        chat_service_shared_secret="svc-secret",
        twilio_auth_token="twilio-token",
        twilio_account_sid="AC123",
        twilio_from_number="+18005550100",
        inbound_email_webhook_secret="email-secret",
        unsubscribe_signing_secret="unsub-secret",
        email_from="Investing Brief <brief@example.com>",
        email_reply_to="reply@inbound.example.com",
        support_email="help@example.com",
        # Pinned so the Opus-only paths (fallbacks, mid-conversation system) stay covered.
        model_chat="claude-opus-5",
        chat_daily_message_cap=30,
        chat_sms_daily_message_cap=10,
        sms_sync_reply_seconds=5.0,
        sms_enabled=True,
        personalization_mode="format_only",
        anthropic_api_key="",
        voyage_api_key="",
    )


@pytest.fixture
def storage() -> InMemoryStorage:
    s = InMemoryStorage()
    s.add_profile(
        Profile(
            user_id=USER_ID,
            email=EMAIL,
            email_verified=True,
            phone_e164=PHONE,
            phone_verified=True,
            questionnaire={
                "version": 1,
                "goals": ["growth"],
                "time_horizon": "gt_10y",
                "risk_score": 3,
                "experience": "beginner",
                "chat_style": "simple",
                "chat_glossary": True,
                "chat_focus": "dividends",
            },
        )
    )
    s.holdings[USER_ID] = [Holding(symbol="AAPL", name="Apple Inc.", weight_pct=40.0)]
    s.watchlists[USER_ID] = ["MSFT"]
    return s


def make_assistant(storage: InMemoryStorage, settings: Settings, client: FakeClaude) -> Assistant:
    return Assistant(storage, client, settings, now=lambda: NOW)


def make_app(
    storage: InMemoryStorage, settings: Settings, client: FakeClaude
) -> tuple[Any, FakeSmsSender, FakeEmailSender]:
    sms, email = FakeSmsSender(), FakeEmailSender()
    services = Services(
        settings=settings,
        storage=storage,
        assistant=make_assistant(storage, settings, client),
        sms_sender=sms,
        email_sender=email,
    )
    return create_app(services), sms, email
