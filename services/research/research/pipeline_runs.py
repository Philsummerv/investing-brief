"""`pipeline_runs` ledger helper: one row per stage execution (docs/CONTRACTS.md#pipeline-runs)."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from datetime import UTC, date, datetime
from types import TracebackType

from research.db import Storage

log = logging.getLogger(__name__)

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


def current_trigger() -> tuple[str, str | None]:
    """Cloud Run Jobs set CLOUD_RUN_EXECUTION; anything else is a manual run."""
    execution_id = os.environ.get("CLOUD_RUN_EXECUTION")
    return ("scheduler" if execution_id else "manual"), execution_id


class StageRun:
    """Writes a `running` row on enter and the final status, counts, and deadline flag on exit.

    Status is `failed` if the block raised, `partial` if `partial` or `deadline_missed` was set, else
    `succeeded`. A deadline is also counted as missed when the stage finishes after it.
    """

    def __init__(
        self,
        storage: Storage,
        run_date: date,
        stage: str,
        *,
        deadline: datetime | None,
        clock: Clock = utc_now,
    ) -> None:
        self.storage = storage
        self.run_date = run_date
        self.stage = stage
        self.deadline = deadline
        self.clock = clock
        self.counts: dict[str, int] = {}
        self.partial = False
        self.deadline_missed = False
        self.run_id: str | None = None

    def __enter__(self) -> StageRun:
        trigger, execution_id = current_trigger()
        self.run_id = self.storage.start_pipeline_run(
            run_date=self.run_date,
            stage=self.stage,
            trigger=trigger,
            execution_id=execution_id,
            deadline_at=self.deadline,
            started_at=self.clock(),
        )
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        finished = self.clock()
        if self.deadline is not None and finished > self.deadline:
            self.deadline_missed = True
        if exc is not None:
            status = "failed"
        elif self.partial or self.deadline_missed:
            status = "partial"
        else:
            status = "succeeded"
        assert self.run_id is not None
        self.storage.finish_pipeline_run(
            self.run_id,
            status=status,
            counts=self.counts,
            deadline_missed=self.deadline_missed,
            error=f"{exc.__class__.__name__}: {exc}"[:2000] if exc is not None else None,
            finished_at=finished,
        )
        log.info(
            "pipeline_run stage=%s date=%s status=%s deadline_missed=%s counts=%s",
            self.stage, self.run_date, status, self.deadline_missed, self.counts,
        )  # fmt: skip


def record_skipped(
    storage: Storage, run_date: date, stage: str, reason: str, *, clock: Clock = utc_now
) -> None:
    trigger, execution_id = current_trigger()
    now = clock()
    run_id = storage.start_pipeline_run(
        run_date=run_date,
        stage=stage,
        trigger=trigger,
        execution_id=execution_id,
        deadline_at=None,
        started_at=now,
    )
    storage.finish_pipeline_run(
        run_id, status="skipped", counts={}, deadline_missed=False, error=reason, finished_at=now
    )
