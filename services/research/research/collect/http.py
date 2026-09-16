"""Shared HTTP helpers for collectors: retries with backoff and a simple async rate limiter."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

log = logging.getLogger(__name__)

RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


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


async def get_json(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    attempts: int = 3,
    backoff: float = 0.5,
    limiter: RateLimiter | None = None,
) -> Any:
    last_error: str = "no attempts made"
    for attempt in range(1, attempts + 1):
        if limiter:
            await limiter.wait()
        try:
            resp = await client.get(url, params=params, headers=headers)
        except httpx.TimeoutException:
            last_error = "timeout"
        except httpx.TransportError as exc:
            last_error = f"transport error: {exc.__class__.__name__}"
        else:
            if resp.status_code in RETRY_STATUSES:
                last_error = f"HTTP {resp.status_code}"
            elif resp.status_code >= 400:
                raise CollectorError(f"HTTP {resp.status_code}")
            else:
                try:
                    return resp.json()
                except ValueError as exc:
                    raise CollectorError("invalid JSON") from exc
        if attempt < attempts:
            delay = backoff * 2 ** (attempt - 1)
            log.debug("retrying %s after %s (%.1fs)", url, last_error, delay)
            await asyncio.sleep(delay)
    raise CollectorError(last_error)
