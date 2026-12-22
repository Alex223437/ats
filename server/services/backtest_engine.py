"""Backtest of saved strategies on ``lab.engine``, compared with buy-and-hold.

Every strategy of a request trades the same ticker over the same days with the same
costs, so the results are comparable:

* Signals: rule strategies through ``services.rule_engine`` on bars of their own
  timeframe, with ``confirmation_candles`` as in the automation; the network of the
  bachelor thesis ("ml_tf") through its own predictor on hourly bars.
* Execution: a signal of a bar's close is filled at the open of the next bar with
  slippage; stop-loss and take-profit act inside the bar; profits compound.
* Prices are adjusted for splits and dividends (an unadjusted 4:1 split reads as a 75 %
  loss). Daily bars come from the consolidated feed (SIP), intraday bars from IEX, the
  feed of the automation. The running day is left out: its bar is not final.
* Metrics: every equity curve is reduced to one value per trading day, so a one-minute
  and a daily strategy have the same Sharpe ratio definition (``lab.metrics``).
* Comparison: buy-and-hold of the ticker, executed by the same engine, and the bootstrap
  test of the Sharpe ratio difference with Holm over the request (``lab.stats``).

A sell signal closes a long position; it opens a short one only with ``allow_short``
(the broker refuses shorts for orders in dollars). When both sides signal, the buy wins,
as in the automation.
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np
import pandas as pd

from lab import metrics, stats
from lab.data import AlpacaBarSource, BarRequest, BarSource
from lab.engine import CostModel, ExecutionConfig, run_backtest
from services.rule_engine import apply_strategy, history

BENCHMARK = "buy_and_hold"
MARKET_TZ = "America/New_York"
SLIPPAGE_BPS = 5.0
BORROW_BPS = 100.0
MAX_STRATEGIES = 4
MAX_TRADES = 500
MAX_POINTS = 600

# Alpaca's name, feed, bars a year (for the borrow fee) and the longest period in days:
# minute bars of years are millions of rows and dozens of pages.
TIMEFRAMES: dict[str, tuple[str, str, int, int | None]] = {
    "1Min": ("1Min", "iex", 252 * 390, 92),
    "5Min": ("5Min", "iex", 252 * 78, 366),
    "1H": ("1Hour", "iex", 252 * 7, 1_900),
    "1D": ("1Day", "sip", 252, None),
}

# The network's own exits and confidence threshold (ai_model.strategies).
ML_STOP_LOSS, ML_TAKE_PROFIT, ML_MIN_CONFIDENCE = 0.005, 0.01, 0.4

Predictor = Callable[[str, int, pd.DataFrame], pd.DataFrame]


class BacktestError(ValueError):
    """The request cannot be backtested; the message is for the user."""


def target_positions(buy: pd.Series, sell: pd.Series, allow_short: bool) -> pd.Series:
    """Position held after each bar: a buy goes one step up, a sell one step down.

    Short -> flat -> long: a buy closes a short position before a later one opens a long.
    """
    floor = -1 if allow_short else 0
    position, held = 0, np.zeros(len(buy))
    for i, (b, s) in enumerate(zip(buy.to_numpy(bool), sell.to_numpy(bool), strict=True)):
        if b:
            position = min(position + 1, 1)
        elif s:
            position = max(position - 1, floor)
        held[i] = position
    return pd.Series(held, index=buy.index)


def confirmed(signal: pd.Series, candles: int | None) -> pd.Series:
    """True where the signal held on the last ``candles`` bars (as the automation asks)."""
    n = max(1, int(candles or 1))
    return signal.astype(float).rolling(n, min_periods=n).min().eq(1.0)


def daily_returns(equity: pd.Series, days: pd.Index, initial: float) -> pd.Series:
    """Returns per trading day from the last equity of each day; idle days are flat."""
    by_day = equity.groupby(equity.index.tz_convert(MARKET_TZ).date).last()
    by_day = by_day.reindex(days).ffill().fillna(initial)
    return by_day / by_day.shift(1).fillna(initial) - 1


def _platform_columns(bars: pd.DataFrame) -> pd.DataFrame:
    return bars.rename(columns=str.capitalize)


def _exits(strategy: Any, notes: list[str]) -> tuple[float | None, float | None]:
    """Stop-loss and take-profit as fractions of the entry price."""
    stop, take = strategy.stop_loss or None, strategy.take_profit or None
    if not (stop or take):
        return None, None
    if strategy.sl_tp_is_percent is False:
        notes.append(
            "Stop loss and take profit in dollars are not simulated; "
            "set them in percent to test them."
        )
        return None, None
    if stop is not None and stop >= 100:
        stop = None
    notes.append(
        "After a stop loss or take profit it waits for the opposite signal before re-entering."
    )
    return (stop / 100 if stop else None), (take / 100 if take else None)


class _Run:
    """One request: the window, the bars loaded so far and the costs."""

    def __init__(self, ticker, start, end, source, costs, allow_short):
        self.ticker, self.start, self.end = ticker, start, end
        self.source, self.costs, self.allow_short = source, costs, allow_short
        self._bars: dict[tuple[str, str], pd.DataFrame] = {}

    def bars(self, timeframe: str, adjustment: str = "all") -> pd.DataFrame:
        """Bars with the indicators' warm-up before the start."""
        key = (timeframe, adjustment)
        if key not in self._bars:
            name, feed, _, _ = TIMEFRAMES[timeframe]
            self._bars[key] = self.source.get_bars(
                BarRequest(
                    self.ticker, self.start - history(timeframe), self.end, name, adjustment, feed
                )
            )
        return self._bars[key]

    def in_window(self, bars: pd.DataFrame) -> pd.DataFrame:
        return bars[bars.index.tz_convert(MARKET_TZ).date >= self.start]

    def simulate(self, bars, target, timeframe, stop=None, take=None):
        window = self.in_window(bars)
        if window.empty:
            raise BacktestError("No prices for this ticker and period.")
        config = ExecutionConfig(
            costs=self.costs,
            stop_loss=stop,
            take_profit=take,
            allow_short=self.allow_short,
            periods_per_year=TIMEFRAMES[timeframe][2],
        )
        return run_backtest(window, target.loc[window.index], config)


def _check_period(timeframe: str, start: dt.date, end: dt.date) -> None:
    if timeframe not in TIMEFRAMES:
        raise BacktestError(f"Unknown candle size {timeframe}.")
    limit = TIMEFRAMES[timeframe][3]
    if limit is not None and (end - start).days > limit:
        raise BacktestError(
            f"With {timeframe} candles the period can be at most {limit} days long."
        )


def _rule_backtest(run: _Run, strategy: Any, notes: list[str]):
    timeframe = strategy.default_timeframe or "1H"
    _check_period(timeframe, run.start, run.end)
    bars = run.bars(timeframe)
    signals = apply_strategy(_platform_columns(bars), strategy)
    if signals.attrs["unknown_rules"]:
        notes.append("A rule on an indicator that is no longer supported never holds.")
    target = target_positions(
        confirmed(signals["Buy_Signal"], strategy.confirmation_candles),
        confirmed(signals["Sell_Signal"], strategy.confirmation_candles),
        run.allow_short,
    )
    stop, take = _exits(strategy, notes)
    return timeframe, run.simulate(bars, target, timeframe, stop, take)


def _default_predictor(ticker: str, user_id: int, bars: pd.DataFrame) -> pd.DataFrame:
    from ai_model.predictors.predict_signals_batch import predict_signals_batch  # TensorFlow

    return predict_signals_batch(ticker=ticker, user_id=user_id, df=bars)


def _network_backtest(run: _Run, strategy: Any, user_id: int, predictor: Predictor, notes):
    _check_period("1H", run.start, run.end)
    trained = strategy.training_from_date, strategy.training_to_date
    if all(trained) and trained[0] <= run.end and trained[1] >= run.start:
        notes.append(
            f"This network was trained on {trained[0]} to {trained[1]}, which overlaps this "
            "period: it has seen part of the answers, so the result is too good to trust."
        )
    bars = run.bars("1H")
    try:
        # The network learned unadjusted prices; the trades run on adjusted ones.
        predictions = predictor(run.ticker, user_id, _platform_columns(run.bars("1H", "raw")))
    except FileNotFoundError as exc:
        raise BacktestError(f"No network is trained for {run.ticker} yet.") from exc
    sure = predictions[predictions["confidence"] >= ML_MIN_CONFIDENCE]["signal"].str.lower()
    signal = sure[~sure.index.duplicated()].reindex(bars.index)
    target = target_positions(signal.eq("buy"), signal.eq("sell"), run.allow_short)
    return "1H", run.simulate(bars, target, "1H", ML_STOP_LOSS, ML_TAKE_PROFIT)


def _metrics(returns: pd.Series, result) -> dict[str, float]:
    return {
        **metrics.summarize_returns(returns, 252),
        "exposure": metrics.exposure(result.position),
        **metrics.trade_statistics(result.trades),
        "cost": result.costs["total"] / result.config.initial_capital,
    }


def _trades(trades: pd.DataFrame) -> list[dict[str, Any]]:
    return [
        {
            "side": row["side"],
            "entry_time": row["entry_time"].isoformat(),
            "entry_price": row["entry_price"],
            "exit_time": row["exit_time"].isoformat(),
            "exit_price": row["exit_price"],
            "return": row["return"],
            "exit_reason": row["exit_reason"],
        }
        for row in trades.tail(MAX_TRADES).to_dict("records")
    ]


def _curve(returns: pd.DataFrame) -> list[dict[str, Any]]:
    """Growth of every column since the start; at most ``MAX_POINTS`` points."""
    growth = (1 + returns).cumprod() - 1
    step = max(1, math.ceil(len(growth) / MAX_POINTS))
    keep = sorted({*range(0, len(growth), step), len(growth) - 1})
    return [
        {"date": day.isoformat(), **{k: round(float(v), 6) for k, v in row.items()}}
        for day, row in growth.iloc[keep].iterrows()
    ]


def compare(
    strategies: Sequence[Any],
    ticker: str,
    start: dt.date,
    end: dt.date,
    user_id: int,
    allow_short: bool = False,
    slippage_bps: float = SLIPPAGE_BPS,
    source: BarSource | None = None,
    predictor: Predictor = _default_predictor,
    today: dt.date | None = None,
) -> dict[str, Any]:
    """Backtest the strategies on one ticker and compare them with buy-and-hold.

    A strategy that cannot be tested (too long a period for its candles, no trained
    network) is returned with its ``error`` and does not stop the others.
    """
    if not strategies:
        raise BacktestError("Pick at least one strategy.")
    if len(strategies) > MAX_STRATEGIES:
        raise BacktestError(f"Compare at most {MAX_STRATEGIES} strategies at once.")
    today = today or pd.Timestamp.now(tz=MARKET_TZ).date()
    end = min(end, today - dt.timedelta(days=1))
    if start >= end:
        raise BacktestError("The period has to start before it ends.")

    costs = CostModel(slippage_bps=slippage_bps, borrow_bps_per_year=BORROW_BPS)
    run = _Run(ticker, start, end, source or AlpacaBarSource(), costs, allow_short)
    market = run.bars("1D")
    hold = run.simulate(market, pd.Series(1.0, index=market.index), "1D")
    capital = hold.config.initial_capital
    days = pd.Index(hold.equity.index.tz_convert(MARKET_TZ).date)
    returns = {BENCHMARK: daily_returns(hold.equity, days, capital)}
    benchmark = {"metrics": _metrics(returns[BENCHMARK], hold)}

    rows = []
    for strategy in strategies:
        key, notes = str(strategy.id), []
        row: dict[str, Any] = {"id": strategy.id, "title": strategy.title, "notes": notes}
        try:
            if strategy.strategy_type == "ml_tf":
                timeframe, result = _network_backtest(run, strategy, user_id, predictor, notes)
            else:
                timeframe, result = _rule_backtest(run, strategy, notes)
        except ValueError as exc:
            rows.append({**row, "error": str(exc)})
            continue
        returns[key] = daily_returns(result.equity, days, capital)
        rows.append(
            {
                **row,
                "timeframe": timeframe,
                "metrics": _metrics(returns[key], result),
                "trades": _trades(result.trades),
            }
        )

    frame = pd.DataFrame(returns)
    test = None
    if len(frame.columns) > 1 and len(frame) >= stats.MIN_COMPARISON_DAYS:
        test = stats.compare_sharpe(frame, BENCHMARK)
        for row in rows:
            row["comparison"] = test["strategies"].pop(str(row["id"]), None)
        test.pop("strategies")
    return stats.strict_json(
        {
            "ticker": ticker,
            "first_day": days[0].isoformat(),
            "last_day": days[-1].isoformat(),
            "days": len(days),
            "assumptions": {
                "slippage_bps": slippage_bps,
                "borrow_bps_per_year": BORROW_BPS,
                "allow_short": allow_short,
            },
            "benchmark": benchmark,
            "strategies": rows,
            "curve": _curve(frame),
            "test": test,
        }
    )
