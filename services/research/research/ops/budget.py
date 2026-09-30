"""Daily LLM budget gate for the ticker analyst (docs/CONTRACTS.md#llm-usage; PRD D4, D5).

Only the analyst consults the gate. Macro, compose, review, rewrite, and chat are never blocked; their calls
are recorded in `llm_usage` and so count toward the same daily total.

The check happens right before each analyst dispatch, so up to `ANALYST_CONCURRENCY` calls already in flight
can push spend past the cap. That overshoot is accepted (architecture §17 risk 3).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Literal, Protocol

import httpx

from research.calendar_utils import market_today
from research.config import Settings
from research.ops.alerts import AlertStore, raise_alert

log = logging.getLogger(__name__)

BudgetState = Literal["ok", "warn", "over"]
WARN_FRACTION = Decimal("0.8")


class SpendStore(AlertStore, Protocol):
    def llm_spend_on(self, usage_date: date) -> Decimal: ...


class BudgetGate:
    def __init__(
        self,
        store: SpendStore,
        settings: Settings,
        *,
        http: httpx.AsyncClient | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._store = store
        self._settings = settings
        self._http = http
        self._clock = clock
        self._alerted: set[tuple[str, date]] = set()  # skip the ops_alerts insert once raised in this process

    @property
    def budget(self) -> Decimal:
        return Decimal(str(self._settings.llm_daily_budget_usd))

    async def check(self) -> BudgetState:
        """Today's (ET) spend against LLM_DAILY_BUDGET_USD. Alerts budget_80 / budget_100 once per day."""
        today = market_today(self._clock())
        spent = self._store.llm_spend_on(today)
        budget = self.budget
        if spent < WARN_FRACTION * budget:
            return "ok"
        # A jump straight past 100% still records budget_80, so the ops_alerts history is complete.
        await self._alert("budget_80", today, spent, budget)
        if spent < budget:
            return "warn"
        await self._alert("budget_100", today, spent, budget)
        return "over"

    async def _alert(
        self, kind: Literal["budget_80", "budget_100"], day: date, spent: Decimal, budget: Decimal
    ) -> None:
        if (kind, day) in self._alerted:
            return
        self._alerted.add((kind, day))
        pct = int(spent / budget * 100)
        if kind == "budget_100":
            subject = f"LLM budget reached: ${spent:.2f} of ${budget:.2f} on {day}"
            body = (
                f"Claude spend for {day} (ET) is ${spent:.2f}, {pct}% of LLM_DAILY_BUDGET_USD=${budget:.2f}. "
                "Tickers not yet analyzed today get a limited-coverage digest. Macro, compose, review, and "
                "chat keep running and keep counting."
            )
        else:
            subject = f"LLM spend at {pct}% of budget: ${spent:.2f} of ${budget:.2f} on {day}"
            body = (
                f"Claude spend for {day} (ET) is ${spent:.2f}, {pct}% of LLM_DAILY_BUDGET_USD=${budget:.2f}. "
                "At 100%, the remaining lowest-priority tickers get a limited-coverage digest."
            )
        detail: dict[str, Any] = {"spent_usd": str(spent), "budget_usd": str(budget)}
        await raise_alert(
            self._store, self._settings, self._http, kind=kind, dedupe_key=day.isoformat(), alert_date=day,
            subject=subject, body=body, detail=detail, clock=self._clock,
        )  # fmt: skip
