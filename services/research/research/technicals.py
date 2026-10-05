"""Price-history figures computed in code from daily closes (PRD F27, Story 3.11). Never written by the model.

These are plain facts for the stock card: a simple moving average is the mean of the last N closes; RSI (Wilder,
14 days) is 100 - 100 / (1 + average gain / average loss), on a 0-100 scale. They carry no interpretation, and the
brief text never adds one (NFR1, FR20: the reviewer's signal-word check).
"""

from __future__ import annotations

from collections.abc import Sequence

from research.models import Candle, Technicals

RSI_PERIOD = 14
VOLUME_AVERAGE_DAYS = 10


def sma(closes: Sequence[float], period: int) -> float | None:
    """Mean of the last `period` closes, or None with fewer than `period` closes."""
    if period <= 0 or len(closes) < period:
        return None
    return sum(closes[-period:]) / period


def rsi(closes: Sequence[float], period: int = RSI_PERIOD) -> float | None:
    """Wilder's RSI over `period` days: needs period + 1 closes. 100 when there were no down days."""
    if len(closes) < period + 1:
        return None
    changes = [b - a for a, b in zip(closes, closes[1:], strict=False)]
    gains = [max(c, 0.0) for c in changes]
    losses = [max(-c, 0.0) for c in changes]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for gain, loss in zip(gains[period:], losses[period:], strict=True):
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    return 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)


def volume_vs_average(volumes: Sequence[float], days: int = VOLUME_AVERAGE_DAYS) -> float | None:
    """The latest session's volume divided by the average of the `days` sessions before it."""
    if len(volumes) < days + 1:
        return None
    average = sum(volumes[-days - 1 : -1]) / days
    return volumes[-1] / average if average > 0 else None


def technicals_from_candles(candles: Sequence[Candle], *, source: str) -> Technicals | None:
    """Figures from daily candles, oldest first. None when there is no usable history at all."""
    rows = sorted((c for c in candles if c.close > 0), key=lambda c: c.date)
    if not rows:
        return None
    closes = [c.close for c in rows]
    volumes = [c.volume for c in rows if c.volume is not None]

    def r(value: float | None, digits: int) -> float | None:
        return round(value, digits) if value is not None else None

    return Technicals(
        sma_50=r(sma(closes, 50), 2),
        sma_200=r(sma(closes, 200), 2),
        rsi_14=r(rsi(closes), 1),
        last_volume=volumes[-1] if volumes else None,
        volume_vs_10d=r(volume_vs_average(volumes) if len(volumes) == len(rows) else None, 2),
        as_of=rows[-1].date,
        source=source,
    )
