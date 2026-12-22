"""Description of a bar request and the interface every data source implements."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Protocol

import pandas as pd

SUPPORTED_TIMEFRAMES: frozenset[str] = frozenset({"1Day", "1Hour", "5Min", "1Min"})
SUPPORTED_ADJUSTMENTS: frozenset[str] = frozenset({"raw", "split", "dividend", "all"})
SUPPORTED_FEEDS: frozenset[str] = frozenset({"sip", "iex"})

TimeBound = str | dt.date | dt.datetime | pd.Timestamp


@dataclass(frozen=True)
class BarRequest:
    """Which bars to load.

    ``start`` and ``end`` are inclusive and stored in UTC. A bound given as a plain
    date (``"2024-12-31"`` or ``datetime.date``) covers the whole day, so
    ``end="2024-12-31"`` includes the daily bar of 31 December.

    Defaults follow the thesis methodology: daily bars adjusted for splits and
    dividends (``adjustment="all"``) from the consolidated SIP feed.
    """

    symbol: str
    start: TimeBound
    end: TimeBound
    timeframe: str = "1Day"
    adjustment: str = "all"
    feed: str = "sip"

    def __post_init__(self) -> None:
        symbol = self.symbol.strip().upper()
        if not symbol:
            raise ValueError("symbol must not be empty")
        start = _parse_bound(self.start, is_end=False)
        end = _parse_bound(self.end, is_end=True)
        if start > end:
            raise ValueError(f"start {start} is after end {end}")
        _require(self.timeframe, SUPPORTED_TIMEFRAMES, "timeframe")
        _require(self.adjustment, SUPPORTED_ADJUSTMENTS, "adjustment")
        _require(self.feed, SUPPORTED_FEEDS, "feed")

        object.__setattr__(self, "symbol", symbol)
        object.__setattr__(self, "start", start)
        object.__setattr__(self, "end", end)

    def cache_key(self) -> str:
        """Readable, filesystem-safe identifier of the request."""
        fmt = "%Y%m%dT%H%M%SZ"
        return "_".join(
            [
                self.symbol,
                self.timeframe,
                self.adjustment,
                self.feed,
                self.start.strftime(fmt),
                self.end.strftime(fmt),
            ]
        )


class BarSource(Protocol):
    """Anything that can load bars in the canonical format (see ``schema``)."""

    def get_bars(self, request: BarRequest) -> pd.DataFrame: ...


def _parse_bound(value: TimeBound, *, is_end: bool) -> pd.Timestamp:
    date_only = (isinstance(value, dt.date) and not isinstance(value, dt.datetime)) or (
        isinstance(value, str) and len(value.strip()) == 10
    )
    ts = pd.Timestamp(value)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    if date_only and is_end:
        ts = ts + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
    return ts


def _require(value: str, allowed: frozenset[str], name: str) -> None:
    if value not in allowed:
        raise ValueError(f"unsupported {name} {value!r}, expected one of {sorted(allowed)}")
