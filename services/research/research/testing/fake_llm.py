"""Deterministic stand-in for Claude (RESEARCH_FAKE_LLM=1). No network, no API key, no spend.

Answers each agent's request with canned output built from the request itself, so every stage writes
realistic rows: analyst digests fill all four sections (company, sector, macro, commentary) citing a Reuters
URL, the market digest cites an AP URL and has one shared macro item, each industry gets one shared sector
item, the composer features every candidate it is given with that candidate's own source URLs, and the
reviewer passes.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from typing import Any

from research.agents.claude_client import LLMError, LLMRequest, LLMResult

FAKE_MODEL = "fake-llm"


def fake_news_url(symbol: str) -> str:
    return f"https://www.reuters.com/markets/companies/{symbol.lower()}-fake-llm-story/"


FAKE_MARKET_URL = "https://apnews.com/article/fake-llm-markets-story"
FAKE_SECTOR_URL = "https://www.reuters.com/business/fake-llm-industry-story/"


def _tagged(text: str, tag: str) -> Any:
    match = re.search(rf"<{tag}>\n(.*?)\n</{tag}>", text, re.S)
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return None


class FakeLLM:
    """Implements the `LLMClient` protocol. `calls` records the tag of every request."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    async def complete(self, req: LLMRequest, *, tag: str, deadline: datetime | None = None) -> LLMResult:
        self.calls.append(tag)
        text, urls = self._answer(req, tag)
        return LLMResult(
            text=text if isinstance(text, str) else json.dumps(text),
            stop_reason="end_turn",
            model=FAKE_MODEL,
            input_tokens=len(req.user) // 4,
            output_tokens=50,
            source_urls=urls,
        )

    async def run_batch(
        self,
        reqs: dict[str, LLMRequest],
        *,
        tag: str,
        deadline: datetime | None = None,
        wait_until: datetime | None = None,
    ) -> dict[str, LLMResult | LLMError]:
        results: dict[str, LLMResult | LLMError] = {}
        for cid, req in reqs.items():
            try:
                results[cid] = await self.complete(req, tag=f"{tag}:{cid}")
            except LLMError as exc:
                results[cid] = exc
        return results

    def _answer(self, req: LLMRequest, tag: str) -> tuple[Any, list[str]]:
        from research.agents import composer, macro, reviewer, sector, ticker_analyst

        system = req.system
        if system == ticker_analyst.RESEARCH_SYSTEM:
            match = re.search(r"Security: ([A-Z0-9.\-]+)", req.user)
            symbol = match.group(1) if match else "UNKNOWN"
            return f"DEVELOPMENTS: {symbol} shares moved on company news. {fake_news_url(symbol)}", [
                fake_news_url(symbol)
            ]
        if system == ticker_analyst.STRUCTURE_SYSTEM:
            match = re.search(r"Symbol: ([A-Z0-9.\-]+)", req.user)
            symbol = match.group(1) if match else "UNKNOWN"
            run = re.search(r"Run date: (\d{4}-\d{2}-\d{2})", req.user)
            return self._ticker_digest(symbol, date.fromisoformat(run.group(1)) if run else None), []
        if system == macro.RESEARCH_SYSTEM:
            return f"HEADLINE: Stocks steady before the open. {FAKE_MARKET_URL}", [FAKE_MARKET_URL]
        if system == macro.STRUCTURE_SYSTEM:
            return {
                "headline": "Stocks steady before the open",
                "summary": "Index funds were little changed in early trading.",
                "calendar": [{"time": "08:30 ET", "event": "Retail sales"}],
                "themes": [],
                "sources": [{"id": 0, "title": "Markets today", "url": FAKE_MARKET_URL, "publisher": "AP"}],
                "macro_items": [
                    {
                        "headline": "Fed holds rates steady",
                        "summary": "The Federal Reserve left its policy rate unchanged.",
                        "category": "macro",
                        "published_at": None,
                        "source_ids": [0],
                    }
                ],
            }, []
        if system == sector.RESEARCH_SYSTEM:
            return f"Industry-wide supply update. {FAKE_SECTOR_URL}", [FAKE_SECTOR_URL]
        if system == sector.STRUCTURE_SYSTEM:
            return {
                "items": [
                    {
                        "headline": "Industry supply update",
                        "summary": "Suppliers reported steadier deliveries across the industry.",
                        "category": "sector",
                        "published_at": None,
                        "source_ids": [0],
                        "importance": 2,  # below SECTOR_WAKE_MIN_IMPORTANCE: quiet tickers stay quiet
                    }
                ],
                "sources": [
                    {"id": 0, "title": "Industry story", "url": FAKE_SECTOR_URL, "publisher": "Reuters"}
                ],
            }, []
        # Compose, and rewrite (whose system prompt extends the composer's).
        if system.startswith(
            (composer.composer_system("format_only"), composer.composer_system("goal_aware"))
        ):
            return self._brief(req.user), []
        if system in (reviewer.reviewer_system("format_only"), reviewer.reviewer_system("goal_aware")):
            return {"passed": True, "violations": [], "summary": "Fake review: no issues."}, []
        raise LLMError(f"fake LLM has no canned answer for {tag}")

    @staticmethod
    def _ticker_digest(symbol: str, run_date: date | None = None) -> dict[str, Any]:
        """An `AnalystOutput`: one item per section; the company item (importance 3) sets materiality 3 and says it
        was announced the day before the run (Story 4.13)."""

        def item(headline: str, importance: int, category: str, **extra: str) -> dict[str, Any]:
            return {
                "headline": headline,
                "summary": "The company published an update." if category == "news" else f"{headline}.",
                "why_it_matters": "Updates like this can change how investors view the business.",
                "importance": importance,
                "category": category,
                "link_to_company": extra.get("link", ""),
                "attribution": extra.get("attribution", ""),
                "published_at": None,
                "source_ids": [0],
            }

        company = item(f"{symbol} company update", 3, "news")
        if run_date is not None:
            announced = (run_date - timedelta(days=1)).isoformat()
            company["event_date"] = {"value": announced, "precision": "day", "kind": "announced"}
        return {
            "headline": f"{symbol} shares moved on company news",
            "price_context": "",
            "sections": {
                "company": [company],
                "sector": [
                    item("Industry supply update", 2, "sector", link="The company buys from these suppliers.")
                ],
                "macro": [
                    item("Fed holds rates steady", 1, "macro", link="The company borrows at floating rates.")
                ],
                "commentary": [
                    item(f"Reuters summarizes views on {symbol}", 2, "analyst", attribution="Reuters")
                ],
            },
            "upcoming": [],
            "sources": [
                {"id": 0, "title": f"{symbol} story", "url": fake_news_url(symbol), "publisher": "Reuters"}
            ],
        }

    @staticmethod
    def _brief(user: str) -> dict[str, Any]:
        """A `ComposerOutput`: framing text plus a teaser naming the featured symbols; no item re-wording."""
        featured = _tagged(user, "featured_developments") or []
        market = _tagged(user, "market_digest") or {}
        symbols = [entry["symbol"] for entry in featured]
        teaser = (
            f"Something new today for {', '.join(symbols)}. Read the full brief for the details."
            if symbols
            else "No new company news today."
        )
        return {
            "title": "ignored",
            "intro": "Here is what happened in today's company news.",
            "market": {
                "summary": market.get("summary") or "A market overview is not available this morning.",
                "source_urls": [s["url"] for s in market.get("sources", [])],
            },
            "email_teaser": teaser,
            "sms_text": "Company news this morning; the market was steady.",
            "learning_note": {"term": "Index fund", "explanation": "A fund that tracks a market index."},
            "item_rewrites": [],
        }
