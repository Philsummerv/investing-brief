"""Shared HTTP helpers for collectors: retries with backoff and a simple async rate limiter."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

log = logging.getLogger(__name__)

RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
MAX_RETRY_DELAY_SECONDS = 30.0

# Set by a stage (collect, macro index quotes) so retries never sleep past its deadline. Tasks created
# inside the stage inherit it.
stage_deadline: ContextVar[datetime | None] = ContextVar("stage_deadline", default=None)


class CollectorError(Exception):
    """A single data source failed; recorded in raw_ticker_data.errors rather than raised to the run."""


class RateLimiter:
    """Spaces calls at least `min_interval` seconds apart across concurrent tasks."""

    def __init__(self, min_interval: float) -> None:
        self._min_interval = min_interval
        self._lock = asyncio.Lock()
        self._next_at = 0.0

    async def wait(self) -> None:
        if self._min_interval <= 0:
            return
        async with self._lock:
            now = time.monotonic()
            if self._next_at > now:
                await asyncio.sleep(self._next_at - now)
            self._next_at = max(now, self._next_at) + self._min_interval


def parse_retry_after(value: str | None, now: datetime) -> float | None:
    """Retry-After as delta-seconds or an HTTP-date (RFC 9110). None if absent or unparseable."""
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - now).total_seconds())


def retry_delay(
    attempt: int,
    *,
    backoff: float,
    retry_after: float | None,
    jitter: Callable[[float, float], float] = random.uniform,
) -> float:
    """Server-requested wait when given, else exponential backoff with jitter; capped at 30 seconds."""
    if retry_after is not None:
        return min(retry_after, MAX_RETRY_DELAY_SECONDS)
    return min(backoff * 2 ** (attempt - 1) + jitter(0.0, backoff), MAX_RETRY_DELAY_SECONDS)


def _json_body(resp: httpx.Response) -> Any:
    try:
        return resp.json()
    except ValueError as exc:
        raise CollectorError("invalid JSON") from exc


async def get_json(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    attempts: int = 4,
    backoff: float = 1.0,
    limiter: RateLimiter | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    jitter: Callable[[float, float], float] = random.uniform,
) -> Any:
    return await _get(
        client, url, _json_body, params=params, headers=headers, attempts=attempts, backoff=backoff,
        limiter=limiter, sleep=sleep, clock=clock, jitter=jitter,
    )  # fmt: skip


async def get_text(
    client: httpx.AsyncClient,
    url: str,
    *,
    max_bytes: int,
    headers: dict[str, str] | None = None,
    attempts: int = 4,
    backoff: float = 1.0,
    limiter: RateLimiter | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    jitter: Callable[[float, float], float] = random.uniform,
) -> str:
    """A text document (an EDGAR filing, Story 8.2), with the same retries as `get_json`. The body is streamed and
    the download stops as soon as it passes `max_bytes` (or the declared Content-Length does), so one huge exhibit
    can't exhaust the job's memory (QA L3)."""

    async def fetch() -> httpx.Response:
        async with client.stream("GET", url, headers=headers) as resp:
            if resp.status_code >= 400:
                return httpx.Response(resp.status_code, headers=resp.headers, request=resp.request)
            declared = resp.headers.get("Content-Length", "")
            if declared.isdigit() and int(declared) > max_bytes:
                raise CollectorError(f"document over {max_bytes} bytes")
            chunks, size = [], 0
            async for chunk in resp.aiter_bytes():
                size += len(chunk)
                if size > max_bytes:
                    raise CollectorError(f"document over {max_bytes} bytes")
                chunks.append(chunk)
            # The bytes are already decoded, so the copy carries no Content-Encoding or Content-Length.
            kept = {
                k: v
                for k, v in resp.headers.items()
                if k.lower() not in ("content-encoding", "content-length")
            }
            return httpx.Response(
                resp.status_code, headers=kept, content=b"".join(chunks), request=resp.request
            )

    return await _get(
        client, url, lambda resp: resp.text, fetch=fetch, headers=headers, attempts=attempts, backoff=backoff,
        limiter=limiter, sleep=sleep, clock=clock, jitter=jitter,
    )  # fmt: skip


async def _get[T](
    client: httpx.AsyncClient,
    url: str,
    parse: Callable[[httpx.Response], T],
    *,
    fetch: Callable[[], Awaitable[httpx.Response]] | None = None,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    attempts: int,
    backoff: float,
    limiter: RateLimiter | None,
    sleep: Callable[[float], Awaitable[None]],
    clock: Callable[[], datetime],
    jitter: Callable[[float, float], float],
) -> T:
    last_error: str = "no attempts made"
    for attempt in range(1, attempts + 1):
        if limiter:
            await limiter.wait()
        retry_after: float | None = None
        try:
            resp = await fetch() if fetch else await client.get(url, params=params, headers=headers)
        except httpx.TimeoutException:
            last_error = "timeout"
        except httpx.TransportError as exc:
            last_error = f"transport error: {exc.__class__.__name__}"
        else:
            if resp.status_code in RETRY_STATUSES:
                last_error = f"HTTP {resp.status_code}"
                if resp.status_code in (429, 503):
                    retry_after = parse_retry_after(resp.headers.get("Retry-After"), clock())
            elif resp.status_code >= 400:
                raise CollectorError(f"HTTP {resp.status_code}")
            else:
                return parse(resp)
        if attempt == attempts:
            break
        delay = retry_delay(attempt, backoff=backoff, retry_after=retry_after, jitter=jitter)
        deadline = stage_deadline.get()
        if deadline is not None and (deadline - clock()).total_seconds() <= delay:
            raise CollectorError(f"{last_error}; retry would pass the stage deadline")
        log.debug("retrying %s after %s (%.1fs)", url, last_error, delay)
        await sleep(delay)
    raise CollectorError(last_error)
