"""Environment-driven settings for the chat service (see the repo-root .env.example)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../../.env"), extra="ignore", case_sensitive=False)

    # Storage
    database_url: str = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"

    # Public URLs
    app_base_url: str = "http://localhost:3000"
    # Externally visible base URL of this service (e.g. https://chat-xyz.a.run.app). Optional: when
    # unset, Twilio signatures are checked against the URL rebuilt from X-Forwarded-Proto/Host.
    chat_public_base_url: str = ""
    chat_service_shared_secret: str = ""

    # Product mode (docs/CONTRACTS.md#personalization-mode)
    personalization_mode: Literal["format_only", "goal_aware"] = "format_only"
    # Email-first beta: when false, SMS webhooks only handle STOP/START/HELP and point other texts to the web.
    sms_enabled: bool = False
    # PRD FR44 / docs/CONTRACTS.md#four-sections: Market commentary is shown only to ADMIN_EMAILS until counsel
    # signs off (Story 6.4 AC5). ADMIN_EMAILS is comma-separated and compared lower-cased.
    commentary_section_enabled: bool = False
    admin_emails: str = ""

    def can_see_commentary(self, email: str | None) -> bool:
        if self.commentary_section_enabled:
            return True
        admins = {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}
        return bool(email) and email.strip().lower() in admins

    # Claude
    anthropic_api_key: str = ""
    # Founder-testing default (2026-09-29); switch to claude-opus-5 before inviting other users.
    model_chat: str = "claude-sonnet-5"
    chat_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    chat_max_tokens: int = 8000
    chat_max_iterations: int = 6
    chat_history_messages: int = 20

    # Knowledge base
    voyage_api_key: str = ""
    voyage_model: str = "voyage-3.5"
    kb_corpus_version: str = ""  # empty = newest corpus_version present in kb_chunks

    # Limits
    chat_daily_message_cap: int = 30
    chat_sms_daily_message_cap: int = 10
    # Seconds the SMS webhook waits for the assistant before answering Twilio with empty TwiML and
    # sending the reply through the REST API instead (Twilio gives up after 15s).
    sms_sync_reply_seconds: float = 10.0

    # Email is outbound only: brief emails are no-reply (PRD F8), so the chat service reads no inbound mail.
    resend_api_key: str = ""
    email_from: str = "Investing Brief <no-reply@example.com>"

    # SMS
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""

    support_email: str = "support@example.com"


@lru_cache
def get_settings() -> Settings:
    return Settings()
