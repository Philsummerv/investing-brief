"""LLM usage ledger: price lookup, cost estimate, and the `llm_usage` row (docs/CONTRACTS.md#llm-usage).

Prices live in one table, `research.config.MODEL_PRICES`. Every Claude call made through `ClaudeClient`
writes one `UsageRow` through a `UsageRecorder`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, Protocol

from research.config import (
    BATCH_DISCOUNT,
    MODEL_PRICES,
    UNKNOWN_MODEL_PRICE,
    WEB_SEARCH_USD_PER_1K,
    ModelPrice,
)

log = logging.getLogger(__name__)

PRICES = MODEL_PRICES  # the table itself stays in config; this is a convenience alias

# "filings": Story 8.2's filing-change summaries (migration 20261009000000_filing_changes.sql adds it to the check).
Stage = Literal[
    "analyze", "macro", "sector", "filings", "compose", "review", "rewrite", "chat", "eval", "other"
]
# Matches the llm_usage.outcome check constraint (20260916010000_beta_ops.sql).
Outcome = Literal["ok", "refused", "truncated", "error"]

_MTOK = Decimal(1_000_000)
_MICRO = Decimal("0.000001")  # llm_usage.cost_usd is numeric(12, 6)

# First tag segment -> stage. Tags come from the agents: "analyst:AAPL:research", "macro:structure",
# "compose:<cid>", "review:<cid>", "re-review:<cid>", "final-review:<cid>", "rewrite:<cid>",
# "filings:AAPL:<accession>", plus ":sync" for batch fallbacks.
_STAGE_BY_TAG: dict[str, Stage] = {
    "analyst": "analyze",
    "analyze": "analyze",
    "macro": "macro",
    "sector": "sector",
    "filings": "filings",
    "compose": "compose",
    "review": "review",
    "re-review": "review",
    "final-review": "review",
    "rewrite": "rewrite",
    "chat": "chat",
    "eval": "eval",
}

_warned_models: set[str] = set()


def stage_from_tag(tag: str) -> Stage:
    return _STAGE_BY_TAG.get(tag.split(":", 1)[0], "other")


def price_for(model: str) -> ModelPrice:
    """Exact match, then the longest known prefix (dated or suffixed IDs), else the most expensive known
    rate with a WARNING, so an unknown model is over- rather than under-counted against the budget."""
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
    *,
    batch: bool = False,
) -> Decimal:
    """Estimated USD. Token rates are halved for batch requests; web search is not discounted."""
    p = price_for(model)
    tokens = (
        Decimal(input_tokens) * p.input
        + Decimal(output_tokens) * p.output
        + Decimal(cache_read_tokens) * p.cache_read
        + Decimal(cache_write_tokens) * p.cache_write
    ) / _MTOK
    if batch:
        tokens *= BATCH_DISCOUNT
    searches = Decimal(web_search_requests) * WEB_SEARCH_USD_PER_1K / Decimal(1000)
    return (tokens + searches).quantize(_MICRO, rounding=ROUND_HALF_UP)


@dataclass
class UsageRow:
    """One `public.llm_usage` row."""

    usage_date: date
    stage: Stage
    model: str
    cost_usd: Decimal
    symbol: str | None = None
    user_id: str | None = None
    batch: bool = False
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    web_search_requests: int = 0
    outcome: Outcome = "ok"
    run_id: str | None = None


class UsageRecorder(Protocol):
    def record(self, row: UsageRow) -> None: ...


class _UsageSink(Protocol):
    def insert_llm_usage(self, row: UsageRow) -> None: ...


class StorageUsageRecorder:
    """Writes rows through `Storage.insert_llm_usage` (Postgres or in-memory). A failed write is logged and
    swallowed: losing a ledger row must never fail the model call that already happened (and was paid for)."""

    def __init__(self, storage: _UsageSink) -> None:
        self._storage = storage

    def record(self, row: UsageRow) -> None:
        try:
            self._storage.insert_llm_usage(row)
        except Exception:
            log.exception(
                "llm_usage write failed (stage=%s model=%s cost_usd=%s)", row.stage, row.model, row.cost_usd
            )


class MemoryUsageRecorder:
    """Keeps rows in a list (tests)."""

    def __init__(self) -> None:
        self.rows: list[UsageRow] = []

    def record(self, row: UsageRow) -> None:
        self.rows.append(row)
