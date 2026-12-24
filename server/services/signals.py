"""What a strategy says about a ticker right now, for the automation.

The same bars, rules and confirmation as in the backtest, on finished bars only: the bar that
is still running changes with every trade, so one bar could signal a purchase, take it back
and signal it again within the hour.
"""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass
from typing import Any

import pandas as pd

from lab.data import AlpacaBarSource, BarRequest
from services import network
from services.backtest_engine import MARKET_TZ, ML_MIN_CONFIDENCE, TIMEFRAMES
from services.rule_engine import INDICATORS, apply_strategy, confirmed, history, ready

BAR_LENGTH = {
    "1Min": pd.Timedelta(minutes=1),
    "5Min": pd.Timedelta(minutes=5),
    "1H": pd.Timedelta(hours=1),
}
# The day's bar is final once the consolidated feed (15 minutes late) has the closing auction.
DAY_IS_FINAL = dt.time(16, 20)


class NoSignals(ValueError):
    """The strategy cannot be evaluated; the message is for the user."""


@dataclass(frozen=True)
class Signal:
    action: str  # buy or sell
    bar: str  # the finished bar that gives it
    since: str  # the first bar of its unbroken row
    values: dict[str, Any]  # the indicators on the bar


def finished(bars: pd.DataFrame, timeframe: str, now: pd.Timestamp) -> pd.DataFrame:
    """The bars without the one that is still running."""
    if timeframe != "1D":
        return bars[bars.index + BAR_LENGTH[timeframe] <= now]
    local = now.tz_convert(MARKET_TZ)
    last = local.date() if local.time() >= DAY_IS_FINAL else local.date() - dt.timedelta(days=1)
    return bars[bars.index.tz_convert(MARKET_TZ).date <= last]


def load_bars(
    ticker: str, timeframe: str, adjustment: str, now: pd.Timestamp
) -> tuple[pd.DataFrame, float]:
    """The finished bars, enough for every indicator, and the latest price there is."""
    name, feed, _, _ = TIMEFRAMES[timeframe]
    request = BarRequest(ticker, now - history(timeframe), now, name, adjustment, feed)
    bars = AlpacaBarSource().get_bars(request).rename(columns=str.capitalize)
    if bars.empty:
        raise NoSignals("there are no prices of it right now.")
    return finished(bars, timeframe, now), float(bars["Close"].iloc[-1])


def latest(buy: pd.Series, sell: pd.Series, values: pd.DataFrame) -> Signal | None:
    """The signal of the last bar, if there is one; a buy wins over a sell."""
    for action, mask in (("buy", buy), ("sell", sell)):
        if not len(mask) or not mask.iloc[-1]:
            continue
        breaks = mask.index[~mask]
        row = mask.index[mask.index > breaks[-1]] if len(breaks) else mask.index
        return Signal(
            action,
            bar=mask.index[-1].isoformat(),
            since=row[0].isoformat(),
            values={
                name: None if isinstance(v, float) and math.isnan(v) else v
                for name, v in values.iloc[-1].to_dict().items()
            },
        )
    return None


def rule_signal(strategy: Any, ticker: str, now: pd.Timestamp) -> tuple[Signal | None, float]:
    """The signal of a strategy made of indicator rules, and the latest price."""
    timeframe = strategy.default_timeframe or "1H"
    bars, price = load_bars(ticker, timeframe, "all", now)
    result = apply_strategy(bars, strategy)
    rules = [*(strategy.buy_signals or []), *(strategy.sell_signals or [])]
    if not ready(result, rules):
        raise NoSignals("it has too short a price history for the indicators.")
    used = [name for name in INDICATORS if name in result.columns]
    buy, sell = (
        confirmed(result[side], strategy.confirmation_candles)
        for side in ("Buy_Signal", "Sell_Signal")
    )
    return latest(buy, sell, result[["Close", *used]].round(4)), price


def network_signal(strategy: Any, ticker: str, now: pd.Timestamp) -> tuple[Signal | None, float]:
    """The signal of a strategy with a neural network, and the latest price."""
    if ticker != strategy.training_ticker:
        raise NoSignals(f"the network knows only {strategy.training_ticker}.")
    bars, price = load_bars(ticker, "1H", "split", now)
    try:
        predictions = network.predict(strategy.id, bars)
    except network.NetworkError as error:
        raise NoSignals(str(error)) from error
    if predictions.empty:
        raise NoSignals("it has too short a price history for the network.")
    sure = predictions["confidence"] >= ML_MIN_CONFIDENCE
    buy, sell = (sure & predictions["signal"].eq(side) for side in ("buy", "sell"))
    values = pd.DataFrame(
        {
            "Close": bars["Close"].reindex(predictions.index).round(4),
            "Prediction": predictions["signal"],
            "Confidence": predictions["confidence"].round(3),
        }
    )
    return latest(buy, sell, values), price
