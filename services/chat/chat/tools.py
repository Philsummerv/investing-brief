"""Client tools the chat model can call. Every tool reads only the calling user's data or shared research."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from chat.db import KbChunk, Profile, Storage, is_brief_viewable
from chat.embeddings import Embedder
from chat.policy import PersonalizationMode

log = logging.getLogger(__name__)

KB_TOPICS = ["fundamentals", "macro", "dividends", "general"]

# Order and content are part of the prompt-cache prefix: keep this list static.
TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "get_todays_brief",
        "description": (
            "Get the user's Investing Brief for today: the market summary, per-holding items with source URLs, "
            "upcoming events, and the learning note. Call this when the user replies to or asks about their "
            "brief, 'today's news', or anything that was in this morning's message."
        ),
        "strict": True,
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_holdings",
        "description": (
            "Get the user's holdings (symbol, name, account type, and position size when available) and their "
            "watchlist. Call this when the question involves their portfolio, or before get_ticker_digest if you "
            "are unsure whether they hold or watch a symbol."
        ),
        "strict": True,
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_ticker_digest",
        "description": (
            "Get the research digest for one ticker: what changed, why it may matter, materiality (0-5), price "
            "context, upcoming events, and cited sources. Only available for symbols in the user's holdings or "
            "watchlist. Returns the most recent digest on or before the given date (default today). Call this "
            "when the user asks about recent news or developments for a specific holding."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "symbol": {"type": "string", "description": "Ticker symbol, e.g. AAPL or BRK.B"},
                "date": {
                    "type": "string",
                    "format": "date",
                    "description": "YYYY-MM-DD. Omit for the latest digest up to today.",
                },
            },
            "required": ["symbol"],
            "additionalProperties": False,
        },
    },
    {
        "name": "search_knowledge_base",
        "description": (
            "Search Investing Brief's curated educational knowledge base (plain-language explainers on "
            "investing concepts such as diversification, expense ratios, dividends, filings, earnings, valuation, "
            "rates, inflation, funds, volatility, and account types). Returns passages with title, source, and "
            "URL. Call this whenever you explain a concept, so the explanation is grounded and citable."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Natural-language search query"},
                "topic": {
                    "type": "string",
                    "enum": KB_TOPICS,
                    "description": "Optional filter to one topic area",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
]

_SYMBOL_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")
_MAX_TEXT = 6000


class ToolError(Exception):
    """Raised by a tool to send an is_error tool_result back to the model."""


@dataclass
class ToolContext:
    storage: Storage
    profile: Profile
    today: date
    embedder: Embedder | None = None
    corpus_version: str | None = None
    kb_limit: int = 5
    personalization_mode: PersonalizationMode = "format_only"
    # FR44: whether this user may see the Market commentary section (ADMIN_EMAILS until counsel signs off).
    commentary_visible: bool = False


def _json(data: Any) -> str:
    return json.dumps(data, default=str, ensure_ascii=False)


def get_todays_brief(ctx: ToolContext, _args: dict[str, Any]) -> str:
    brief = ctx.storage.get_brief(ctx.profile.user_id, ctx.today)
    # Storage already applies the review gate; check again so no storage implementation can leak a flagged
    # or unreviewed brief to the model. Say nothing about why it's unavailable.
    if brief is None or not is_brief_viewable(brief):
        return _json(
            {
                "available": False,
                "date": ctx.today,
                "message": "No brief is available for the user today yet. It may still be in preparation, or "
                "today may be a market holiday or weekend.",
            }
        )
    return _json(
        {
            "available": True,
            "date": brief.date,
            "title": brief.title,
            "brief": brief.items,
            "markdown": (brief.markdown or "")[:_MAX_TEXT] if not brief.items else None,
        }
    )


def get_holdings(ctx: ToolContext, _args: dict[str, Any]) -> str:
    holdings = ctx.storage.get_holdings(ctx.profile.user_id)
    if ctx.personalization_mode == "goal_aware":
        rows = [
            {
                "symbol": h.symbol,
                "name": h.name,
                "shares": h.shares,
                "weight_pct": h.weight_pct,
                "account_type": h.account_type,
            }
            for h in holdings
        ]
    else:
        # format_only: symbol and account type only, alphabetical so the order doesn't reveal weights either.
        rows = [
            {"symbol": h.symbol, "account_type": h.account_type}
            for h in sorted(holdings, key=lambda h: (h.symbol, h.account_type))
        ]
    return _json({"holdings": rows, "watchlist": ctx.storage.get_watchlist(ctx.profile.user_id)})


def get_ticker_digest(ctx: ToolContext, args: dict[str, Any]) -> str:
    symbol = str(args.get("symbol", "")).strip().upper().lstrip("$")
    if not _SYMBOL_RE.match(symbol):
        raise ToolError(f"'{symbol}' is not a valid ticker symbol.")
    allowed = {h.symbol.upper() for h in ctx.storage.get_holdings(ctx.profile.user_id)}
    allowed |= {s.upper() for s in ctx.storage.get_watchlist(ctx.profile.user_id)}
    if symbol not in allowed:
        raise ToolError(
            f"{symbol} is not in the user's holdings or watchlist, so no digest is available. Digests can only "
            "be retrieved for symbols the user holds or watches."
        )
    on_or_before = ctx.today
    if args.get("date"):
        try:
            on_or_before = min(date.fromisoformat(str(args["date"])), ctx.today)
        except ValueError as exc:
            raise ToolError("date must be YYYY-MM-DD.") from exc
    digest = ctx.storage.get_ticker_digest(symbol, on_or_before)
    if digest is None:
        return _json({"available": False, "symbol": symbol, "message": f"No digest found for {symbol} yet."})
    content = digest.digest
    sections = content.get("sections") if isinstance(content, dict) else None
    if isinstance(sections, dict) and "commentary" in sections and not ctx.commentary_visible:
        # FR44 / D20: the section is hidden entirely for users who may not see it yet.
        content = {**content, "sections": {k: v for k, v in sections.items() if k != "commentary"}}
    return _json({"available": True, "symbol": symbol, "date": digest.date, "digest": content})


def _rrf_merge(result_lists: list[list[KbChunk]], k: int = 60) -> dict[str, tuple[float, KbChunk]]:
    fused: dict[str, tuple[float, KbChunk]] = {}
    for results in result_lists:
        for rank, chunk in enumerate(results):
            score = 1.0 / (k + rank + 1)
            prev = fused.get(chunk.id)
            fused[chunk.id] = (score + (prev[0] if prev else 0.0), chunk)
    return fused


def search_knowledge_base(ctx: ToolContext, args: dict[str, Any]) -> str:
    query = str(args.get("query", "")).strip()[:500]
    if not query:
        raise ToolError("query must not be empty.")
    topic = args.get("topic") if args.get("topic") in KB_TOPICS else None
    pool = ctx.kb_limit * 3

    result_lists = [ctx.storage.kb_search_fts(query, topic=topic, limit=pool, corpus_version=ctx.corpus_version)]
    if ctx.embedder is not None:
        try:
            [vector] = ctx.embedder.embed([query], "query")
            result_lists.append(
                ctx.storage.kb_search_vector(vector, topic=topic, limit=pool, corpus_version=ctx.corpus_version)
            )
        except Exception:
            log.warning("kb vector search failed; using full-text results only", exc_info=True)

    focus = ctx.profile.questionnaire.get("chat_focus") if isinstance(ctx.profile.questionnaire, dict) else None
    fused = _rrf_merge(result_lists)
    # KB-001: relevance decides the order. The user's chat_focus only breaks exact ties, so a weak on-focus
    # chunk can never outrank a better off-focus match.
    ranked = sorted(
        fused.values(),
        key=lambda item: (-item[0], 0 if topic is None and focus and item[1].topic == focus else 1),
    )[: ctx.kb_limit]
    if not ranked:
        return _json({"results": [], "message": "No matching knowledge-base passages."})
    return _json(
        {
            "results": [
                {
                    "title": c.title,
                    "source": c.source,
                    "url": c.url,
                    "topic": c.topic,
                    "passage": c.content[:1500],
                }
                for _score, c in ranked
            ]
        }
    )


TOOL_HANDLERS: dict[str, Callable[[ToolContext, dict[str, Any]], str]] = {
    "get_todays_brief": get_todays_brief,
    "get_holdings": get_holdings,
    "get_ticker_digest": get_ticker_digest,
    "search_knowledge_base": search_knowledge_base,
}


def execute_tool(ctx: ToolContext, name: str, args: dict[str, Any]) -> tuple[str, bool]:
    """Run a tool. Returns (content, is_error)."""
    handler = TOOL_HANDLERS.get(name)
    if handler is None:
        return f"Unknown tool: {name}", True
    try:
        return handler(ctx, args or {}), False
    except ToolError as exc:
        return str(exc), True
    except Exception:
        log.exception("tool %s failed", name)
        return f"The {name} tool failed unexpectedly. Tell the user the information is unavailable right now.", True
