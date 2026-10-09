from datetime import UTC, date, datetime, time

import pytest

from research.calendar_utils import (
    MARKET_TZ,
    brief_title,
    collection_window_start,
    is_trading_day,
    market_today,
    next_trading_day,
    previous_trading_day,
    user_local_date,
)


@pytest.mark.parametrize(
    ("d", "expected"),
    [
        (date(2026, 9, 16), True),  # regular Wednesday
        (date(2026, 9, 19), False),  # Saturday
        (date(2026, 9, 7), False),  # Labor Day
        (date(2026, 4, 3), False),  # Good Friday
        (date(2026, 7, 3), False),  # Independence Day observed
        (date(2026, 11, 27), True),  # day after Thanksgiving (early close, still open)
        (date(2027, 3, 26), False),  # Good Friday 2027
        (date(2027, 6, 18), False),  # Juneteenth observed
        (date(2027, 12, 24), False),  # Christmas observed
        (date(2027, 12, 31), True),  # New Year's 2028 falls on Saturday; no observance
    ],
)
def test_is_trading_day(d: date, expected: bool) -> None:
    assert is_trading_day(d) is expected


def test_previous_and_next_trading_day_skip_weekends_and_holidays() -> None:
    assert previous_trading_day(date(2026, 9, 8)) == date(2026, 9, 4)  # over Labor Day weekend
    assert next_trading_day(date(2026, 12, 24)) == date(2026, 12, 28)
    assert previous_trading_day(date(2027, 1, 4)) == date(2026, 12, 31)


def test_collection_window_starts_previous_session_at_collect_start() -> None:
    start = collection_window_start(date(2026, 9, 8))
    assert start == datetime(2026, 9, 4, 3, 30, tzinfo=MARKET_TZ)  # COLLECT_START_ET default (Story 3.12)
    assert start.utcoffset().total_seconds() == -4 * 3600
    assert collection_window_start(date(2026, 9, 8), time(4, 30)) == datetime(
        2026, 9, 4, 4, 30, tzinfo=MARKET_TZ
    )


def test_user_local_dates() -> None:
    now = datetime(2026, 9, 16, 2, 30, tzinfo=UTC)  # 22:30 on Sep 15 in New York
    assert user_local_date("America/New_York", now) == date(2026, 9, 15)
    assert user_local_date("Asia/Tokyo", now) == date(2026, 9, 16)
    assert user_local_date("Not/AZone", now) == date(2026, 9, 15)
    assert market_today(now) == date(2026, 9, 15)


def test_brief_title_matches_contract_example() -> None:
    assert brief_title(date(2026, 9, 15)) == "Your brief for Tue, Sep 15"
