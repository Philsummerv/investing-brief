"""Deterministic stand-in for Claude (RESEARCH_FAKE_LLM=1). No network, no API key, no spend.

Answers each agent's request with canned output built from the request itself, so every stage writes
realistic rows: analyst digests cite a Reuters URL, the market digest cites an AP URL, the composer
features every candidate it is given with that candidate's own source URLs, and the reviewer passes.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any

from research.agents.claude_client import LLMError, LLMRequest, LLMResult

FAKE_MODEL = "fake-llm"


def fake_news_url(symbol: str) -> str:
    return f"https://www.reuters.com/markets/companies/{symbol.lower()}-fake-llm-story/"


FAKE_MARKET_URL = "https://apnews.com/article/fake-llm-markets-story"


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

    async def complete(self, req: LLMRequest, *, tag: str) -> LLMResult:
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
        self, reqs: dict[str, LLMRequest], *, tag: str, deadline: datetime | None = None
    ) -> dict[str, LLMResult | LLMError]:
        results: dict[str, LLMResult | LLMError] = {}
        for cid, req in reqs.items():
            try:
                results[cid] = await self.complete(req, tag=f"{tag}:{cid}")
            except LLMError as exc:
                results[cid] = exc
        return results

    def _answer(self, req: LLMRequest, tag: str) -> tuple[Any, list[str]]:
        from research.agents import composer, macro, reviewer, ticker_analyst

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
            return self._ticker_digest(symbol), []
        if system == macro.RESEARCH_SYSTEM:
            return f"HEADLINE: Stocks steady before the open. {FAKE_MARKET_URL}", [FAKE_MARKET_URL]
        if system == macro.STRUCTURE_SYSTEM:
            return {
                "headline": "Stocks steady before the open",
                "summary": "Index funds were little changed in early trading.",
                "calendar": [{"time": "08:30 ET", "event": "Retail sales"}],
                "themes": [],
                "sources": [{"id": 0, "title": "Markets today", "url": FAKE_MARKET_URL, "publisher": "AP"}],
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
    def _ticker_digest(symbol: str) -> dict[str, Any]:
        return {
            "symbol": symbol,
            "headline": f"{symbol} shares moved on company news",
            "materiality": 3,
            "price_context": "",
            "developments": [
                {
                    "title": f"{symbol} company update",
                    "what_happened": "The company published an update.",
                    "why_it_matters": "Company updates can change how investors view the business.",
                    "category": "news",
                    "source_ids": [0],
                }
            ],
            "upcoming": [],
            "sources": [
                {"id": 0, "title": f"{symbol} story", "url": fake_news_url(symbol), "publisher": "Reuters"}
            ],
        }

    @staticmethod
    def _brief(user: str) -> dict[str, Any]:
        featured = _tagged(user, "featured_developments") or []
        market = _tagged(user, "market_digest") or {}
        items = [
            {
                "symbol": entry["symbol"],
                "headline": entry["digest"]["headline"],
                "body": "The company published an update that was covered by the press.",
                "relevance_to_goals": "",
                "materiality": entry["materiality"],
                "source_urls": [s["url"] for s in entry["digest"].get("sources", [])],
            }
            for entry in featured
        ]
        return {
            "title": "ignored",
            "intro": "Here is what happened with your holdings.",
            "market": {
                "summary": market.get("summary") or "A market overview is not available this morning.",
                "source_urls": [s["url"] for s in market.get("sources", [])],
            },
            "items": items,
            "quiet_holdings": [],
            "upcoming": [],
            "learning_note": {"term": "Index fund", "explanation": "A fund that tracks a market index."},
            "sms_text": "Your holdings had company news this morning; the market was steady.",
        }
