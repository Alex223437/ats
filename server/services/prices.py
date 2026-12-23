"""Daily prices of a ticker for the dashboard: the chart and the market overview.

A year of bars from Alpaca (the consolidated feed, 15 minutes delayed), adjusted for splits
so an old price can be compared with today's. The source is the one the backtest uses;
Polygon, which the dashboard asked before, allows five requests a minute on its free plan,
so every ticker after the fifth was missing from the overview.
"""

from __future__ import annotations

import datetime as dt
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from lab.data import AlpacaBarSource, AlpacaError, BarRequest
from services.rule_engine import indicator_values

# A little more than the 252 trading days of the longest range of the chart.
HISTORY = dt.timedelta(days=370)
FRESH_SECONDS = 15 * 60
KEPT_SECONDS = 24 * 3600

# Ticker -> when it was loaded and its bars.
_loaded: dict[str, tuple[float, pd.DataFrame]] = {}


def _download(ticker: str) -> pd.DataFrame:
    today = dt.datetime.now(dt.timezone.utc).date()
    request = BarRequest(ticker, today - HISTORY, today, "1Day", "split", "sip")
    close = AlpacaBarSource().get_bars(request)["close"]
    return pd.DataFrame(
        {
            "close": close,
            # The same RSI the strategies use, so both show one number.
            "rsi": indicator_values(close, ["RSI"])["RSI"],
            "ema_10": close.ewm(span=10, adjust=False).mean(),
        }
    )


def daily_prices(ticker: str) -> pd.DataFrame | None:
    """Bars with ``close``, ``rsi`` and ``ema_10``; None if there are none to be had."""
    now = time.monotonic()
    age, bars = _loaded.get(ticker, (None, None))
    if age is not None and now - age < FRESH_SECONDS:
        return bars
    try:
        fresh = _download(ticker)
    except (AlpacaError, ValueError) as exc:
        print(f"Prices of {ticker}: {exc}")
        return bars  # the older ones are better than nothing
    if fresh.empty:
        return bars
    for other in [t for t, (loaded, _) in _loaded.items() if now - loaded > KEPT_SECONDS]:
        _loaded.pop(other, None)
    _loaded[ticker] = (now, fresh)
    return fresh


def daily_prices_of(tickers: Iterable[str]) -> dict[str, pd.DataFrame | None]:
    """The prices of several tickers, loaded side by side."""
    tickers = list(dict.fromkeys(tickers))
    if not tickers:
        return {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(zip(tickers, pool.map(daily_prices, tickers), strict=True))
