"""Helpers shared by the ticker analyst and macro agents: source hygiene and prompt serialization."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any
from urllib.parse import urlparse

from research.models import EventDate, EventDatePrecision, Source

# docs/CONTRACTS.md#degraded-digests: `ticker_digests.model` is `<shape tag>:<cause>` for degraded digests.
# Consumers match on these prefixes and never parse headlines.
LIMITED_MODEL_TAG = "fallback:limited"
UNAVAILABLE_MODEL_TAG = "fallback:unavailable"
DEGRADED_PREFIXES = (LIMITED_MODEL_TAG, UNAVAILABLE_MODEL_TAG)


def degraded_tag(shape_tag: str, cause: str) -> str:
    return f"{shape_tag}:{cause}"


def is_degraded(model: str | None) -> bool:
    return model is not None and model.startswith(DEGRADED_PREFIXES)


def is_limited(model: str | None) -> bool:
    return model is not None and model.startswith(LIMITED_MODEL_TAG)


def is_unavailable(model: str | None) -> bool:
    return model is not None and model.startswith(UNAVAILABLE_MODEL_TAG)


def domain_allowed(url: str, domains: Iterable[str]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in domains)


def dumps(data: Any) -> str:
    """Deterministic JSON for prompts (sorted keys keep cache prefixes and diffs stable)."""
    return json.dumps(data, sort_keys=True, ensure_ascii=False, indent=1)


def clean_sources(
    sources: list[Source],
    *,
    known_urls: set[str],
    allowed_domains: Iterable[str],
) -> tuple[list[Source], dict[int, int]]:
    """Keep sources with a URL we actually saw or from an allowlisted domain; re-number ids from 0.

    Returns the cleaned list and a mapping old_id -> new_id.
    """
    domains = tuple(allowed_domains)
    kept: list[Source] = []
    remap: dict[int, int] = {}
    seen_urls: dict[str, int] = {}
    for src in sources:
        url = src.url.strip()
        if not url.startswith(("http://", "https://")):
            continue
        if url not in known_urls and not domain_allowed(url, domains):
            continue
        if url in seen_urls:
            remap[src.id] = seen_urls[url]
            continue
        new_id = len(kept)
        remap[src.id] = new_id
        seen_urls[url] = new_id
        kept.append(Source(id=new_id, title=src.title, url=url, publisher=src.publisher))
    return kept, remap


def remap_ids(ids: list[int], remap: dict[int, int]) -> list[int]:
    return list(dict.fromkeys(remap[i] for i in ids if i in remap))


# Story 4.13: event dates the model reads from source text. Code keeps only well-formed dates that could be true:
# nothing in the future (except a scheduled event) and nothing older than about two years.
EVENT_DATE_MAX_AGE = timedelta(days=730)
EVENT_DATE_MAX_AHEAD = timedelta(days=730)
_PRECISION_RANK: dict[str, int] = {"day": 0, "month": 1, "quarter": 2}
_DAY_RE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:[T ].*)?$")
_MONTH_RE = re.compile(r"^(\d{4})-(\d{1,2})$")
_QUARTER_RE = re.compile(r"^(?:(\d{4})[- ]?Q([1-4])|Q([1-4])[- ]?(\d{4}))$", re.IGNORECASE)


def _parse_event_value(value: str) -> tuple[EventDatePrecision, date] | None:
    """The precision a value is written at and the first day it covers, or None if it isn't a date we accept."""
    try:
        if m := _DAY_RE.match(value):
            return "day", date(int(m[1]), int(m[2]), int(m[3]))
        if m := _MONTH_RE.match(value):
            return "month", date(int(m[1]), int(m[2]), 1)
        if m := _QUARTER_RE.match(value):
            year, quarter = (m[1], m[2]) if m[1] else (m[4], m[3])
            return "quarter", date(int(year), 3 * int(quarter) - 2, 1)
    except ValueError:  # month 13, Feb 30, ...
        return None
    return None


def _event_span(precision: EventDatePrecision, anchor: date) -> tuple[date, date, str]:
    """(first day, last day, normalized value) of the day, month, or quarter containing `anchor`."""
    if precision == "day":
        return anchor, anchor, anchor.isoformat()
    first_month = anchor.month if precision == "month" else 3 * ((anchor.month - 1) // 3) + 1
    start = date(anchor.year, first_month, 1)
    months = 1 if precision == "month" else 3
    next_start = date(start.year + (start.month + months - 1) // 12, (start.month + months - 1) % 12 + 1, 1)
    value = (
        f"{start.year}-{start.month:02d}"
        if precision == "month"
        else f"{start.year}-Q{(first_month + 2) // 3}"
    )
    return start, next_start - timedelta(days=1), value


def clean_event_date(event: EventDate | None, run_date: date) -> EventDate | None:
    """A checked, normalized event date, or None (docs/CONTRACTS.md#ticker-digest EventDate, Story 4.13).

    The value's shape and the stated precision may disagree; the coarser one wins, so "2026-09-24" stated as a month
    becomes "2026-09". Past events must have started by `run_date`; scheduled ones must not have ended before it.
    Anything more than about two years from `run_date` is dropped."""
    if event is None:
        return None
    parsed = _parse_event_value(event.value.strip())
    if parsed is None:
        return None
    written, anchor = parsed
    precision = max(written, event.precision, key=_PRECISION_RANK.__getitem__)
    start, end, value = _event_span(precision, anchor)
    if event.kind == "scheduled":
        if end < run_date or start > run_date + EVENT_DATE_MAX_AHEAD:
            return None
    elif start > run_date or end < run_date - EVENT_DATE_MAX_AGE:
        return None
    return EventDate(value=value, precision=precision, kind=event.kind)
