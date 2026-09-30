"""Environment-driven settings. Every model ID, domain list and concurrency knob lives here."""

from __future__ import annotations

from datetime import time
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_MODEL = "claude-opus-5"

# Server-side refusal fallback: `fallbacks="default"` requires exactly this beta header.
FALLBACK_BETA = "server-side-fallback-2026-07-01"

WEB_SEARCH_TOOL_TYPE = "web_search_20260209"

REPUTABLE_DOMAINS: tuple[str, ...] = (
    "sec.gov",
    "reuters.com",
    "apnews.com",
    "cnbc.com",
    "marketwatch.com",
    "wsj.com",
    "bloomberg.com",
    "ft.com",
    "barrons.com",
    "investor.gov",
    "federalreserve.gov",
    "bls.gov",
    "bea.gov",
    "finance.yahoo.com",
    "nasdaq.com",
    "businesswire.com",
    "prnewswire.com",
    "globenewswire.com",
)

# EDGAR form types worth surfacing to retail investors.
MATERIAL_FORMS: frozenset[str] = frozenset(
    {
        "8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A", "4",
        "SC 13D", "SC 13D/A", "SC 13G", "SC 13G/A",
        "SCHEDULE 13D", "SCHEDULE 13D/A", "SCHEDULE 13G", "SCHEDULE 13G/A",
        "6-K", "20-F", "DEF 14A",
    }
)  # fmt: skip

# ETF proxies used for the market overview when futures data isn't licensed.
INDEX_PROXIES: dict[str, str] = {
    "SPY": "S&P 500 (SPY)",
    "QQQ": "Nasdaq-100 (QQQ)",
    "DIA": "Dow Jones Industrial Average (DIA)",
    "IWM": "Russell 2000 (IWM)",
}

Effort = Literal["low", "medium", "high", "xhigh", "max"]
PersonalizationMode = Literal["format_only", "goal_aware"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../../.env"), extra="ignore")

    database_url: str | None = None
    app_base_url: str = "http://localhost:3000"

    # docs/CONTRACTS.md#personalization-mode: stay impersonal until counsel approves goal framing.
    personalization_mode: PersonalizationMode = "format_only"
    sms_enabled: bool = False

    anthropic_api_key: SecretStr | None = None
    model_ticker_analyst: str = DEFAULT_MODEL
    model_macro: str = DEFAULT_MODEL
    model_composer: str = DEFAULT_MODEL
    model_reviewer: str = DEFAULT_MODEL

    effort_research: Effort = "medium"
    effort_structure: Effort = "low"
    effort_composer: Effort = "medium"
    effort_reviewer: Effort = "medium"

    max_tokens_research: int = 32000
    max_tokens_structure: int = 16000
    max_tokens_composer: int = 16000
    max_tokens_reviewer: int = 8000
    max_tokens_ceiling: int = 64000

    analyst_web_search_max_uses: int = 5
    macro_web_search_max_uses: int = 8
    analyst_concurrency: int = Field(default=6, ge=1)
    collector_concurrency: int = Field(default=8, ge=1)
    llm_sync_concurrency: int = Field(default=4, ge=1)
    max_pause_continuations: int = 5

    batch_poll_initial_seconds: float = 15.0
    batch_poll_max_seconds: float = 120.0

    # docs/CONTRACTS.md#pipeline-schedule: hard stage deadlines, America/New_York wall clock on the run date.
    pipeline_enabled: bool = True
    deadline_collect_et: time = time(4, 45)
    deadline_analyze_et: time = time(5, 45)
    deadline_compose_et: time = time(6, 15)
    deadline_review_et: time = time(6, 50)
    # Batches stop being polled, and analysts stop being dispatched, this long before the deadline.
    batch_fallback_margin_minutes: float = 10.0

    # "stub" is a no-network test seam (research/collect/stub_provider.py); refused in Cloud Run.
    market_data_provider: Literal["finnhub", "stub"] = "finnhub"
    # Quiet-ticker shortcut: skip the model when nothing happened and |move| is below this.
    quiet_move_pct: float = 1.0
    quiet_event_window_days: int = 7
    max_news_per_symbol: int = 8

    finnhub_api_key: SecretStr | None = None
    sec_user_agent: str = "InvestingBrief/0.1 you@example.com"
    sec_min_interval_seconds: float = 0.11  # SEC fair-access limit is 10 req/s
    finnhub_min_interval_seconds: float = 1.05  # free tier: 60 calls/min
    http_timeout_seconds: float = 15.0
    http_attempts: int = 4

    resend_api_key: SecretStr | None = None
    email_from: str = "Investing Brief <brief@yourdomain.com>"
    email_reply_to: str = "reply@inbound.yourdomain.com"
    email_physical_address: str = "123 Example St, City, ST 00000"
    twilio_account_sid: str | None = None
    twilio_auth_token: SecretStr | None = None
    twilio_from_number: str | None = None
    unsubscribe_signing_secret: SecretStr | None = None

    delivery_max_attempts: int = 3

    # Test seams for the CI integration job (Story 3.7). All refuse to activate when CLOUD_RUN_EXECUTION is set.
    research_fake_llm: bool = False  # research/testing/fake_llm.py instead of Claude
    research_fake_senders: bool = False  # record sends in memory instead of Resend/Twilio
    sec_fixtures_dir: Path | None = None  # read EDGAR JSON from this folder instead of sec.gov

    @property
    def reputable_domains(self) -> tuple[str, ...]:
        return REPUTABLE_DOMAINS


@lru_cache
def get_settings() -> Settings:
    return Settings()
