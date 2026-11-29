"""Simulation of trading one instrument on bars, without look-ahead.

Execution model
---------------
* ``signal`` is the target position decided at the close of each bar: ``1`` long,
  ``0`` flat, ``-1`` short. A change is executed at the **open of the next bar**;
  the signal of the last bar is never executed.
* Every fill pays slippage (the fill price moves against the trade) and a
  commission (a fraction of the traded notional).
* A new position uses the whole current equity (fractional shares allowed), so
  returns compound. A reversal closes the old position and opens the new one at
  the same open.
* Stop-loss and take-profit levels are relative to the entry fill price and are
  checked against the high/low of every bar, starting with the entry bar. A bar
  that opens beyond a level exits at the open (gap). When one bar touches both
  levels the stop-loss is assumed to come first (the pessimistic choice).
* After a stop-loss or take-profit exit the position stays flat until the signal
  changes; the unchanged signal does not re-open it.
* A short position pays a borrow fee on its market value at every bar close.
* Equity is marked to market at every close. With ``close_at_end`` an open
  position is closed at the last close, including costs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from ..data.schema import validate_bars
from .config import ExecutionConfig

TRADE_COLUMNS: tuple[str, ...] = (
    "side",
    "entry_time",
    "entry_price",
    "exit_time",
    "exit_price",
    "shares",
    "pnl",
    "return",
    "exit_reason",
)
EXIT_REASONS: frozenset[str] = frozenset({"signal", "stop_loss", "take_profit", "end_of_data"})
_SIDE_NAMES = {1: "long", -1: "short"}


@dataclass(frozen=True)
class BacktestResult:
    """Outcome of one simulation.

    * ``equity`` – account value at every bar close;
    * ``returns`` – simple return of every bar (the first one against the initial capital);
    * ``position`` – side held at every bar close (-1, 0, 1);
    * ``trades`` – one row per closed trade (see ``TRADE_COLUMNS``); ``pnl`` includes
      all costs and ``return`` is the pnl relative to the equity before the entry;
    * ``costs`` – total commission, slippage and borrow fees paid.
    """

    equity: pd.Series
    returns: pd.Series
    position: pd.Series
    trades: pd.DataFrame
    costs: dict[str, float]
    config: ExecutionConfig = field(repr=False)

    @property
    def final_equity(self) -> float:
        return float(self.equity.iloc[-1]) if len(self.equity) else self.config.initial_capital

    @property
    def total_return(self) -> float:
        return self.final_equity / self.config.initial_capital - 1


def run_backtest(
    bars: pd.DataFrame, signal: pd.Series, config: ExecutionConfig | None = None
) -> BacktestResult:
    """Simulate trading ``signal`` on ``bars`` (canonical format, see ``lab.data``)."""
    config = config or ExecutionConfig()
    validate_bars(bars)
    target = _prepare_signal(signal, bars.index, config.allow_short)

    index = bars.index
    opens, highs, lows, closes = (
        bars[col].to_numpy(dtype=float) for col in ("open", "high", "low", "close")
    )
    account = _Account(config)
    equity = np.empty(len(bars))
    position = np.zeros(len(bars), dtype=np.int8)

    for i, ts in enumerate(index):
        desired = int(target[i - 1]) if i > 0 else 0
        account.on_open(i, ts, opens[i], desired)
        account.check_exit_levels(i, ts, opens[i], highs[i], lows[i])
        equity[i] = account.on_close(closes[i])
        position[i] = account.side

    if config.close_at_end and len(bars) and account.side != 0:
        account.close(len(bars) - 1, index[-1], closes[-1], "end_of_data")
        equity[-1] = account.cash
        position[-1] = 0

    equity_series = pd.Series(equity, index=index, name="equity")
    previous = equity_series.shift(1).fillna(config.initial_capital)
    returns = (equity_series / previous - 1).rename("returns")
    return BacktestResult(
        equity=equity_series,
        returns=returns,
        position=pd.Series(position, index=index, name="position"),
        trades=account.trades_frame(),
        costs=account.cost_summary(),
        config=config,
    )


def _prepare_signal(signal: pd.Series, index: pd.DatetimeIndex, allow_short: bool) -> np.ndarray:
    if not isinstance(signal, pd.Series):
        raise TypeError("signal must be a pandas Series")
    if not signal.index.equals(index):
        raise ValueError("signal must have exactly the same index as the bars")
    if signal.isna().any():
        raise ValueError("signal contains NaN; use 0 for 'no position'")
    values = signal.to_numpy(dtype=float)
    if not np.isin(values, (-1.0, 0.0, 1.0)).all():
        raise ValueError("signal values must be -1, 0 or 1")
    target = values.astype(np.int8)
    if not allow_short:
        target[target < 0] = 0
    return target


class _Account:
    """Cash, position and trade bookkeeping for one instrument."""

    def __init__(self, config: ExecutionConfig) -> None:
        self.config = config
        self.commission_rate = config.costs.commission_rate
        self.slippage_rate = config.costs.slippage_rate
        self.borrow_per_bar = config.costs.borrow_rate_per_year / config.periods_per_year

        self.cash = config.initial_capital
        self.shares = 0.0  # signed: negative for a short position
        self.side = 0
        self.blocked_side: int | None = None  # side stopped out, waiting for a new signal

        self.entry: dict[str, Any] = {}
        self.trades: list[dict[str, Any]] = []
        self.commission_paid = 0.0
        self.slippage_paid = 0.0
        self.borrow_paid = 0.0

    # -- events ---------------------------------------------------------------

    def on_open(self, i: int, ts: pd.Timestamp, open_price: float, desired: int) -> None:
        if self.blocked_side is not None:
            if desired == self.blocked_side:
                desired = 0
            else:
                self.blocked_side = None

        if desired == self.side:
            return
        if self.side != 0:
            self.close(i, ts, open_price, "signal")
        if desired != 0 and self.cash > 0:
            self.open(i, ts, open_price, desired)

    def check_exit_levels(
        self, i: int, ts: pd.Timestamp, open_price: float, high: float, low: float
    ) -> None:
        if self.side == 0:
            return
        # A position opened at this bar's open cannot gap; one held from earlier can.
        hit = self._find_level_hit(open_price, high, low, gap_possible=self.entry["index"] < i)
        if hit is None:
            return
        price, reason = hit
        stopped_side = self.side
        self.close(i, ts, price, reason)
        self.blocked_side = stopped_side

    def on_close(self, close_price: float) -> float:
        if self.side == -1 and self.borrow_per_bar:
            fee = abs(self.shares) * close_price * self.borrow_per_bar
            self.cash -= fee
            self.borrow_paid += fee
        return self.cash + self.shares * close_price

    # -- fills ----------------------------------------------------------------

    def open(self, i: int, ts: pd.Timestamp, reference_price: float, side: int) -> None:
        fill = reference_price * (1 + side * self.slippage_rate)
        equity_before = self.cash  # flat, so equity equals cash
        notional = equity_before / (1 + self.commission_rate)
        shares = notional / fill
        commission = notional * self.commission_rate

        self.cash += -side * notional - commission
        self.shares = side * shares
        self.side = side
        self.commission_paid += commission
        self.slippage_paid += shares * abs(fill - reference_price)
        self.entry = {
            "index": i,
            "time": ts,
            "price": fill,
            "shares": shares,
            "equity": equity_before,
        }

    def close(self, i: int, ts: pd.Timestamp, reference_price: float, reason: str) -> None:
        side, shares = self.side, abs(self.shares)
        fill = reference_price * (1 - side * self.slippage_rate)
        notional = shares * fill
        commission = notional * self.commission_rate

        self.cash += side * notional - commission
        self.commission_paid += commission
        self.slippage_paid += shares * abs(fill - reference_price)

        pnl = self.cash - self.entry["equity"]
        self.trades.append(
            {
                "side": _SIDE_NAMES[side],
                "entry_time": self.entry["time"],
                "entry_price": self.entry["price"],
                "exit_time": ts,
                "exit_price": fill,
                "shares": shares,
                "pnl": pnl,
                "return": pnl / self.entry["equity"],
                "exit_reason": reason,
            }
        )
        self.shares = 0.0
        self.side = 0
        self.entry = {}

    # -- helpers --------------------------------------------------------------

    def _find_level_hit(
        self, open_price: float, high: float, low: float, *, gap_possible: bool
    ) -> tuple[float, str] | None:
        """Return ``(exit reference price, reason)`` if a stop or target is reached."""
        entry_price, side = self.entry["price"], self.side
        sl, tp = self.config.stop_loss, self.config.take_profit
        stop = entry_price * (1 - side * sl) if sl is not None else None
        take = entry_price * (1 + side * tp) if tp is not None else None

        if gap_possible:
            if stop is not None and self._reached(open_price, stop, adverse=True):
                return open_price, "stop_loss"
            if take is not None and self._reached(open_price, take, adverse=False):
                return open_price, "take_profit"

        # Order inside the bar is unknown: the stop is checked first (pessimistic).
        adverse_extreme, favourable_extreme = (low, high) if side == 1 else (high, low)
        if stop is not None and self._reached(adverse_extreme, stop, adverse=True):
            return stop, "stop_loss"
        if take is not None and self._reached(favourable_extreme, take, adverse=False):
            return take, "take_profit"
        return None

    def _reached(self, price: float, level: float, *, adverse: bool) -> bool:
        """Whether ``price`` reached ``level`` moving against (or with) the position."""
        moves_down = (self.side == 1) == adverse
        return price <= level if moves_down else price >= level

    def trades_frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.trades, columns=list(TRADE_COLUMNS))

    def cost_summary(self) -> dict[str, float]:
        costs = {
            "commission": self.commission_paid,
            "slippage": self.slippage_paid,
            "borrow": self.borrow_paid,
        }
        costs["total"] = sum(costs.values())
        return costs
