"""Shared Claude API wrapper: refusal fallbacks, stop_reason handling, batches, usage logging.

Agents depend on the `LLMClient` protocol so tests can swap in a fake.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import anthropic
from pydantic import BaseModel

from research.calendar_utils import MARKET_TZ, market_today
from research.claude_auth import ClaudeAuth
from research.config import FALLBACK_BETA, FALLBACK_MODELS, WEB_SEARCH_TOOL_TYPE, Settings, model_capabilities
from research.ops.usage import Outcome, UsageRecorder, UsageRow, cost_usd, stage_from_tag

log = logging.getLogger(__name__)


class LLMError(Exception):
    """A request finished without usable output."""


class RefusalError(LLMError):
    def __init__(self, category: str | None, explanation: str | None = None) -> None:
        super().__init__(f"refused (category={category}): {explanation or ''}".strip())
        self.category = category


class TruncatedError(LLMError):
    """stop_reason was max_tokens even after raising the limit."""


class DeadlineMissedError(LLMError):
    """The stage deadline passed before a result was available. str() is "deadline" (CONTRACTS C7)."""

    def __init__(self, detail: str = "") -> None:
        super().__init__("deadline")
        self.detail = detail


@dataclass
class BatchReport:
    tag: str
    items: int
    deadline: str | None = None
    batch_id: str | None = None
    canceled: bool = False
    batch_succeeded: int = 0
    sync_fallbacks: int = 0
    sync_succeeded: int = 0
    missed: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    batch_error: str | None = None
    # Batched web-search items that stopped at `pause_turn`; they are re-run synchronously, so paid twice.
    paused_reruns: int = 0
    skipped_reason: str | None = None  # why no batch was submitted

    def log(self) -> None:
        level = logging.WARNING if self.missed or self.errors else logging.INFO
        log.log(level, "batch_summary %s", json.dumps(asdict(self), sort_keys=True))


SETTLE_REQUEST_TIMEOUT_SECONDS = 30.0


@dataclass
class _UnreadBatch:
    """A submitted batch whose results were not (all) read: its succeeded items are billed but have no ledger row
    yet. `seen` holds the custom ids already taken."""

    tag: str
    reqs: dict[str, LLMRequest]
    seen: set[str] = field(default_factory=set)


@dataclass
class LLMRequest:
    model: str
    system: str
    user: str
    max_tokens: int
    effort: str | None = None
    tools: list[dict[str, Any]] | None = None
    output_schema: dict[str, Any] | None = None
    # Ledger attribution only (llm_usage.symbol / user_id); never sent to the API.
    symbol: str | None = None
    user_id: str | None = None

    def base_params(self) -> dict[str, Any]:
        caps = model_capabilities(self.model)
        output_config: dict[str, Any] = {}
        if self.effort and caps.effort:
            output_config["effort"] = self.effort
        if self.output_schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": self.output_schema}
        params: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            # The system prompt is the stable prefix; per-request data goes in the user turn.
            "system": [{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": self.user}],
        }
        if caps.adaptive_thinking:
            params["thinking"] = {"type": "adaptive"}
        if output_config:
            params["output_config"] = output_config
        if self.tools:
            params["tools"] = self.tools
        return params


@dataclass
class LLMResult:
    text: str
    stop_reason: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    web_search_requests: int = 0
    fallback_used: bool = False
    source_urls: list[str] = field(default_factory=list)

    def json(self) -> Any:
        try:
            return json.loads(self.text)
        except json.JSONDecodeError as exc:
            raise LLMError(f"model output was not valid JSON: {exc}") from exc

    def parse(self, model_cls: type[BaseModel]) -> Any:
        return model_cls.model_validate(self.json())


class LLMClient(Protocol):
    async def complete(self, req: LLMRequest, *, tag: str, deadline: datetime | None = None) -> LLMResult: ...

    async def run_batch(
        self,
        reqs: dict[str, LLMRequest],
        *,
        tag: str,
        deadline: datetime | None = None,
        wait_until: datetime | None = None,
    ) -> dict[str, LLMResult | LLMError]: ...


def output_schema(model_cls: type[BaseModel]) -> dict[str, Any]:
    """JSON schema accepted by structured outputs (unsupported constraints are moved to descriptions)."""
    return anthropic.transform_schema(model_cls)


def web_search_tool(max_uses: int, allowed_domains: tuple[str, ...] | list[str]) -> dict[str, Any]:
    return {
        "type": WEB_SEARCH_TOOL_TYPE,
        "name": "web_search",
        "max_uses": max_uses,
        "allowed_domains": list(allowed_domains),
    }


_BLOCKED_DOMAINS_RE = re.compile(r"domains are not accessible to our user agent: \[([^\]]*)\]")


def blocked_search_domains(message: str) -> set[str]:
    """Domains named by web_search's 400 "The following domains are not accessible to our user agent: [...]"."""
    match = _BLOCKED_DOMAINS_RE.search(message)
    return set(re.findall(r"[\w.-]+\.[a-z]{2,}", match.group(1))) if match else set()


def without_search_domains(req: LLMRequest, blocked: set[str]) -> LLMRequest | None:
    """`req` with `blocked` dropped from every web_search `allowed_domains`, or None when nothing was dropped or
    no domain would be left (we never search unrestricted)."""
    tools: list[dict[str, Any]] = []
    dropped = False
    for tool in req.tools or []:
        allowed = tool.get("allowed_domains")
        if tool.get("type") == WEB_SEARCH_TOOL_TYPE and allowed:
            kept = [d for d in allowed if d not in blocked]
            if not kept:
                return None
            dropped = dropped or len(kept) < len(allowed)
            tool = {**tool, "allowed_domains": kept}
        tools.append(tool)
    return replace(req, tools=tools) if dropped else None


def _collect_urls(blocks: list[Any]) -> list[str]:
    urls: list[str] = []
    for block in blocks:
        btype = getattr(block, "type", None)
        if btype == "web_search_tool_result":
            content = getattr(block, "content", None)
            if isinstance(content, list):
                urls += [u for u in (getattr(r, "url", None) for r in content) if u]
        elif btype == "text":
            for citation in getattr(block, "citations", None) or []:
                url = getattr(citation, "url", None)
                if url:
                    urls.append(url)
    return list(dict.fromkeys(urls))


def _text_of(blocks: list[Any]) -> str:
    return "".join(getattr(b, "text", "") for b in blocks if getattr(b, "type", None) == "text")


class _Usage:
    def __init__(self) -> None:
        self.input = self.output = self.cache_read = self.cache_write = self.web_search = 0

    def add(self, usage: Any) -> None:
        if usage is None:
            return
        self.input += getattr(usage, "input_tokens", 0) or 0
        self.output += getattr(usage, "output_tokens", 0) or 0
        self.cache_read += getattr(usage, "cache_read_input_tokens", 0) or 0
        self.cache_write += getattr(usage, "cache_creation_input_tokens", 0) or 0
        server_tools = getattr(usage, "server_tool_use", None)
        self.web_search += getattr(server_tools, "web_search_requests", 0) or 0

    def any(self) -> bool:
        return bool(self.input or self.output or self.cache_read or self.cache_write or self.web_search)

    def fill(self, result: LLMResult) -> None:
        result.input_tokens, result.output_tokens = self.input, self.output
        result.cache_read_tokens, result.cache_write_tokens = self.cache_read, self.cache_write
        result.web_search_requests = self.web_search


def _stream_snapshot(stream: Any) -> Any:
    """The message accumulated so far on a stream (input usage arrives with `message_start`, output and server-tool
    counts with each `message_delta`), or None before the first event."""
    try:
        return stream.current_message_snapshot
    except (AssertionError, AttributeError):
        return None


def fallback_kwargs(model: str) -> dict[str, Any]:
    """`fallbacks="default"` + its beta header for models documented to accept it; nothing otherwise."""
    if model in FALLBACK_MODELS:
        return {"fallbacks": "default", "betas": [FALLBACK_BETA]}
    return {}


def _fallback_ran(message: Any) -> bool:
    if any(getattr(b, "type", None) == "fallback" for b in message.content):
        return True
    iterations = getattr(message.usage, "iterations", None) or []
    return any(getattr(i, "type", None) == "fallback_message" for i in iterations)


class ClaudeClient:
    def __init__(
        self,
        settings: Settings,
        client: anthropic.AsyncAnthropic | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
        sleep: Callable[[float], Awaitable[None]] | None = None,
        recorder: UsageRecorder | None = None,
    ) -> None:
        self._settings = settings
        self._recorder = recorder
        if client is None:
            client = anthropic.AsyncAnthropic(**claude_auth(settings).client_kwargs())
        self._client = client
        self._sync_sem = asyncio.Semaphore(settings.llm_sync_concurrency)
        self._now = clock or (lambda: datetime.now(UTC))
        self._sleep = sleep or asyncio.sleep
        self.reports: list[BatchReport] = []
        self._unread: dict[str, _UnreadBatch] = {}

    async def complete(self, req: LLMRequest, *, tag: str, deadline: datetime | None = None) -> LLMResult:
        """Real-time call with `fallbacks="default"`. With a deadline, the call must start and finish before it."""
        async with self._sync_sem:
            if deadline is None:
                return await self._complete_with_retry(req, tag=tag)
            remaining = (deadline - self._now()).total_seconds()
            if remaining <= 0:
                raise _missed(tag, "deadline passed before start", deadline)
            try:
                result = await asyncio.wait_for(self._complete_with_retry(req, tag=tag), timeout=remaining)
            except TimeoutError as exc:
                raise _missed(tag, "in-flight call canceled at deadline", deadline) from exc
            if self._now() > deadline:
                raise _missed(tag, "finished after deadline", deadline)
            return result

    async def _complete_with_retry(self, req: LLMRequest, *, tag: str) -> LLMResult:
        try:
            try:
                return await self._complete_growing(req, tag=tag)
            except anthropic.BadRequestError as exc:
                # Safety net for SEARCH_DOMAINS: a site that starts blocking Anthropic's crawler fails the whole
                # request. Retry once without the sites named; a second failure is final.
                blocked = blocked_search_domains(str(exc))
                narrowed = without_search_domains(req, blocked) if blocked else None
                if narrowed is None:
                    raise
                dropped = sorted(blocked & {d for t in req.tools or [] for d in t.get("allowed_domains", [])})
                log.warning("llm tag=%s web_search dropped crawler-blocked domains: %s; retrying once without "
                            "them. Prune them from the search list (add to CRAWLER_BLOCKED_DOMAINS in "
                            "research/config.py)", tag, ", ".join(dropped))  # fmt: skip
                return await self._complete_growing(narrowed, tag=tag)
        except anthropic.AnthropicError as exc:
            raise LLMError(f"{tag}: {exc.__class__.__name__}: {exc}") from exc

    async def _complete_growing(self, req: LLMRequest, *, tag: str) -> LLMResult:
        """One call, retried once with a bigger max_tokens if it was truncated."""
        try:
            return await self._complete(req, tag=tag)
        except TruncatedError:
            if req.max_tokens >= self._settings.max_tokens_ceiling:
                raise
            bigger = min(req.max_tokens * 2, self._settings.max_tokens_ceiling)
            log.warning("llm tag=%s hit max_tokens=%d; retrying with %d", tag, req.max_tokens, bigger)
            return await self._complete(_with_max_tokens(req, bigger), tag=tag)

    async def _complete(self, req: LLMRequest, *, tag: str) -> LLMResult:
        params = req.base_params()
        user_turn = params["messages"][0]
        blocks: list[Any] = []
        usage = _Usage()
        fallback = False
        message: Any = None
        model = req.model
        fallback_params = fallback_kwargs(params["model"])
        outcome: Outcome = "error"
        try:
            for _ in range(self._settings.max_pause_continuations + 1):
                messages = [user_turn] + ([{"role": "assistant", "content": blocks}] if blocks else [])
                async with self._client.beta.messages.stream(
                    **{**params, "messages": messages},
                    **fallback_params,
                ) as stream:
                    try:
                        message = await stream.get_final_message()
                    except BaseException:
                        # Canceled at the deadline or failed mid-stream: what the server already processed is
                        # billed, so the partial usage seen so far goes on this call's row (Story 3.13).
                        snapshot = _stream_snapshot(stream)
                        if snapshot is not None:
                            usage.add(getattr(snapshot, "usage", None))
                            model = getattr(snapshot, "model", None) or model
                        raise
                usage.add(message.usage)
                model = message.model or model
                fallback = fallback or _fallback_ran(message)
                blocks = blocks + list(message.content)
                if message.stop_reason != "pause_turn":
                    break
                log.info("llm tag=%s pause_turn; continuing", tag)
            else:
                raise LLMError(
                    f"{tag}: still paused after {self._settings.max_pause_continuations} continuations"
                )
            outcome = _outcome(message.stop_reason)
        finally:
            # One ledger row per call that consumed tokens: refusals and truncations too, and calls that failed
            # or were canceled after earlier `pause_turn` continuations had already been billed.
            if outcome != "error" or usage.any():
                self._record(tag, req, model, usage, batch=False, outcome=outcome)

        result = LLMResult(
            text=_text_of(blocks),
            stop_reason=message.stop_reason or "",
            model=message.model,
            fallback_used=fallback,
            source_urls=_collect_urls(blocks),
        )
        usage.fill(result)
        _log_usage(tag, result)
        _raise_for_stop(message, tag)
        return result

    def _record(
        self, tag: str, req: LLMRequest, model: str, usage: _Usage, *, batch: bool, outcome: Outcome
    ) -> None:
        """docs/CONTRACTS.md#llm-usage. Costed at the model that answered, which a server-side refusal
        fallback can make different from `req.model`."""
        if self._recorder is None:
            return
        cost = cost_usd(
            model,
            usage.input,
            usage.output,
            usage.cache_read,
            usage.cache_write,
            usage.web_search,
            batch=batch,
        )
        self._recorder.record(
            UsageRow(
                usage_date=market_today(self._now()),
                stage=stage_from_tag(tag),
                model=model,
                cost_usd=cost,
                symbol=req.symbol,
                user_id=req.user_id,
                batch=batch,
                input_tokens=usage.input,
                output_tokens=usage.output,
                cache_read_tokens=usage.cache_read,
                cache_write_tokens=usage.cache_write,
                web_search_requests=usage.web_search,
                outcome=outcome,
            )
        )

    async def run_batch(
        self,
        reqs: dict[str, LLMRequest],
        *,
        tag: str,
        deadline: datetime | None = None,
        wait_until: datetime | None = None,
    ) -> dict[str, LLMResult | LLMError]:
        """Batches API with a hard stage deadline (docs/CONTRACTS.md#pipeline-schedule).

        Polling stops at `wait_until` (default `deadline - BATCH_FALLBACK_MARGIN_MINUTES`). The batch is then canceled (waiting up to
        BATCH_CANCEL_DRAIN_SECONDS for `ended`), results that already succeeded are kept, and every remaining item (plus any
        refused, errored, or expired item) runs in real time with `fallbacks="default"`, which the Batches
        API rejects, under LLM_SYNC_CONCURRENCY. Work still unfinished at the deadline is canceled and
        returned as `DeadlineMissedError` ("deadline"). `deadline=None` (manual runs) waits for the batch.
        """
        if not reqs:
            return {}
        report = BatchReport(tag=tag, items=len(reqs), deadline=deadline.isoformat() if deadline else None)
        results: dict[str, LLMResult | LLMError] = {}
        retry: list[str] = []

        stop_waiting = wait_until or (
            deadline - timedelta(minutes=self._settings.batch_fallback_margin_minutes) if deadline else None
        )

        skip = batch_skip_reason(stop_waiting, self._now(), self._settings.batch_min_wait_minutes)
        if skip is not None:
            report.skipped_reason = skip
            log.warning("batch tag=%s: not submitting a batch (%s); %d calls run sync", tag, skip, len(reqs))
            retry = list(reqs)
        else:
            try:
                await self._run_batch_lifecycle(reqs, stop_waiting, results, retry, tag=tag, report=report)
            except anthropic.AnthropicError as exc:
                # COMP-003: a Batches API failure (create, retrieve, cancel, or results), or a failed Workload
                # Identity sign-in, must not sink the stage. Keep what already came back and finish everything else synchronously.
                report.batch_error = f"{exc.__class__.__name__}: {exc}"
                log.error("batch tag=%s id=%s failed (%s); falling back to sync calls",
                          tag, report.batch_id, report.batch_error)  # fmt: skip
                await self._cancel_quietly(report.batch_id, tag=tag)
            report.batch_succeeded = sum(isinstance(r, LLMResult) for r in results.values())
            retry += [cid for cid in reqs if cid not in results and cid not in retry]

        report.sync_fallbacks = len(retry)
        await self._finish_sync(reqs, retry, results, tag=tag, deadline=deadline)
        report.sync_succeeded = sum(isinstance(results[cid], LLMResult) for cid in retry)
        report.missed = sorted(cid for cid, r in results.items() if isinstance(r, DeadlineMissedError))
        report.errors = sorted(
            cid
            for cid, r in results.items()
            if isinstance(r, LLMError) and not isinstance(r, DeadlineMissedError)
        )
        report.log()
        self.reports.append(report)
        return results

    async def _run_batch_lifecycle(
        self,
        reqs: dict[str, LLMRequest],
        stop_waiting: datetime | None,
        results: dict[str, LLMResult | LLMError],
        retry: list[str],
        *,
        tag: str,
        report: BatchReport,
    ) -> None:
        batch = await self._client.messages.batches.create(
            requests=[{"custom_id": cid, "params": req.base_params()} for cid, req in reqs.items()]  # type: ignore[misc]
        )
        report.batch_id = batch.id
        log.info("batch tag=%s id=%s submitted %d requests", tag, batch.id, len(reqs))
        # Tracked until every result is read, so `settle_batches` can still record a batch cancelled at the cutoff
        # (or whose results download failed): its succeeded items are billed either way.
        unread = self._unread[batch.id] = _UnreadBatch(tag, reqs)
        batch = await self._wait_for_batch(batch, stop_waiting, tag=tag, report=report)
        if batch.processing_status == "ended":
            async for item in await self._client.messages.batches.results(batch.id):
                unread.seen.add(
                    item.custom_id
                )  # before its row, so a later failure can't make settle write it twice
                self._take_batch_item(item, reqs, results, retry, tag=tag, report=report)
            del self._unread[batch.id]

    async def _cancel_quietly(self, batch_id: str | None, *, tag: str) -> None:
        """Best effort, so a batch we stopped tracking doesn't keep running (and billing) next to the sync calls."""
        if batch_id is None:
            return
        try:
            await self._client.messages.batches.cancel(batch_id)
        except anthropic.AnthropicError as exc:
            log.warning("batch tag=%s id=%s cancel after failure also failed: %s", tag, batch_id, exc)

    async def _wait_for_batch(
        self, batch: Any, stop_waiting: datetime | None, *, tag: str, report: BatchReport
    ) -> Any:
        delay = self._settings.batch_poll_initial_seconds
        while batch.processing_status != "ended":
            remaining = (stop_waiting - self._now()).total_seconds() if stop_waiting else float("inf")
            if remaining <= 0:
                log.warning("batch tag=%s id=%s still %s at cutoff %s; canceling",
                            tag, batch.id, batch.processing_status, stop_waiting)  # fmt: skip
                report.canceled = True
                await self._client.messages.batches.cancel(batch.id)
                return await self._drain_canceled(batch.id)
            await self._sleep(min(delay, remaining))
            delay = min(delay * 1.5, self._settings.batch_poll_max_seconds)
            batch = await self._client.messages.batches.retrieve(batch.id)
            counts = batch.request_counts
            log.info(
                "batch tag=%s id=%s status=%s processing=%d succeeded=%d errored=%d",
                tag, batch.id, batch.processing_status, counts.processing, counts.succeeded, counts.errored,
            )  # fmt: skip
        return batch

    async def _drain_canceled(self, batch_id: str) -> Any:
        """Wait up to BATCH_CANCEL_DRAIN_SECONDS for a canceled batch to reach `ended` so finished results can be
        read. Short, because a synchronous fallback follows and needs the time more."""
        grace_until = self._now() + timedelta(seconds=self._settings.batch_cancel_drain_seconds)
        batch = await self._client.messages.batches.retrieve(batch_id)
        while batch.processing_status != "ended" and self._now() < grace_until:
            await self._sleep(min(5.0, max((grace_until - self._now()).total_seconds(), 0.0)))
            batch = await self._client.messages.batches.retrieve(batch_id)
        return batch

    def _take_batch_item(
        self,
        item: Any,
        reqs: dict[str, LLMRequest],
        results: dict[str, LLMResult | LLMError],
        retry: list[str],
        *,
        tag: str,
        report: BatchReport | None = None,
    ) -> None:
        cid = item.custom_id
        outcome = item.result
        if outcome.type == "succeeded":
            message = outcome.message
            blocks = list(message.content)
            result = LLMResult(text=_text_of(blocks), stop_reason=message.stop_reason or "", model=message.model,
                               source_urls=_collect_urls(blocks))  # fmt: skip
            usage = self._record_batch_message(tag, reqs, cid, message)
            usage.fill(result)
            _log_usage(f"{tag}:{cid}", result)
            try:
                _raise_for_stop(message, f"{tag}:{cid}")
                results[cid] = result
            except LLMError as exc:
                results[cid] = exc
                retry.append(cid)
                if message.stop_reason == "pause_turn":
                    if report is not None:
                        report.paused_reruns += 1
                    log.warning("batch tag=%s item=%s stopped at pause_turn; re-running it sync (paid twice)",
                                tag, cid)  # fmt: skip
        elif (
            outcome.type == "errored" and getattr(outcome.error.error, "type", "") == "invalid_request_error"
        ):
            message = outcome.error.error.message
            results[cid] = LLMError(f"invalid request: {message}")
            if blocked_search_domains(message):
                retry.append(cid)  # the sync call retries without the blocked sites
        else:
            results[cid] = LLMError(f"batch item {outcome.type}")
            retry.append(cid)

    def _record_batch_message(self, tag: str, reqs: dict[str, LLMRequest], cid: str, message: Any) -> _Usage:
        # Errored, canceled, and expired batch items are not billed, so only succeeded items get a row.
        usage = _Usage()
        usage.add(message.usage)
        req = reqs.get(cid) or LLMRequest(model=message.model, system="", user="", max_tokens=0)
        self._record(tag, req, message.model, usage, batch=True, outcome=_outcome(message.stop_reason))
        return usage

    async def settle_batches(self, max_wait_seconds: float) -> int:
        """Write the llm_usage rows of batches this run stopped reading (Story 3.13).

        A batch cancelled at its cutoff keeps the items that had already succeeded, and those are billed even
        though the stage re-ran them sync. Waits up to `max_wait_seconds` in all for each batch to end, then
        records every succeeded item not taken before. Returns the number of rows written. Never raises."""
        written = 0
        until = self._now() + timedelta(seconds=max_wait_seconds)
        # Short requests and no SDK retries: this runs just before the Cloud Run task timeout, and a hung API
        # (default 600 s timeout, 2 retries) would otherwise outlast it.
        with_options = getattr(self._client, "with_options", None)
        batches = (
            with_options(timeout=SETTLE_REQUEST_TIMEOUT_SECONDS, max_retries=0)
            if with_options
            else self._client
        ).messages.batches
        for batch_id, unread in list(self._unread.items()):
            try:
                batch = await batches.retrieve(batch_id)
                while batch.processing_status != "ended" and self._now() < until:
                    await self._sleep(min(30.0, max((until - self._now()).total_seconds(), 0.0)))
                    batch = await batches.retrieve(batch_id)
                if batch.processing_status != "ended":
                    log.warning("llm_usage: batch tag=%s id=%s still %s; its succeeded items are billed but not "
                                "recorded (docs/runbooks/cost-reconciliation.md)",
                                unread.tag, batch_id, batch.processing_status)  # fmt: skip
                    continue
                late = 0
                async for item in await batches.results(batch_id):
                    if item.custom_id in unread.seen:
                        continue
                    unread.seen.add(item.custom_id)
                    if item.result.type == "succeeded":
                        self._record_batch_message(
                            unread.tag, unread.reqs, item.custom_id, item.result.message
                        )
                        late += 1
                del self._unread[batch_id]
                written += late
                log.info("llm_usage: batch tag=%s id=%s settled; %d late rows for items that succeeded after we "
                         "stopped reading", unread.tag, batch_id, late)  # fmt: skip
            except anthropic.AnthropicError as exc:
                log.warning("llm_usage: could not settle batch tag=%s id=%s: %s", unread.tag, batch_id, exc)
        return written

    async def _finish_sync(
        self,
        reqs: dict[str, LLMRequest],
        cids: list[str],
        results: dict[str, LLMResult | LLMError],
        *,
        tag: str,
        deadline: datetime | None,
    ) -> None:
        async def one(cid: str) -> None:
            try:
                results[cid] = await self.complete(reqs[cid], tag=f"{tag}:{cid}:sync", deadline=deadline)
            except LLMError as exc:
                results[cid] = exc

        await asyncio.gather(*(one(cid) for cid in cids))


def _missed(tag: str, what: str, deadline: datetime) -> DeadlineMissedError:
    detail = f"{tag}: {what} ({deadline.isoformat()})"
    log.warning("llm %s", detail)
    return DeadlineMissedError(detail)


def _with_max_tokens(req: LLMRequest, max_tokens: int) -> LLMRequest:
    return replace(req, max_tokens=max_tokens)


def _outcome(stop_reason: str | None) -> Outcome:
    """llm_usage.outcome (its check constraint allows ok, refused, truncated, error)."""
    if stop_reason in ("end_turn", "stop_sequence"):
        return "ok"
    if stop_reason == "refusal":
        return "refused"
    if stop_reason == "max_tokens":
        return "truncated"
    return "error"


def _raise_for_stop(message: Any, tag: str) -> None:
    reason = message.stop_reason
    if reason in ("end_turn", "stop_sequence"):
        return
    if reason == "refusal":
        details = getattr(message, "stop_details", None)
        raise RefusalError(getattr(details, "category", None), getattr(details, "explanation", None))
    if reason == "max_tokens":
        raise TruncatedError(f"{tag}: output truncated at max_tokens")
    raise LLMError(f"{tag}: unexpected stop_reason {reason!r}")


def _log_usage(tag: str, r: LLMResult) -> None:
    log.info(
        "llm tag=%s model=%s stop=%s in=%d out=%d cache_read=%d cache_write=%d web_search=%d fallback=%s",
        tag, r.model, r.stop_reason, r.input_tokens, r.output_tokens, r.cache_read_tokens, r.cache_write_tokens,
        r.web_search_requests, r.fallback_used,
    )  # fmt: skip


def claude_auth(settings: Settings) -> ClaudeAuth:
    key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
    return ClaudeAuth(
        api_key=key,
        federation_rule_id=settings.anthropic_federation_rule_id,
        organization_id=settings.anthropic_organization_id,
        service_account_id=settings.anthropic_service_account_id,
        workspace_id=settings.anthropic_workspace_id,
    )


class LazyClaudeClient:
    """Builds the real client on first use so stages that never call the model need no credentials.

    The sign-in mode is checked and logged at construction, so a half-configured Workload Identity stops the
    run at startup.
    """

    def __init__(self, settings: Settings, *, recorder: UsageRecorder | None = None) -> None:
        self._settings = settings
        self._recorder = recorder
        self._client: ClaudeClient | None = None
        self._auth_mode = claude_auth(settings).log_mode()

    def _get(self) -> ClaudeClient:
        if self._client is None:
            if self._auth_mode == "none":
                raise LLMError("no Claude credentials: set ANTHROPIC_API_KEY or the Workload Identity IDs")
            self._client = ClaudeClient(self._settings, recorder=self._recorder)
        return self._client

    async def complete(self, req: LLMRequest, *, tag: str, deadline: datetime | None = None) -> LLMResult:
        return await self._get().complete(req, tag=tag, deadline=deadline)

    async def settle_batches(self, max_wait_seconds: float) -> int:
        return await self._client.settle_batches(max_wait_seconds) if self._client is not None else 0

    async def run_batch(
        self,
        reqs: dict[str, LLMRequest],
        *,
        tag: str,
        deadline: datetime | None = None,
        wait_until: datetime | None = None,
    ) -> dict[str, LLMResult | LLMError]:
        return await self._get().run_batch(reqs, tag=tag, deadline=deadline, wait_until=wait_until)


def batch_skip_reason(stop_waiting: datetime | None, now: datetime, min_wait_minutes: float) -> str | None:
    """Why a batch shouldn't be submitted (None: submit). A batch only pays off with at least BATCH_MIN_WAIT_MINUTES
    to wait; with less, it mostly gets cancelled and its calls run sync anyway, after a wasted cancel and drain."""
    if stop_waiting is None:
        return None
    if now >= stop_waiting:
        return f"batch cutoff {_et(stop_waiting)} reached"
    left = (stop_waiting - now).total_seconds() / 60
    if left < min_wait_minutes:
        return f"only {left:.0f} min until the batch cutoff {_et(stop_waiting)}, under BATCH_MIN_WAIT_MINUTES"
    return None


class BatchingLLM:
    """Sends concurrent `complete` calls through the Batches API (50% off) instead of one by one.

    Calls that arrive within `gather_seconds` of each other share a batch, so the analysts' (or the sector step's)
    research calls go out together, then their structuring calls. `wait_until_for(tag)` says how long a call's
    batch is waited for (None: `deadline - BATCH_FALLBACK_MARGIN_MINUTES`); after that `run_batch` finishes
    what is left with synchronous calls bounded by the stage `deadline`, so a slow batch costs full price, not a
    missed digest. Callers keep their own per-item timeouts; a caller that gives up just stops waiting.
    """

    def __init__(
        self,
        inner: LLMClient,
        *,
        deadline: datetime,
        wait_until_for: Callable[[str], datetime | None] = lambda tag: None,
        gather_seconds: float = 2.0,
        fallback_margin_minutes: float = 10.0,
        min_wait_minutes: float = 0.0,
        clock: Callable[[], datetime] | None = None,
        sleep: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        self._inner = inner
        self._deadline = deadline
        self._wait_until_for = wait_until_for
        self._gather_seconds = gather_seconds
        self._margin = timedelta(minutes=fallback_margin_minutes)
        self._min_wait = min_wait_minutes
        self._now = clock or (lambda: datetime.now(UTC))
        self._sleep = sleep or asyncio.sleep
        self._pending: list[tuple[str, LLMRequest, asyncio.Future[LLMResult]]] = []
        self._flusher: asyncio.Task[None] | None = None
        self._batches: set[asyncio.Task[None]] = set()

    async def complete(self, req: LLMRequest, *, tag: str, deadline: datetime | None = None) -> LLMResult:
        """`deadline` is unused: requests gathered here follow this client's own batch deadline."""
        future: asyncio.Future[LLMResult] = asyncio.get_running_loop().create_future()
        self._pending.append((tag, req, future))
        if self._flusher is None:
            self._flusher = asyncio.create_task(self._flush_soon())
        return await future

    async def run_batch(
        self,
        reqs: dict[str, LLMRequest],
        *,
        tag: str,
        deadline: datetime | None = None,
        wait_until: datetime | None = None,
    ) -> dict[str, LLMResult | LLMError]:
        return await self._inner.run_batch(reqs, tag=tag, deadline=deadline, wait_until=wait_until)

    async def _flush_soon(self) -> None:
        await self._sleep(self._gather_seconds)
        pending, self._pending, self._flusher = self._pending, [], None
        groups: dict[datetime | None, list[tuple[str, LLMRequest, asyncio.Future[LLMResult]]]] = {}
        for item in pending:
            groups.setdefault(self._wait_until_for(item[0]), []).append(item)
        for wait_until, items in groups.items():
            task = asyncio.create_task(self._send(items, wait_until))
            self._batches.add(task)
            task.add_done_callback(self._batches.discard)

    async def _send(
        self, items: list[tuple[str, LLMRequest, asyncio.Future[LLMResult]]], wait_until: datetime | None
    ) -> None:
        # Batch tag = the stage prefix ("analyst", "sector") so usage rows keep their stage; custom ids carry the rest.
        tag = items[0][0].split(":", 1)[0]
        ids: dict[str, asyncio.Future[LLMResult]] = {}
        reqs: dict[str, LLMRequest] = {}
        for item_tag, req, future in items:
            base = re.sub(r"[^A-Za-z0-9_-]", "-", item_tag.split(":", 1)[-1])[:56] or "req"
            cid, n = base, 1
            while cid in reqs:
                n += 1
                cid = f"{base}-{n}"
            reqs[cid], ids[cid] = req, future
        stop = wait_until or self._deadline - self._margin
        skip = batch_skip_reason(stop, self._now(), self._min_wait)
        if skip is not None:
            log.info("llm mode tag=%s: %d calls run sync (%s)", tag, len(reqs), skip)
        else:
            log.info("llm mode tag=%s: %d calls sent as one batch; any not back by %s run sync",
                     tag, len(reqs), _et(stop))  # fmt: skip
        try:
            results: dict[str, LLMResult | LLMError] = await self._inner.run_batch(
                reqs, tag=tag, deadline=self._deadline, wait_until=wait_until
            )
        except Exception as exc:  # never leave a caller waiting forever
            log.error("llm mode tag=%s: batch of %d calls failed: %s", tag, len(reqs), exc)
            error = exc if isinstance(exc, LLMError) else LLMError(f"{tag}: {exc.__class__.__name__}: {exc}")
            results = dict.fromkeys(reqs, error)
        for cid, future in ids.items():
            if future.done():  # the caller stopped waiting (its own deadline)
                continue
            result = results.get(cid) or LLMError(f"{tag}:{cid}: no batch result")
            if isinstance(result, LLMResult):
                future.set_result(result)
            else:
                future.set_exception(result)


def _et(at: datetime) -> str:
    return at.astimezone(MARKET_TZ).strftime("%H:%M ET")


async def execute(
    llm: LLMClient,
    reqs: dict[str, LLMRequest],
    *,
    use_batch: bool,
    tag: str,
    deadline: datetime | None = None,
    deadline_on_direct: bool = False,
) -> dict[str, LLMResult | LLMError]:
    """Run keyed requests through the Batches API, or concurrently in real time for dev/dry runs.

    Never raises for a request's failure: every key comes back with a result or an `LLMError`, so callers can
    write failed brief rows (NFR15). With `deadline_on_direct` (the review stage, Story 4.15 QA N2) a direct call also
    gets `deadline`: it must start and finish before it, else it comes back as a `DeadlineMissedError`.
    """
    direct = {"deadline": deadline} if deadline_on_direct and deadline is not None else {}
    if use_batch:
        try:
            return await llm.run_batch(reqs, tag=tag, deadline=deadline)
        except LLMError as exc:  # e.g. no API key: the batch never started
            log.error("batch tag=%s could not run: %s", tag, exc)
            return dict.fromkeys(reqs, exc)

    async def one(cid: str, req: LLMRequest) -> tuple[str, LLMResult | LLMError]:
        try:
            return cid, await llm.complete(req, tag=f"{tag}:{cid}", **direct)
        except LLMError as exc:
            return cid, exc

    return dict(await asyncio.gather(*(one(cid, req) for cid, req in reqs.items())))
