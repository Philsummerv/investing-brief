"""Pydantic models mirroring docs/CONTRACTS.md and the Supabase schema."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
)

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
    change: float | None = None  # dollar change from the previous close (Finnhub `d`); PRD F27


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


class FilingRef(_Lenient):
    """One EDGAR filing as Story 8.2 cites it (docs/CONTRACTS.md#filing-changes)."""

    form: str
    accession: str  # "0000320193-26-000077"
    filed_at: str  # YYYY-MM-DD
    report_date: str = ""  # period end, YYYY-MM-DD
    url: str  # the primary document on sec.gov


class Earnings(_Lenient):
    date: str
    eps_estimate: float | None = None
    time: Literal["bmo", "amc", "unknown"] = "unknown"


class Dividend(_Lenient):
    ex_date: str
    amount: float


class Industry(_Lenient):
    """SEC SIC industry code from EDGAR submissions (free; never licensed GICS)."""

    sic_code: str
    sic_description: str = ""


class Fundamentals(_Lenient):
    """Key figures from the MarketDataProvider. Copied into digests by code, never written by the model."""

    pe_ratio: float | None = None
    eps_ttm: float | None = None
    revenue_ttm: float | None = None
    market_cap: float | None = None
    # PRD F27 (2026-10-04). Every one nullable: a field the provider plan doesn't give is null, never invented.
    high_52w: float | None = None
    low_52w: float | None = None
    beta: float | None = None
    dividend_yield_pct: float | None = None  # indicated annual yield, percent; null for non-payers
    net_margin_pct: float | None = None  # TTM, percent
    revenue_growth_pct: float | None = None  # TTM vs the year before, percent
    eps_growth_pct: float | None = None  # TTM vs the year before, percent
    debt_to_equity: float | None = None  # total debt / total equity, a ratio
    forward_pe: float | None = None
    avg_volume_10d: float | None = None  # shares per day, last 10 sessions
    currency: str = "USD"
    as_of: str = ""
    source: str = ""
    url: str = ""


class Candle(_Lenient):
    """One daily bar from the provider (only fetched while TECHNICALS_ENABLED is true)."""

    date: str  # YYYY-MM-DD
    close: float
    volume: float | None = None


class Technicals(_Lenient):
    """PRD F27, Story 3.11: figures computed in code from daily price history (research/technicals.py). Plain facts,
    no interpretation; null when there isn't enough history or the plan has no daily candles."""

    sma_50: float | None = None
    sma_200: float | None = None
    rsi_14: float | None = None
    last_volume: float | None = None
    volume_vs_10d: float | None = None  # latest volume / average of the 10 sessions before it
    as_of: str = ""
    source: str = ""


class CommentaryItem(_Lenient):
    """Provider-supplied third-party commentary, for example an analyst rating change."""

    kind: Literal["analyst_rating", "commentary"] = "commentary"
    headline: str
    summary: str = ""
    source: str = ""
    url: str = ""
    published_at: str = ""


class RawTickerData(_Lenient):
    symbol: str
    name: str = ""
    type: str = "stock"
    quote: Quote | None = None
    news: list[NewsItem] = Field(default_factory=list)
    filings: list[Filing] = Field(default_factory=list)
    earnings: Earnings | None = None
    dividends: list[Dividend] = Field(default_factory=list)
    # PRD v0.5 (F9, FR12). Optional, so rows collected before v0.5 still parse.
    industry: Industry | None = None
    fundamentals: Fundamentals | None = None
    commentary: list[CommentaryItem] = Field(default_factory=list)
    technicals: Technicals | None = None  # PRD F27; only while TECHNICALS_ENABLED is true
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


DevelopmentCategory = Literal["earnings", "filing", "news", "analyst", "dividend", "macro", "other"]


class Development(BaseModel):
    """DEPRECATED (v0.5): derived by code from `TickerDigest.sections` for older readers."""

    title: str
    what_happened: str
    why_it_matters: str
    category: DevelopmentCategory
    source_ids: list[int]


class UpcomingEvent(BaseModel):
    date: str
    event: str


SectionCategory = Literal[
    "earnings", "filing", "news", "analyst", "dividend", "macro", "policy", "sector", "other"
]
SECTION_KEYS = ("company", "sector", "macro", "commentary")

EventDatePrecision = Literal["day", "month", "quarter"]
EventDateKind = Literal["announced", "occurred", "reported", "scheduled"]


class EventDate(BaseModel):
    """docs/CONTRACTS.md#ticker-digest EventDate (Story 4.13): when the company says the event happened or was
    announced, taken from the source text or a filing's date, never guessed. `value` is "2026-09-24" (day), "2026-09"
    (month), or "2026-Q3" (quarter). Code checks and normalizes it (`digest_utils.clean_event_date`)."""

    value: str = Field(description='"YYYY-MM-DD", "YYYY-MM", or "YYYY-Qn", matching `precision`')
    precision: EventDatePrecision
    kind: EventDateKind


class SectionItem(BaseModel):
    """docs/CONTRACTS.md#ticker-digest SectionItem. `importance` is LLM-assigned (1-5); null only in degraded
    digests (PRD D21). The 1-5 range is checked in code (`validate_sections`), not in the JSON schema."""

    headline: str
    summary: str
    why_it_matters: str = ""
    importance: int | None = Field(description="Significance to the company: 1 routine ... 5 major")
    category: SectionCategory
    link_to_company: str = Field(
        default="", description="Required in `macro`: why this relates to the company"
    )
    attribution: str = Field(default="", description="Required in `commentary`: the named source")
    published_at: str | None = None
    event_date: EventDate | None = None  # Story 4.13: from the source text only; checked by code
    source_ids: list[int]


class Sections(BaseModel):
    """Always these four keys, always in this order (docs/CONTRACTS.md#four-sections)."""

    company: list[SectionItem] = Field(default_factory=list)
    sector: list[SectionItem] = Field(default_factory=list)
    macro: list[SectionItem] = Field(default_factory=list)
    commentary: list[SectionItem] = Field(default_factory=list)

    def items(self) -> list[tuple[str, SectionItem]]:
        return [(key, item) for key in SECTION_KEYS for item in getattr(self, key)]


class AnalystOutput(BaseModel):
    """What the ticker analyst's structure call may write. Code owns `materiality`, `developments`, `industry`,
    and `fundamentals` (docs/CONTRACTS.md#four-sections)."""

    headline: str
    price_context: str
    sections: Sections
    upcoming: list[UpcomingEvent]
    sources: list[Source]


class TickerDigest(BaseModel):
    symbol: str
    headline: str
    materiality: int = Field(
        description="v0.5: the highest item importance across the four sections, 0 if none"
    )
    price_context: str
    developments: list[Development]
    upcoming: list[UpcomingEvent]
    sources: list[Source]
    # PRD v0.5 (F9). Defaults keep pre-v0.5 rows valid.
    sections: Sections = Field(default_factory=Sections)
    industry: Industry | None = None
    fundamentals: Fundamentals | None = None
    # PRD F27: copied by code from raw data, never model-written.
    quote: Quote | None = None
    technicals: Technicals | None = None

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


class SharedItem(BaseModel):
    """A cited macro/policy item (macro stage) or sector item (per SIC industry) that ticker analysts may attach to
    a holding with a stated link (docs/CONTRACTS.md#four-sections "Shared items")."""

    headline: str
    summary: str
    category: Literal["macro", "policy", "sector"]
    published_at: str | None = None
    event_date: EventDate | None = None  # Story 4.13: from the source text only; checked by code
    source_ids: list[int]
    # Sector items: significance to the industry, 1-5 (FR43 rubric). Decides whether the item wakes quiet tickers
    # (SECTOR_WAKE_MIN_IMPORTANCE). Optional, so macro items and older rows stay valid.
    importance: int | None = None


class MarketDigest(BaseModel):
    headline: str
    summary: str
    indices: list[IndexMove]
    calendar: list[CalendarEntry]
    themes: list[Theme]
    sources: list[Source]
    # PRD v0.5 (FR16, Story 3.5 AC4): shared macro and policy items for the ticker analysts.
    macro_items: list[SharedItem] = Field(default_factory=list)


class SectorDigest(BaseModel):
    """Shared sector and industry items for one SIC industry and day (Story 3.9, `sector_digests`)."""

    sic_code: str
    sic_description: str = ""
    items: list[SharedItem] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Filing changes (filing_changes.summary), Story 8.2, docs/CONTRACTS.md#filing-changes
# ---------------------------------------------------------------------------
FilingSectionKey = Literal["risk_factors", "legal_proceedings", "mdna"]
FilingChangeKind = Literal["added", "removed", "changed"]


class FilingChangeEntry(BaseModel):
    """What the filing-changes call may write for one change. Code checks every passage id and adds the citations."""

    section: FilingSectionKey
    kind: FilingChangeKind
    summary: str = Field(description="1-2 plain, descriptive sentences on what the company changed")
    passage_ids: list[int] = Field(
        description="The ids of the passages this change summarizes (at least one)"
    )


class FilingChangeOutput(BaseModel):
    """The structured output of the filing-changes call."""

    overview: str = Field(
        description="1-2 descriptive sentences on what changed overall, at most 300 characters"
    )
    importance: int = Field(description="Significance to the company, 1-5, by the importance rubric")
    changes: list[FilingChangeEntry]


class FilingCitation(BaseModel):
    filing: Literal["new", "prior"]
    section_title: str  # e.g. "Item 1A. Risk Factors" as found in that filing
    url: str


class FilingChange(BaseModel):
    section: FilingSectionKey
    kind: FilingChangeKind
    summary: str
    cites: list[FilingCitation]  # always the section in both filings


class FilingChangeSummary(BaseModel):
    """`filing_changes.summary`: one shared change summary per new 10-K or 10-Q, the same for every holder."""

    symbol: str
    form: str
    filing: FilingRef
    prior: FilingRef
    headline: str  # built by code from the counts, e.g. "New 10-Q: 2 risk factors added, 1 removed"
    overview: str
    importance: int
    changes: list[FilingChange]
    sections_compared: list[FilingSectionKey]
    # Found in both filings but left out because the layout changed too much to compare (QA S4).
    sections_restructured: list[FilingSectionKey] = Field(default_factory=list)
    # Paragraphs where only figures or dates changed; counted, never sent to the model or summarized.
    figures_only_updates: int = 0
    # True when the changed passages were cut to the size limit before the call.
    truncated: bool = False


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
    published_at: str | None = None  # the top item's publication time, copied by code (Story 4.12)
    event_date: EventDate | None = None  # the top item's event date, copied by code (Story 4.13)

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


EMAIL_TEASER_MAX = 400
Coverage = Literal["full", "quiet", "limited", "unavailable"]


class BriefSectionItem(BaseModel):
    """docs/CONTRACTS.md#brief BriefSectionItem: copied from the digest by code. The composer may re-word only
    `headline` and `summary`; importance, category, link, attribution, and sources never change."""

    headline: str
    summary: str
    importance: int | None
    category: str
    link_to_company: str = ""
    attribution: str = ""
    source_urls: list[str]
    published_at: str | None = None  # copied from the digest item by code, never model-written (Story 4.12)
    event_date: EventDate | None = None  # copied from the digest item by code (Story 4.13)
    # Story 8.2: set by code on a filing-change item; the web page links /briefs/filings/<id>. Left out of the dump
    # when null (QA L1), so briefs and prompts are unchanged while the feature is off.
    filing_change_id: str | None = None

    @model_serializer(mode="wrap")
    def _omit_null_filing_change_id(self, handler: Any) -> Any:
        data = handler(self)
        if isinstance(data, dict) and data.get("filing_change_id") is None:
            data.pop("filing_change_id", None)
        return data


class BriefHolding(BaseModel):
    symbol: str
    materiality: int = Field(description="Highest importance among the items this reader can see; 0 if none")
    coverage: Coverage
    fundamentals: Fundamentals | None = None
    # PRD F27: the last price and its move, and price-history figures, for the stock card's figures band.
    quote: Quote | None = None
    technicals: Technicals | None = None
    # Always the four keys in the fixed order company, sector, macro, commentary. While COMMENTARY_SECTION_ENABLED is
    # false, `commentary` is an empty list and the page shows "This part of the brief is coming soon." (founder,
    # 2026-10-01; docs/CONTRACTS.md#four-sections).
    sections: dict[str, list[BriefSectionItem]]


class BriefTheme(BaseModel):
    """Story 11.1 (docs/CONTRACTS.md#themes): one connect-the-dots line, built by code from a fixed template. No model
    writes or picks it."""

    text: str  # at most THEME_MAX_CHARS, e.g. "Today's story “...” mentions AAPL, NVDA and TSM"
    symbols: list[str]  # every holding it touches, alphabetical; the text's count is len(symbols)
    refs: list[str]  # the brief items it was built from, "SYMBOL.section.n"
    source_urls: list[str]  # the shared source(s) those items cite


class Brief(BaseModel):
    title: str
    intro: str
    market: MarketSection
    items: list[BriefItem]  # DEPRECATED (v0.5): derived by code from `holdings` (and notable watchlist names)
    quiet_holdings: list[str]  # DEPRECATED (v0.5): derived by code from `holdings`
    upcoming: list[BriefUpcoming]
    learning_note: LearningNote | None
    sms_text: str = Field(description=f"At most {SMS_TEXT_MAX} characters, no disclaimer")
    # PRD v0.5 (F8, F9). Defaults keep briefs stored before v0.5 valid.
    email_teaser: str = ""
    holdings: list[BriefHolding] = Field(default_factory=list)
    # Story 11.1: at most 2, only for readers the THEMES_* switches allow. Left out of the JSON when empty, so a brief
    # without themes is stored exactly as before.
    themes: list[BriefTheme] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def _omit_empty_themes(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data = handler(self)
        if not self.themes:
            data.pop("themes", None)
        return data


class ItemRewrite(BaseModel):
    ref: str = Field(description='Which item, as "<SYMBOL>.<section>.<index>", e.g. "AAPL.company.0"')
    headline: str
    summary: str
    # QA S3: the rewriter can also fix the wording of these two, with guardrails in code: `link_to_company` only on
    # macro and sector items and never empty; `attribution` only on commentary and it must still name the source.
    link_to_company: str | None = None
    attribution: str | None = None


class GoalNote(BaseModel):
    symbol: str
    text: str


class ComposerOutput(BaseModel):
    """What the composer (and the rewriter) may write. Everything else in a brief is built by code."""

    title: str
    intro: str
    market: MarketSection
    # Empty: code writes a teaser from the holdings with news.
    email_teaser: str = Field(
        default="", description=f"2-4 plain sentences, at most {EMAIL_TEASER_MAX} characters, no link"
    )
    sms_text: str = Field(description=f"At most {SMS_TEXT_MAX} characters, no disclaimer")
    learning_note: LearningNote | None
    item_rewrites: list[ItemRewrite] = Field(
        default_factory=list,
        description="Optional shorter or plainer wording for a holding item; leave empty to keep the digest text",
    )
    # goal_aware mode only (ignored in format_only): per-symbol relevance to the reader's stated goals.
    goal_notes: list[GoalNote] = Field(default_factory=list)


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
    # PRD v0.5 (FR20, FR43): four-section checks.
    "importance_framing",
    "macro_prediction",
    "commentary_endorsement",
    "missing_attribution",
    "missing_link",
    # PRD F27: trading-signal words around the price-history figures (NFR1).
    "signal_language",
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
