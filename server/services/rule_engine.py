"""Rule strategies of the platform: indicator values and buy and sell conditions.

One implementation for the backtest (``services.backtest_engine``) and for the live
signals of the automation (``services.signals``), so a backtest tests the rules the
automation trades. Before, the two paths disagreed:
the live one always joined the rules with OR and the backtest with AND, whatever
``signal_logic`` said; the SMA rule ignored its value (live) or never held (backtest:
an unknown column); "Bollinger Bands" compared the close (live) or the lower band
(backtest) with a price.

Every indicator is scale-free, so one strategy means the same on every ticker:

* ``RSI``: Wilder's RSI over 14 bars, 0 to 100 (the definition of ``lab.features``).
* ``SMA``: the gap between the 10- and the 50-bar simple moving average in % of the
  50-bar one; above 0 the short average is above the long one.
* ``MACD``: the MACD histogram (the 12/26-bar EMA difference minus its 9-bar EMA) in %
  of the close; above 0 momentum turns up.
* ``Bollinger Bands``: %B, where the close sits in the 20-bar band of two standard
  deviations: 0 is the lower band, 0.5 the middle, 1 the upper band.

An indicator is undefined until it has enough bars, and a rule on an undefined value
does not hold: no signals in the warm-up. ``signal_logic`` "AND" needs every rule of a
side, "OR" any one of them; a side without rules never signals. A saved rule on an
indicator this engine does not know (strategies from before, e.g. "EMA_10") never holds
and is listed in ``result.attrs["unknown_rules"]``: such a strategy does not trade on it
rather than fail; new strategies are validated against ``INDICATORS``.
"""

from __future__ import annotations

import datetime as dt
import operator
from collections.abc import Iterable, Mapping, Sequence
from functools import reduce
from typing import Any

import numpy as np
import pandas as pd

from lab.features import rsi as _wilder_rsi

INDICATORS = ("RSI", "SMA", "MACD", "Bollinger Bands")
OPERATORS = {
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    ">=": operator.ge,
    ">": operator.gt,
}
LOGICS = ("AND", "OR")

# Bars before an indicator is defined: the longest window (SMA 50) with room to spare.
WARMUP_BARS = 60
_MACD_WARMUP = 34  # 26 + 9 - 1: before that the recursions still carry their start

# Calendar time that holds at least ~200 bars of each timeframe of the platform (regular
# session of the IEX feed: 390 one-minute bars, about 7 hourly bars a trading day).
_HISTORY = {
    "1Min": dt.timedelta(days=4),
    "5Min": dt.timedelta(days=10),
    "1H": dt.timedelta(days=60),
    "1D": dt.timedelta(days=400),
}


def history(timeframe: str | None) -> dt.timedelta:
    """Calendar time to load before the last bar so every indicator is defined there."""
    return _HISTORY.get(timeframe or "1H", _HISTORY["1D"])


def indicator_values(close: pd.Series, names: Iterable[str]) -> pd.DataFrame:
    """One column per indicator (named as in the rules), on the index of ``close``."""
    close = close.astype(float)
    values: dict[str, pd.Series] = {}
    for name in dict.fromkeys(names):
        if name == "RSI":
            values[name] = 100 * _wilder_rsi(close, 14)
        elif name == "SMA":
            short = close.rolling(10, min_periods=10).mean()
            long = close.rolling(50, min_periods=50).mean()
            values[name] = 100 * (short / long - 1)
            values["SMA_Short"], values["SMA_Long"] = short, long
        elif name == "MACD":
            macd = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
            histogram = macd - macd.ewm(span=9, adjust=False).mean()
            defined = np.arange(len(close)) >= _MACD_WARMUP
            values[name] = (100 * histogram / close).where(defined)
        elif name == "Bollinger Bands":
            mean = close.rolling(20, min_periods=20).mean()
            spread = 2 * close.rolling(20, min_periods=20).std(ddof=0)
            values[name] = ((close - (mean - spread)) / (2 * spread)).where(spread > 0)
        else:
            raise ValueError(f"unknown indicator {name!r}; known: {', '.join(INDICATORS)}")
    return pd.DataFrame(values, index=close.index)


def holds(values: pd.DataFrame, rule: Mapping[str, Any]) -> pd.Series:
    """Where one rule holds: its indicator compared with its value (undefined: no)."""
    op = rule.get("operator") or ">"
    if op not in OPERATORS:
        raise ValueError(f"unknown operator {op!r}")
    series = values[rule["indicator"]]
    return OPERATORS[op](series, float(rule["value"])).fillna(False).astype(bool)


def combine(masks: Sequence[pd.Series], logic: str | None, index: pd.Index) -> pd.Series:
    """All rules (AND, also when unset) or any of them (OR); no rules: never."""
    logic = (logic or "AND").upper()
    if logic not in LOGICS:
        raise ValueError(f"signal_logic must be AND or OR, not {logic!r}")
    if not masks:
        return pd.Series(False, index=index)
    return reduce(operator.and_ if logic == "AND" else operator.or_, masks)


def apply_rules(
    data: pd.DataFrame,
    buy_rules: Sequence[Mapping[str, Any]] | None,
    sell_rules: Sequence[Mapping[str, Any]] | None,
    logic: str | None,
) -> pd.DataFrame:
    """The bars with the indicators the rules use and boolean ``Buy_Signal``/``Sell_Signal``.

    ``data`` needs a ``Close`` column; the result keeps every column and row of it.
    """
    buy_rules, sell_rules = list(buy_rules or []), list(sell_rules or [])
    rules = buy_rules + sell_rules
    known = [r["indicator"] for r in rules if r.get("indicator") in INDICATORS]
    values = indicator_values(data["Close"], known)
    never = pd.Series(False, index=data.index)

    def mask(rule: Mapping[str, Any]) -> pd.Series:
        return holds(values, rule) if rule.get("indicator") in INDICATORS else never

    result = data.copy()
    for name in values.columns:
        result[name] = values[name]
    result["Buy_Signal"] = combine([mask(r) for r in buy_rules], logic, data.index)
    result["Sell_Signal"] = combine([mask(r) for r in sell_rules], logic, data.index)
    result.attrs["unknown_rules"] = [dict(r) for r in rules if r.get("indicator") not in INDICATORS]
    return result


def confirmed(signal: pd.Series, candles: int | None) -> pd.Series:
    """True where the signal held on the last ``candles`` bars."""
    n = max(1, int(candles or 1))
    return signal.astype(float).rolling(n, min_periods=n).min().eq(1.0)


def ready(result: pd.DataFrame, rules: Iterable[Mapping[str, Any]]) -> bool:
    """Whether every known indicator of the rules is defined on the last bar."""
    names = list(dict.fromkeys(r["indicator"] for r in rules if r.get("indicator") in INDICATORS))
    return bool(len(result)) and not result[names].iloc[-1].isna().any()


def apply_strategy(data: pd.DataFrame, strategy: Any) -> pd.DataFrame:
    """``apply_rules`` with the rules and the logic of a saved strategy."""
    return apply_rules(data, strategy.buy_signals, strategy.sell_signals, strategy.signal_logic)


__all__ = [
    "INDICATORS",
    "LOGICS",
    "OPERATORS",
    "WARMUP_BARS",
    "apply_rules",
    "apply_strategy",
    "combine",
    "confirmed",
    "history",
    "holds",
    "indicator_values",
    "ready",
]
