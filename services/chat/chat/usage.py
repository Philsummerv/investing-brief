"""LLM usage ledger for chat: one `public.llm_usage` row per Claude call (docs/CONTRACTS.md#llm-usage, Story 3.13).

The price table is a copy of the research service's (`services/research/research/config.py` MODEL_PRICES): the two
services ship as separate images, so neither imports the other. `tests/test_usage.py` reads the research file and
fails when the two tables drift.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal, Protocol
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)

# The budget day is the ET date, as in research (`market_today()`), so chat spend counts against the same day.
MARKET_TZ = ZoneInfo("America/New_York")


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


# Keep in step with services/research/research/config.py (same entries, same `_price(...)` arguments; a test checks).
# Anthropic list prices, first-party API, checked 2026-10-21: cache reads are 0.1x input (0.05x on Opus 5.5),
# 5-minute cache writes 1.25x input. Web search is $10 per 1,000 searches. Chat never uses the Batches API.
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

Outcome = Literal["ok", "refused", "truncated", "error"]

_MTOK = Decimal(1_000_000)
_MICRO = Decimal("0.000001")  # llm_usage.cost_usd is numeric(12, 6)
_warned_models: set[str] = set()


def price_for(model: str) -> ModelPrice:
    """Exact match, then the longest known prefix, else the most expensive known rate with a WARNING."""
    if model in MODEL_PRICES:
        return MODEL_PRICES[model]
    prefixes = [m for m in MODEL_PRICES if model.startswith(m + "-")]
    if prefixes:
        return MODEL_PRICES[max(prefixes, key=len)]
    if model not in _warned_models:
        _warned_models.add(model)
        log.warning("llm price table has no entry for model %r; costing it at the most expensive rate", model)
    return UNKNOWN_MODEL_PRICE


def cost_usd(
    model: str,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
    web_search_requests: int = 0,
) -> Decimal:
    p = price_for(model)
    tokens = (
        Decimal(input_tokens) * p.input
        + Decimal(output_tokens) * p.output
        + Decimal(cache_read_tokens) * p.cache_read
        + Decimal(cache_write_tokens) * p.cache_write
    ) / _MTOK
    searches = Decimal(web_search_requests) * WEB_SEARCH_USD_PER_1K / Decimal(1000)
    return (tokens + searches).quantize(_MICRO, rounding=ROUND_HALF_UP)


@dataclass
class UsageRow:
    """One `public.llm_usage` row (stage is always 'chat')."""

    usage_date: date
    model: str
    cost_usd: Decimal
    user_id: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    web_search_requests: int = 0
    outcome: Outcome = "ok"
    stage: str = "chat"


def _outcome(stop_reason: str | None) -> Outcome:
    if stop_reason == "refusal":
        return "refused"
    if stop_reason == "max_tokens":
        return "truncated"
    return "ok"  # end_turn, tool_use and pause_turn are all normal steps of the chat loop


def usage_row(response: Any, *, user_id: str | None, now: datetime | None = None) -> UsageRow:
    """The ledger row for one Messages API response, costed at the model that answered (a refusal fallback can
    change it)."""
    usage = getattr(response, "usage", None)

    def count(name: str) -> int:
        return getattr(usage, name, 0) or 0

    searches = getattr(getattr(usage, "server_tool_use", None), "web_search_requests", 0) or 0
    model = getattr(response, "model", None) or "unknown"
    row = UsageRow(
        usage_date=(now or datetime.now(UTC)).astimezone(MARKET_TZ).date(),
        model=model,
        cost_usd=Decimal(0),
        user_id=user_id,
        input_tokens=count("input_tokens"),
        output_tokens=count("output_tokens"),
        cache_read_tokens=count("cache_read_input_tokens"),
        cache_write_tokens=count("cache_creation_input_tokens"),
        web_search_requests=searches,
        outcome=_outcome(getattr(response, "stop_reason", None)),
    )
    row.cost_usd = cost_usd(
        model, row.input_tokens, row.output_tokens, row.cache_read_tokens, row.cache_write_tokens, searches
    )
    return row


class _UsageSink(Protocol):
    def insert_llm_usage(self, row: UsageRow) -> None: ...


class UsageRecorder:
    """Writes a row per response. A failed write is logged and swallowed: the call already happened and was paid
    for, so losing its ledger row must never cost the user their answer."""

    def __init__(self, storage: _UsageSink, *, now: Any = None) -> None:
        self._storage = storage
        self._now = now or (lambda: datetime.now(UTC))

    def record(self, response: Any, *, user_id: str | None) -> None:
        try:
            self._storage.insert_llm_usage(usage_row(response, user_id=user_id, now=self._now()))
        except Exception:
            # "ALERT " lines from the chat service email the founder (infra/deploy.sh alert policy).
            log.exception(
                "ALERT llm_usage_not_recorded: llm_usage write failed (stage=chat model=%s)",
                getattr(response, "model", None),
            )
