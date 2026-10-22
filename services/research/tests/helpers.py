"""Shared test builders and a fake Claude client (tests never call the real API)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Any

from research.agents.claude_client import LLMError, LLMRequest, LLMResult
from research.config import Settings
from research.db import InMemoryStorage
from research.deliver.email import DeliveryError
from research.models import (
    Brief,
    BriefItem,
    Development,
    LearningNote,
    MarketDigest,
    MarketSection,
    Profile,
    Quote,
    RawTickerData,
    Source,
    TickerDigest,
    UpcomingEvent,
)

FIXTURES = Path(__file__).parent / "fixtures"
RUN_DATE = date(2026, 9, 16)
USER_ID = "00000000-0000-0000-0000-000000000001"
REUTERS_URL = "https://www.reuters.com/technology/apple-shares-rise-2026-09-15/"
MARKET_URL = "https://apnews.com/article/stocks-markets-2026-09-16"

Handler = Callable[[LLMRequest, str], Any]


def load_fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "app_base_url": "https://app.example.com",
        "unsubscribe_signing_secret": "test-secret",
        "finnhub_api_key": "test-key",
        "sec_user_agent": "InvestingBriefTests/0.1 tests@example.com",
        "sec_min_interval_seconds": 0.0,
        "finnhub_min_interval_seconds": 0.0,
        "http_attempts": 2,
        "email_physical_address": "123 Example St, Springfield, IL 62701",
        "resend_api_key": "re_test",
        "twilio_account_sid": "AC123",
        "twilio_auth_token": "tok",
        "twilio_from_number": "+15005550006",
        "batch_poll_initial_seconds": 0.0,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


class FakeLLM:
    """Routes each request to `handler(req, tag)`. Return a dict/list (JSON), str (text), LLMResult, or LLMError."""

    def __init__(self, handler: Handler) -> None:
        self.handler = handler
        self.calls: list[tuple[str, LLMRequest]] = []
        self.batches: list[tuple[str, list[str]]] = []
        self.deadlines: dict[str, datetime | None] = {}
        self.direct_deadlines: dict[str, datetime | None] = {}  # complete() calls, by full tag
        self.wait_untils: list[datetime | None] = []

    async def complete(self, req: LLMRequest, *, tag: str, deadline: datetime | None = None) -> LLMResult:
        self.calls.append((tag, req))
        self.direct_deadlines[tag] = deadline
        out = self.handler(req, tag)
        if isinstance(out, LLMError):
            raise out
        if isinstance(out, LLMResult):
            return out
        text = out if isinstance(out, str) else json.dumps(out)
        return LLMResult(
            text=text, stop_reason="end_turn", model="claude-opus-5", input_tokens=10, output_tokens=5
        )

    async def run_batch(
        self,
        reqs: dict[str, LLMRequest],
        *,
        tag: str,
        deadline: datetime | None = None,
        wait_until: datetime | None = None,
    ) -> dict[str, LLMResult | LLMError]:
        self.batches.append((tag, list(reqs)))
        self.deadlines[tag] = deadline
        self.wait_untils.append(wait_until)
        results: dict[str, LLMResult | LLMError] = {}
        for cid, req in reqs.items():
            try:
                results[cid] = await self.complete(req, tag=f"{tag}:{cid}")
            except LLMError as exc:
                results[cid] = exc
        return results

    def tags(self) -> list[str]:
        return [t for t, _ in self.calls]


def section_item(headline: str = "Buyback", importance: int | None = 3, **overrides: Any) -> dict[str, Any]:
    """A SectionItem as JSON (docs/CONTRACTS.md#ticker-digest)."""
    item: dict[str, Any] = {
        "headline": headline,
        "summary": "Board authorized more.",
        "why_it_matters": "Capital return.",
        "importance": importance,
        "category": "news",
        "link_to_company": "",
        "attribution": "",
        "published_at": None,
        "source_ids": [0],
    }
    item.update(overrides)
    return item


def analyst_output(
    symbol: str = "AAPL", *, url: str = REUTERS_URL, importance: int = 3, **sections: list[dict[str, Any]]
) -> dict[str, Any]:
    """The analyst's structured output (`AnalystOutput`): one company item unless sections are given."""
    return {
        "headline": f"{symbol} news",
        "price_context": "",
        "sections": {
            "company": [section_item(importance=importance)],
            "sector": [],
            "macro": [],
            "commentary": [],
        }
        | sections,
        "upcoming": [],
        "sources": [{"id": 0, "title": f"{symbol} story", "url": url, "publisher": "Reuters"}],
    }


def digest(symbol: str, materiality: int, url: str = REUTERS_URL) -> TickerDigest:
    if materiality == 0:
        return TickerDigest(
            symbol=symbol,
            headline="Quiet",
            materiality=0,
            price_context="",
            developments=[],
            upcoming=[],
            sources=[],
        )
    return TickerDigest(
        symbol=symbol,
        headline=f"{symbol} news",
        materiality=materiality,
        price_context="Up 2.3%.",
        developments=[
            Development(
                title=f"{symbol} development",
                what_happened="Something happened.",
                why_it_matters="It may matter.",
                category="news",
                source_ids=[0],
            )
        ],
        upcoming=[UpcomingEvent(date="2026-09-24", event="Earnings report after the close")],
        sources=[Source(id=0, title=f"{symbol} story", url=url, publisher="Reuters")],
    )


def market_digest() -> MarketDigest:
    return MarketDigest(
        headline="Stocks steady ahead of Fed",
        summary="Futures were little changed.",
        indices=[],
        calendar=[],
        themes=[],
        sources=[Source(id=0, title="Markets", url=MARKET_URL, publisher="AP")],
    )


def profile(**overrides: Any) -> Profile:
    data: dict[str, Any] = {
        "user_id": USER_ID,
        "display_name": "Pat Example",
        "email": "pat@example.com",
        "phone_e164": "+14155550123",
        "phone_verified": True,
        "timezone": "America/New_York",
        "delivery_channel": "both",
        "delivery_time": "07:00",
        "onboarding_done": True,
        "questionnaire": {"goals": ["income"], "experience": "beginner", "brief_length": "standard"},
    }
    data.update(overrides)
    return Profile.model_validate(data)


def good_brief(symbol: str = "AAPL", url: str = REUTERS_URL, **overrides: Any) -> Brief:
    data: dict[str, Any] = {
        "title": "Your brief for Wed, Sep 16",
        "intro": "Apple announced a buyback, which relates to your income goal.",
        "market": MarketSection(summary="Futures were little changed.", source_urls=[MARKET_URL]),
        "items": [
            BriefItem(
                symbol=symbol,
                headline="Apple expands buyback",
                body="Apple's board authorized more share repurchases.",
                relevance_to_goals="Buybacks are one way companies return cash, alongside dividends.",
                materiality=3,
                source_urls=[url],
            )
        ],
        "quiet_holdings": [],
        "upcoming": [],
        "learning_note": LearningNote(term="Buyback", explanation="A company purchasing its own shares."),
        "sms_text": "Apple expanded its buyback; markets steady ahead of the Fed.",
    }
    data.update(overrides)
    return Brief(**data)


def seeded_storage(prof: Profile | None = None) -> InMemoryStorage:
    """One user holding AAPL (news) and MSFT (quiet), with digests and a market digest for RUN_DATE."""
    prof = prof or profile()
    storage = InMemoryStorage.from_dict(
        {
            "profiles": [prof.model_dump(mode="json")],
            "securities": [
                {"symbol": "AAPL", "name": "Apple Inc.", "type": "stock"},
                {"symbol": "MSFT", "name": "Microsoft", "type": "stock"},
            ],
            "holdings": [
                {"user_id": prof.user_id, "symbol": "AAPL", "shares": 10},
                {"user_id": prof.user_id, "symbol": "MSFT", "shares": 5},
            ],
        }
    )
    for sym, price in (("AAPL", 200.0), ("MSFT", 400.0)):
        storage.upsert_raw_ticker_data(
            RUN_DATE,
            RawTickerData(symbol=sym, quote=Quote(price=price, prev_close=price, change_pct=0, as_of="")),
        )
    storage.upsert_ticker_digest(
        RUN_DATE, digest("AAPL", 3), model="claude-opus-5", input_tokens=1, output_tokens=1
    )
    storage.upsert_ticker_digest(
        RUN_DATE, digest("MSFT", 0), model=None, input_tokens=None, output_tokens=None
    )
    storage.upsert_market_digest(RUN_DATE, market_digest(), model="claude-opus-5")
    return storage


class FakeSenders:
    def __init__(self, fail: set[str] | None = None) -> None:
        self.fail = fail or set()
        self.sent: list[tuple[str, dict]] = []

    async def email(self, **kwargs) -> str:
        if "email" in self.fail:
            raise DeliveryError("resend HTTP 500")
        self.sent.append(("email", kwargs))
        return f"email-{len(self.sent)}"

    async def sms(self, **kwargs) -> str:
        if "sms" in self.fail:
            raise DeliveryError("twilio HTTP 400")
        self.sent.append(("sms", kwargs))
        return f"SM{len(self.sent)}"
