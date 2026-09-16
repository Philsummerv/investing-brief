"""Pydantic models mirroring docs/CONTRACTS.md and the Supabase schema."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SMS_TEXT_MAX = 600


def _clamp_materiality(value: Any) -> int:
    try:
        return max(0, min(5, int(value)))
    except (TypeError, ValueError):
        return 0


class _Lenient(BaseModel):
    model_config = ConfigDict(extra="ignore")


# ---------------------------------------------------------------------------
# Questionnaire (profiles.questionnaire)
# ---------------------------------------------------------------------------
class SpecificTarget(_Lenient):
    description: str = ""
    year: int | None = None


class Questionnaire(_Lenient):
    version: int = 1
    # Goal/risk fields are collected only in goal_aware mode; every consumer must tolerate their absence.
    goals: list[Literal["growth", "income", "preservation", "specific_target"]] | None = None
    specific_target: SpecificTarget | None = None
    time_horizon: Literal["lt_3y", "3_10y", "gt_10y"] | None = None
    risk_answers: list[int] | None = None
    risk_score: int | None = None
    drawdown_reaction: Literal["sell_all", "sell_some", "hold", "buy_more"] | None = None
    experience: Literal["beginner", "intermediate", "advanced"] = "beginner"
    account_types: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    exclusions: str = ""
    brief_length: Literal["short", "standard"] = "standard"
    tone: Literal["plain", "detailed"] = "plain"
    chat_style: Literal["simple", "balanced", "technical"] = "balanced"
    chat_glossary: bool = True
    chat_focus: Literal["fundamentals", "macro", "dividends", "general"] = "general"


# ---------------------------------------------------------------------------
# Table rows
# ---------------------------------------------------------------------------
class Profile(_Lenient):
    user_id: str
    display_name: str | None = None
    email: str | None = None
    email_verified: bool = False
    phone_e164: str | None = None
    phone_verified: bool = False
    timezone: str = "America/New_York"
    delivery_channel: Literal["email", "sms", "both"] = "email"
    delivery_time: time = time(7, 0)
    weekend_recap: bool = False
    questionnaire: Questionnaire = Field(default_factory=Questionnaire)
    onboarding_done: bool = False
    sms_opted_out: bool = False
    email_unsubscribed: bool = False

    @field_validator("user_id", mode="before")
    @classmethod
    def _uuid_to_str(cls, v: Any) -> str:
        return str(v)

    @field_validator("questionnaire", mode="before")
    @classmethod
    def _empty_questionnaire(cls, v: Any) -> Any:
        return v or {}


class Security(_Lenient):
    symbol: str
    name: str
    type: Literal["stock", "etf", "mutual_fund", "adr", "reit", "other"] = "stock"
    exchange: str | None = None
    cik: str | None = None


class Holding(_Lenient):
    user_id: str
    symbol: str
    shares: float | None = None
    weight_pct: float | None = None
    account_type: str = "taxable"

    @field_validator("user_id", mode="before")
    @classmethod
    def _uuid_to_str(cls, v: Any) -> str:
        return str(v)


class WatchlistEntry(_Lenient):
    user_id: str
    symbol: str

    @field_validator("user_id", mode="before")
    @classmethod
    def _uuid_to_str(cls, v: Any) -> str:
        return str(v)


ReviewStatus = Literal["pending", "passed", "rewritten", "flagged"]
BriefStatus = Literal["draft", "ready", "delivered", "failed", "skipped"]


class BriefRecord(_Lenient):
    id: str
    user_id: str
    date: date
    title: str | None = None
    markdown: str | None = None
    html: str | None = None
    sms_text: str | None = None
    items: dict[str, Any] = Field(default_factory=dict)
    review_status: ReviewStatus = "pending"
    review_notes: dict[str, Any] | None = None
    status: BriefStatus = "draft"
    created_at: datetime | None = None

    @field_validator("id", "user_id", mode="before")
    @classmethod
    def _uuid_to_str(cls, v: Any) -> str:
        return str(v)

    @field_validator("items", mode="before")
    @classmethod
    def _items_default(cls, v: Any) -> Any:
        return v if isinstance(v, dict) else {}


class DeliveryRecord(_Lenient):
    id: str
    brief_id: str | None
    user_id: str
    channel: Literal["email", "sms"]
    provider_id: str | None = None
    status: Literal["sent", "failed", "bounced", "delivered"]
    error: str | None = None
    created_at: datetime | None = None

    @field_validator("id", "brief_id", "user_id", mode="before")
    @classmethod
    def _uuid_to_str(cls, v: Any) -> Any:
        return None if v is None else str(v)


# ---------------------------------------------------------------------------
# Raw ticker data (raw_ticker_data.data)
# ---------------------------------------------------------------------------
class Quote(_Lenient):
    price: float
    prev_close: float
    change_pct: float
    as_of: str


class NewsItem(_Lenient):
    headline: str
    summary: str = ""
    source: str = ""
    url: str = ""
    published_at: str = ""


class Filing(_Lenient):
    form: str
    filed_at: str
    description: str = ""
    url: str = ""


class Earnings(_Lenient):
    date: str
    eps_estimate: float | None = None
    time: Literal["bmo", "amc", "unknown"] = "unknown"


class Dividend(_Lenient):
    ex_date: str
    amount: float


class RawTickerData(_Lenient):
    symbol: str
    name: str = ""
    type: str = "stock"
    quote: Quote | None = None
    news: list[NewsItem] = Field(default_factory=list)
    filings: list[Filing] = Field(default_factory=list)
    earnings: Earnings | None = None
    dividends: list[Dividend] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Digests. These double as structured-output schemas, so they avoid dict-typed
# fields and numeric constraints (enforced here instead of in the JSON schema).
# ---------------------------------------------------------------------------
class Source(BaseModel):
    id: int
    title: str
    url: str
    publisher: str


class Development(BaseModel):
    title: str
    what_happened: str
    why_it_matters: str
    category: Literal["earnings", "filing", "news", "analyst", "dividend", "macro", "other"]
    source_ids: list[int]


class UpcomingEvent(BaseModel):
    date: str
    event: str


class TickerDigest(BaseModel):
    symbol: str
    headline: str
    materiality: int = Field(description="0 nothing notable ... 5 thesis-level event")
    price_context: str
    developments: list[Development]
    upcoming: list[UpcomingEvent]
    sources: list[Source]

    @field_validator("materiality", mode="before")
    @classmethod
    def _clamp(cls, v: Any) -> int:
        return _clamp_materiality(v)


class IndexMove(BaseModel):
    name: str
    change_pct: float


class CalendarEntry(BaseModel):
    time: str
    event: str


class Theme(BaseModel):
    title: str
    detail: str
    source_ids: list[int]


class MarketDigest(BaseModel):
    headline: str
    summary: str
    indices: list[IndexMove]
    calendar: list[CalendarEntry]
    themes: list[Theme]
    sources: list[Source]


# ---------------------------------------------------------------------------
# Brief (briefs.items)
# ---------------------------------------------------------------------------
class MarketSection(BaseModel):
    summary: str
    source_urls: list[str]


class BriefItem(BaseModel):
    symbol: str
    headline: str
    body: str
    relevance_to_goals: str
    materiality: int
    source_urls: list[str]

    @field_validator("materiality", mode="before")
    @classmethod
    def _clamp(cls, v: Any) -> int:
        return _clamp_materiality(v)


class BriefUpcoming(BaseModel):
    date: str
    symbol: str
    event: str


class LearningNote(BaseModel):
    term: str
    explanation: str


class Brief(BaseModel):
    title: str
    intro: str
    market: MarketSection
    items: list[BriefItem]
    quiet_holdings: list[str]
    upcoming: list[BriefUpcoming]
    learning_note: LearningNote | None
    sms_text: str = Field(description=f"At most {SMS_TEXT_MAX} characters, no disclaimer")


# ---------------------------------------------------------------------------
# Reviewer output
# ---------------------------------------------------------------------------
PolicyRule = Literal[
    "directive_language",
    "price_target",
    "allocation",
    "timing_call",
    "prediction_as_fact",
    "tax_or_legal_determination",
    "guarantee",
    "missing_source",
    "unverified_source",
    "sms_too_long",
    "other",
]


class Violation(BaseModel):
    rule: PolicyRule
    field: str = Field(description="Which part of the brief, e.g. items[0].body or sms_text")
    excerpt: str
    explanation: str


class ReviewResult(BaseModel):
    passed: bool
    violations: list[Violation]
    summary: str
