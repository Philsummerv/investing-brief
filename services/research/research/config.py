"""Environment-driven settings. Every model ID, domain list and concurrency knob lives here."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import time
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger(__name__)

# Story 3.12: how the stage times must relate (earlier, op, later). A leftover old DEADLINE_*_ET / BATCH_CUTOFF_*_ET
# value in the environment can silently break this (for example an old 05:15 sector deadline at the new 05:15 analyst
# cutoff); Settings logs a WARNING then, it never refuses to start. Macro runs alongside the sector step, so its
# deadline sits next to the sector deadline: after the analyze start and before the analysts' batch cutoff.
SCHEDULE_ORDER: tuple[tuple[str, str, str], ...] = (
    ("collect_start_et", "<", "deadline_collect_et"),
    ("deadline_collect_et", "<=", "analyze_start_et"),
    ("analyze_start_et", "<", "batch_cutoff_sector_et"),
    ("batch_cutoff_sector_et", "<", "deadline_sector_et"),
    ("deadline_sector_et", "<", "batch_cutoff_analyze_et"),
    ("analyze_start_et", "<", "deadline_macro_et"),
    ("deadline_macro_et", "<", "batch_cutoff_analyze_et"),
    ("batch_cutoff_analyze_et", "<", "deadline_analyze_et"),
)

# Founder-testing default (2026-09-29): Sonnet 5 costs 60% less than Opus 5. Switch back to claude-opus-5
# (or set MODEL_* per agent) before inviting other users.
DEFAULT_MODEL = "claude-sonnet-5"
# Founder decision (2026-10-04): research and the compliance reviewer stay on Sonnet; the per-user brief writing
# (composer and the reviewer's rewrite, both MODEL_COMPOSER) uses Haiku 4.5 to cut the per-user cost.
DEFAULT_COMPOSER_MODEL = "claude-haiku-4-5"


@dataclass(frozen=True)
class ModelPrice:
    """USD per million tokens. `cache_write` is the 5-minute TTL rate (1.25x input), the only TTL we use."""

    input: Decimal
    output: Decimal
    cache_read: Decimal
    cache_write: Decimal


def _price(input_: str, output: str, cache_read: str) -> ModelPrice:
    inp = Decimal(input_)
    return ModelPrice(inp, Decimal(output), Decimal(cache_read), inp * Decimal("1.25"))


# docs/CONTRACTS.md#llm-usage: the ONE research-side price table (research/ops/usage.py reads it).
# Anthropic list prices, first-party API, checked 2026-09-30: cache reads are 0.1x input (0.05x on Opus 5.5),
# 5-minute cache writes 1.25x input. Batch requests are billed at 50% of every token rate. Web search is
# $10 per 1,000 searches and is not discounted for batch. Update this table when prices change.
# Models not listed here are costed at the most expensive listed rate (with a WARNING); see UNKNOWN_MODEL_PRICE.
MODEL_PRICES: dict[str, ModelPrice] = {
    "claude-opus-5": _price("5.00", "25.00", "0.50"),
    "claude-opus-5-5": _price("4.00", "20.00", "0.20"),
    "claude-sonnet-5": _price("2.00", "10.00", "0.20"),
    "claude-haiku-4-5": _price("1.00", "5.00", "0.10"),
    # Possible targets of the server-side refusal fallback (`fallbacks="default"`).
    "claude-opus-4-8": _price("5.00", "25.00", "0.50"),
    "claude-sonnet-4-6": _price("3.00", "15.00", "0.30"),
}
UNKNOWN_MODEL_PRICE: ModelPrice = max(MODEL_PRICES.values(), key=lambda p: (p.output, p.input))
WEB_SEARCH_USD_PER_1K = Decimal("10.00")
BATCH_DISCOUNT = Decimal("0.5")

# Server-side refusal fallback: `fallbacks="default"` requires exactly this beta header.
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models documented to accept `fallbacks="default"`. Others get no fallback; refusals are still handled.
FALLBACK_MODELS = frozenset({"claude-opus-5", "claude-opus-5-5", "claude-fable-5", "claude-fable-5-1"})

WEB_SEARCH_TOOL_TYPE = "web_search_20260209"


@dataclass(frozen=True)
class ModelCapabilities:
    """Request features that differ by model. Defaults are the Sonnet 5 / Opus 5 behaviour."""

    adaptive_thinking: bool = True  # sends thinking={"type": "adaptive"}; otherwise no thinking at all
    effort: bool = True  # sends output_config.effort


# Claude API docs, checked 2026-10-04. Haiku 4.5 has no adaptive thinking (only budget_tokens, which the composer
# doesn't need) and rejects `effort`; it does support structured outputs and Batches. It also lacks
# web_search_20260209, so don't point the web-search agents (MODEL_TICKER_ANALYST, MODEL_MACRO) at it.
# Unlisted models get the defaults.
MODEL_CAPABILITIES: dict[str, ModelCapabilities] = {
    "claude-haiku-4-5": ModelCapabilities(adaptive_thinking=False, effort=False),
}


def model_capabilities(model: str) -> ModelCapabilities:
    """Matches dated snapshots too (claude-haiku-4-5-20251001)."""
    for name, caps in MODEL_CAPABILITIES.items():
        if model == name or model.startswith(f"{name}-"):
            return caps
    return ModelCapabilities()


# Citation allow-list (digest_utils.clean_sources, reviewer): collected URLs from these sites are valid sources.
SOURCE_DOMAINS: tuple[str, ...] = (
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
    # Added 2026-10-04 (founder) to make up for the crawler-blocked wires above. If one of these starts blocking
    # Anthropic's crawler, the web_search retry drops it and logs a WARNING; prune it here when that happens.
    "axios.com",
    "fortune.com",
    "morningstar.com",
    "investing.com",
    "benzinga.com",
    "techcrunch.com",
    "fiercebiotech.com",
)
REPUTABLE_DOMAINS = SOURCE_DOMAINS
# Sites that block Anthropic's crawler. web_search rejects the whole request (400 "domains are not accessible to
# our user agent") if `allowed_domains` lists one, so they are citations only, never search targets.
CRAWLER_BLOCKED_DOMAINS: frozenset[str] = frozenset(
    {"apnews.com", "barrons.com", "ft.com", "marketwatch.com", "reuters.com", "wsj.com"}
)
# The web_search tool's `allowed_domains`.
SEARCH_DOMAINS: tuple[str, ...] = tuple(d for d in SOURCE_DOMAINS if d not in CRAWLER_BLOCKED_DOMAINS)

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
ResearchCostMode = Literal["lean", "full"]
# Founder decision F30: features built before go-live behind `<name>_enabled` / `<name>_founder_preview` switches.
GatedFeature = Literal["filing_changes", "themes"]

# Story 3.12: web searches per research call in each RESEARCH_COST_MODE. "full" is the behaviour before 2026-10-08.
# Lean halves macro and sector (rounded up) and cuts the analysts to 2, since they also get free news and filings.
WEB_SEARCH_MAX_USES: dict[str, dict[str, int]] = {
    "full": {"analyst": 5, "macro": 8, "sector": 3},
    "lean": {"analyst": 2, "macro": 4, "sector": 2},
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../../.env"), extra="ignore")

    database_url: str | None = None
    app_base_url: str = "http://localhost:3000"

    # docs/CONTRACTS.md#personalization-mode: stay impersonal until counsel approves goal framing.
    personalization_mode: PersonalizationMode = "format_only"
    sms_enabled: bool = False
    # PRD FR44 as changed by the founder (2026-10-01): while false, Market commentary is not collected or analyzed
    # (no LLM tokens), digests and briefs carry an empty commentary list, and every reader sees "This part of the
    # brief is coming soon." Turn on only after the signed counsel item (Story 6.4 AC5).
    commentary_section_enabled: bool = False

    anthropic_api_key: SecretStr | None = None
    # Workload Identity (Cloud Run): non-secret IDs from the Claude Console. Ignored when ANTHROPIC_API_KEY is set.
    anthropic_federation_rule_id: str | None = None
    anthropic_organization_id: str | None = None
    anthropic_service_account_id: str | None = None
    anthropic_workspace_id: str | None = None
    model_ticker_analyst: str = DEFAULT_MODEL
    model_macro: str = DEFAULT_MODEL
    model_composer: str = DEFAULT_COMPOSER_MODEL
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

    # Founder request 2026-10-08 (Story 3.12): "lean" while testing, "full" for quality later. Lean uses fewer web
    # searches (WEB_SEARCH_MAX_USES) and tells the analyst to rely on the collected news and filings first. Each
    # *_WEB_SEARCH_MAX_USES, when set, overrides the mode for that agent.
    research_cost_mode: ResearchCostMode = "lean"
    analyst_web_search_max_uses: int | None = Field(default=None, ge=1)
    macro_web_search_max_uses: int | None = Field(default=None, ge=1)
    analyst_concurrency: int = Field(default=6, ge=1)
    collector_concurrency: int = Field(default=8, ge=1)
    # Synchronous calls in flight at once (also the batch fallback). 8 lets the fallback for ~30 stocks finish
    # inside the analyze window (2026-10-05).
    llm_sync_concurrency: int = Field(default=8, ge=1)
    max_pause_continuations: int = 5

    batch_poll_initial_seconds: float = 15.0
    batch_poll_max_seconds: float = 120.0

    # docs/CONTRACTS.md#pipeline-schedule: hard stage deadlines, America/New_York wall clock on the run date.
    pipeline_enabled: bool = True
    # Job start times (Story 3.12). infra/deploy.sh builds the weekday Cloud Scheduler crons from these, and the
    # collection window ("since the last run") starts at COLLECT_START_ET on the previous trading day. Moved an hour
    # earlier on 2026-10-08 so the half-price batches get 40+ minutes each; 07:00 delivery is unchanged.
    collect_start_et: time = time(3, 30)
    analyze_start_et: time = time(3, 45)
    compose_start_et: time = time(5, 45)
    deadline_collect_et: time = time(3, 45)
    deadline_analyze_et: time = time(5, 45)
    # Soft deadlines inside the analyze window (QA S1): past them, macro uses its index-quote fallback and the shared
    # sector step stops. No dispatch margin applies to these two. Macro runs alongside the sector step (both from
    # ANALYZE_START_ET), with the same 50-minute window.
    deadline_macro_et: time = time(4, 35)
    deadline_sector_et: time = time(4, 35)
    # Macro is one synchronous call pair a day. One attempt is cut off after this long and retried once if at
    # least `macro_min_retry_minutes` remain before its deadline (a normal run takes about 8 minutes).
    macro_attempt_timeout_minutes: float = 15.0
    macro_min_retry_minutes: float = 6.0
    deadline_compose_et: time = time(6, 15)
    deadline_review_et: time = time(6, 50)
    # Story 4.15 (founder request 2026-10-21): a brief the safety check keeps objecting to is fixed part by part and
    # sent, not held. Every round is a full review (nothing is sent unreviewed); REVIEW_MAX_ROUNDS caps them. The one
    # rewrite (MODEL_COMPOSER, the cheap model) re-words flagged holding items when REVIEW_ITEM_REWRITE_ENABLED is on;
    # otherwise they are dropped. A brief that lost items is still sent only while it is "worth sending": at least
    # REVIEW_MIN_ITEMS_TO_SEND news items left, or one rated REVIEW_MIN_IMPORTANCE_TO_SEND or higher.
    review_max_rounds: int = Field(default=4, ge=1, le=6)
    review_item_rewrite_enabled: bool = True
    review_min_items_to_send: int = Field(default=2, ge=1)  # QA L1: a brief with no items left is never sent
    review_min_importance_to_send: int = Field(default=4, ge=1, le=5)
    # Batches stop being polled, and analysts stop being dispatched, this long before the deadline.
    batch_fallback_margin_minutes: float = 10.0
    # Founder decision 2026-10-05, hybrid: in a scheduled run the sector and analyst calls go to the Batches API
    # first (50% off); whatever isn't back by the cutoff runs synchronously. False: every call is synchronous
    # (sector, analysts, compose and review). Macro is always synchronous.
    research_batch_enabled: bool = True
    # Research batches are waited for until these times; structuring batches until their stage deadline -
    # BATCH_FALLBACK_MARGIN_MINUTES. Sized so the sync fallback for ~5 users / ~30 stocks still finishes in time.
    # Story 3.12: the sector batch gets 40 minutes (03:45-04:25) and the analyst batch at least 40 (from 04:35 at the
    # latest to 05:15); the old 20 and ~15 minutes were often too short, and late calls ran at full price.
    batch_cutoff_sector_et: time = time(4, 25)
    batch_cutoff_analyze_et: time = time(5, 15)
    batch_gather_seconds: float = 2.0
    # QA S1: don't submit a batch with less than this long to wait for it (it would mostly be cancelled, then run
    # sync anyway); a stage that starts that late runs sync from the start. A cancelled batch is drained for at
    # most BATCH_CANCEL_DRAIN_SECONDS before the sync fallback.
    batch_min_wait_minutes: float = 8.0
    batch_cancel_drain_seconds: float = 45.0
    # Story 3.13: items that succeeded in a batch we stopped reading (cancelled before it ended, or its results
    # failed to download) are billed even though they re-ran sync. At the end of the run the job waits up to this
    # long for each such batch to end and writes their llm_usage rows. 0 skips the wait (rows are then missing).
    batch_settle_max_seconds: float = Field(default=600.0, ge=0)
    # In a scheduled run the settling also stops this long after the job's last stage deadline, so it stays inside
    # the Cloud Run --task-timeout (infra/deploy.sh: 5 minutes past the last deadline for analyze and compose).
    batch_settle_grace_minutes: float = Field(default=2.0, ge=0)
    # With batching, analysts wait on the batch rather than on the API, so more of them are dispatched at once and
    # share one batch. The budget gate then sees only spend recorded before dispatch.
    analyst_batch_concurrency: int = Field(default=50, ge=1)

    # "stub" is a no-network test seam (research/collect/stub_provider.py); refused in Cloud Run.
    market_data_provider: Literal["finnhub", "stub"] = "finnhub"
    # Quiet-ticker shortcut: skip the model when nothing happened and |move| is below this.
    quiet_move_pct: float = 1.0
    quiet_event_window_days: int = 7
    # Story 3.12: the analyst sees what was already reported for its ticker in the last REPEAT_LOOKBACK_DAYS calendar
    # days, code drops repeats, and a ticker whose collected news and filings were all cited already is quiet.
    repeat_filter_enabled: bool = True
    repeat_lookback_days: int = Field(default=7, ge=1, le=30)
    max_news_per_symbol: int = 8
    # PRD v0.5 (Story 3.9): provider commentary items kept per symbol, and web searches per shared sector call.
    max_commentary_per_symbol: int = 5
    sector_web_search_max_uses: int | None = Field(default=None, ge=1)
    # Founder decision 2026-10-02: only shared sector items rated at least this important (1-5, significance to the
    # industry) wake a quiet ticker. Lower-rated items still reach tickers that are researched anyway.
    sector_wake_min_importance: int = Field(default=3, ge=1, le=5)
    # PRD F27 / Story 3.11: 50- and 200-day averages, 14-day RSI and volume vs the 10-day average need daily candles.
    # Finnhub's daily candles are not on the free plan, so this stays false until a plan that has them.
    technicals_enabled: bool = False

    # Founder decision F30 (2026-10-09): the E8-E11 features are built before go-live, each behind a switch that is off
    # by default. `<feature>_enabled` turns one on for everyone (only after go-live, Story 6.7, and the counsel items
    # it names); `<feature>_founder_preview` turns it on only for readers whose email is in ADMIN_EMAILS.
    # Story 8.2 (what changed in filings, docs/CONTRACTS.md#filing-changes). While both are false nothing is fetched,
    # no model call is made, and no brief changes.
    filing_changes_enabled: bool = False
    filing_changes_founder_preview: bool = False
    # The filing-changes call: one per new 10-K or 10-Q of a held stock, shared by every holder.
    model_filing_changes: str = DEFAULT_MODEL
    # New 10-K/10-Q filings collected in the last this-many days are picked up if a run missed them.
    filing_changes_lookback_days: int = Field(default=5, ge=1, le=14)
    # Story 11.1 (connect-the-dots themes, docs/CONTRACTS.md#themes), founder decision F30 (2026-10-09): off by default.
    # `themes_enabled` turns them on for everyone (only after go-live, Story 6.7); `themes_founder_preview` turns them on
    # only for readers whose email is in ADMIN_EMAILS. While both are false, briefs are exactly as before.
    themes_enabled: bool = False
    themes_founder_preview: bool = False
    # Comma-separated, any case (the same list as the web app's /admin check). The founder preview uses it.
    admin_emails: str = ""

    finnhub_api_key: SecretStr | None = None
    sec_user_agent: str = "InvestingBrief/0.1 you@example.com"
    sec_min_interval_seconds: float = 0.11  # SEC fair-access limit is 10 req/s
    finnhub_min_interval_seconds: float = 1.05  # free tier: 60 calls/min
    http_timeout_seconds: float = 15.0
    http_attempts: int = 4

    resend_api_key: SecretStr | None = None
    # Brief emails are one-way (PRD F8): a no-reply sender and no Reply-To header.
    # PRD F28: the sender on the verified Resend domain investingbrief.ai. Brief emails stay one-way (F8): no Reply-To.
    email_from: str = "investingbrief.ai <brief@investingbrief.ai>"
    email_physical_address: str = "123 Example St, City, ST 00000"
    twilio_account_sid: str | None = None
    twilio_auth_token: SecretStr | None = None
    twilio_from_number: str | None = None
    unsubscribe_signing_secret: SecretStr | None = None
    # Signs first-party /r/ links in brief emails (docs/CONTRACTS.md#engagement).
    link_signing_secret: SecretStr | None = None
    # QA B1 / founder decision 2026-10-02: email links go straight to the site until click tracking (Story 4.6)
    # exists. Links become signed /r/ links only when this is true AND LINK_SIGNING_SECRET is set.
    link_tracking_enabled: bool = False

    delivery_max_attempts: int = 3

    # docs/CONTRACTS.md#llm-usage (D4/D5): every Claude call counts; only the ticker analyst degrades.
    llm_daily_budget_usd: float = Field(default=10.0, gt=0)
    # Founder alerts (ops_alerts, docs/CONTRACTS.md#pipeline-runs). Empty: alerts are logged only.
    admin_alert_email: str = ""

    # Test seams for the CI integration job (Story 3.7). All refuse to activate when CLOUD_RUN_EXECUTION is set.
    research_fake_llm: bool = False  # research/testing/fake_llm.py instead of Claude
    research_fake_senders: bool = False  # record sends in memory instead of Resend/Twilio
    sec_fixtures_dir: Path | None = None  # read EDGAR JSON from this folder instead of sec.gov

    def schedule_problems(self) -> list[str]:
        """Pairs of stage times out of SCHEDULE_ORDER, e.g. "DEADLINE_SECTOR_ET 05:15 must be before
        BATCH_CUTOFF_ANALYZE_ET 05:15". Empty when the schedule is in order."""
        problems = []
        for name, op, next_name in SCHEDULE_ORDER:
            a, b = getattr(self, name), getattr(self, next_name)
            if (a >= b) if op == "<" else (a > b):
                relation = "before" if op == "<" else "at or before"
                problems.append(f"{name.upper()} {a:%H:%M} must be {relation} {next_name.upper()} {b:%H:%M}")
        return problems

    @model_validator(mode="after")
    def _warn_on_schedule_order(self) -> Settings:
        for problem in self.schedule_problems():
            log.warning(
                "schedule out of order: %s. A leftover old time in the environment? See "
                "docs/runbooks/pause-resume-shutdown.md (research cost section).",
                problem,
            )
        return self

    def _search_uses(self, agent: str, override: int | None) -> int:
        return override if override is not None else WEB_SEARCH_MAX_USES[self.research_cost_mode][agent]

    @property
    def analyst_search_uses(self) -> int:
        return self._search_uses("analyst", self.analyst_web_search_max_uses)

    @property
    def macro_search_uses(self) -> int:
        return self._search_uses("macro", self.macro_web_search_max_uses)

    @property
    def sector_search_uses(self) -> int:
        return self._search_uses("sector", self.sector_web_search_max_uses)

    @property
    def admin_email_set(self) -> frozenset[str]:
        return frozenset(e.strip().lower() for e in self.admin_emails.split(",") if e.strip())

    def feature_active(self, feature: GatedFeature) -> bool:
        """True when a gated feature (F30) is on for anyone: everyone, or the founder preview."""
        return bool(getattr(self, f"{feature}_enabled") or getattr(self, f"{feature}_founder_preview"))

    def feature_visible_to(self, feature: GatedFeature, email: str | None) -> bool:
        """F30: on for everyone with `<feature>_enabled`; with only `<feature>_founder_preview`, on for readers whose
        email is in ADMIN_EMAILS. Off for everyone else."""
        if getattr(self, f"{feature}_enabled"):
            return True
        return bool(
            getattr(self, f"{feature}_founder_preview")
            and email
            and email.strip().lower() in self.admin_email_set
        )

    @property
    def search_domains(self) -> tuple[str, ...]:
        return SEARCH_DOMAINS

    @property
    def source_domains(self) -> tuple[str, ...]:
        return SOURCE_DOMAINS

    @property
    def reputable_domains(self) -> tuple[str, ...]:
        return SOURCE_DOMAINS


@lru_cache
def get_settings() -> Settings:
    return Settings()
