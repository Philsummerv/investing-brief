"""NYSE trading-day checks and user-local date helpers."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)

MARKET_TZ = ZoneInfo("America/New_York")

# Full-day NYSE closures (observed dates). Update yearly from nyse.com/markets/hours-calendars.
NYSE_HOLIDAYS: frozenset[date] = frozenset(
    {
        # 2026
        date(2026, 1, 1),    # New Year's Day
        date(2026, 1, 19),   # Martin Luther King Jr. Day
        date(2026, 2, 16),   # Washington's Birthday
        date(2026, 4, 3),    # Good Friday
        date(2026, 5, 25),   # Memorial Day
        date(2026, 6, 19),   # Juneteenth
        date(2026, 7, 3),    # Independence Day (observed)
        date(2026, 9, 7),    # Labor Day
        date(2026, 11, 26),  # Thanksgiving
        date(2026, 12, 25),  # Christmas
        # 2027
        date(2027, 1, 1),    # New Year's Day
        date(2027, 1, 18),   # Martin Luther King Jr. Day
        date(2027, 2, 15),   # Washington's Birthday
        date(2027, 3, 26),   # Good Friday
        date(2027, 5, 31),   # Memorial Day
        date(2027, 6, 18),   # Juneteenth (observed)
        date(2027, 7, 5),    # Independence Day (observed)
        date(2027, 9, 6),    # Labor Day
        date(2027, 11, 25),  # Thanksgiving
        date(2027, 12, 24),  # Christmas (observed)
    }
)  # fmt: skip

_KNOWN_YEARS = frozenset(d.year for d in NYSE_HOLIDAYS)


def is_trading_day(d: date) -> bool:
    if d.weekday() >= 5:
        return False
    if d.year not in _KNOWN_YEARS:
        log.warning("No NYSE holiday table for %s; treating weekdays as trading days", d.year)
    return d not in NYSE_HOLIDAYS


def previous_trading_day(d: date) -> date:
    cur = d - timedelta(days=1)
    while not is_trading_day(cur):
        cur -= timedelta(days=1)
    return cur


def next_trading_day(d: date) -> date:
    cur = d + timedelta(days=1)
    while not is_trading_day(cur):
        cur += timedelta(days=1)
    return cur


def market_today(now: datetime | None = None) -> date:
    return (now or datetime.now(UTC)).astimezone(MARKET_TZ).date()


def collection_window_start(run_date: date, start: time = time(3, 30)) -> datetime:
    """Start of "since the last run": the collect trigger time (COLLECT_START_ET) on the previous trading day."""
    return datetime.combine(previous_trading_day(run_date), start, tzinfo=MARKET_TZ)


def stage_deadline(run_date: date, at: time) -> datetime:
    return datetime.combine(run_date, at, tzinfo=MARKET_TZ)


def safe_zone(tz_name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name or "America/New_York")
    except (KeyError, ValueError):
        log.warning("Unknown timezone %r; falling back to America/New_York", tz_name)
        return MARKET_TZ


def user_local_now(tz_name: str | None, now: datetime | None = None) -> datetime:
    return (now or datetime.now(UTC)).astimezone(safe_zone(tz_name))


def user_local_date(tz_name: str | None, now: datetime | None = None) -> date:
    return user_local_now(tz_name, now).date()


def brief_title(d: date) -> str:
    return f"Your brief for {d.strftime('%a, %b')} {d.day}"
