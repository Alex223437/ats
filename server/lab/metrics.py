"""Performance and risk metrics of a backtest, computed from periodic returns.

Conventions
-----------
* Every metric comes from the simple return of every bar of the equity curve, flat
  bars included (a 0 % return), not from per-trade returns: the bachelor-thesis
  platform annualised per-trade returns, which mixes holding periods.
* Annualisation by ``periods_per_year`` (252 for daily bars): the mean is multiplied
  by it, the standard deviation by its square root. Growth over the sample (CAGR) is
  geometric.
* Sharpe and Sortino use the excess return over an annual rate (``risk_free``,
  ``target``) converted to a per-period rate; the standard deviation is the sample
  one (``ddof=1``).
* Sortino's downside deviation is the root mean square of the shortfalls below the
  target over *all* periods (Sortino & Price, 1994), not only over the losing ones.
* The maximum drawdown is measured from the initial capital on: a loss on the very
  first bar is a drawdown (vectorbt, for example, starts at the first bar's close).
* Calmar is CAGR / |maximum drawdown| over the whole sample, not the classic
  36-month window.
* A ratio whose denominator is zero (no variability, no drawdown) is NaN, as is any
  statistic of an empty sample.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .engine import BacktestResult

TRADING_DAYS_PER_YEAR = 252


def _returns_array(returns: pd.Series | np.ndarray) -> np.ndarray:
    values = np.asarray(returns, dtype=float)
    if values.ndim != 1:
        raise ValueError("returns must be one-dimensional")
    if np.isnan(values).any():
        raise ValueError("returns contain NaN")
    return values


def _per_period(annual_rate: float, periods_per_year: int) -> float:
    return (1 + annual_rate) ** (1 / periods_per_year) - 1


def _wealth(values: np.ndarray) -> np.ndarray:
    """Growth of one unit of capital, starting with the initial unit itself."""
    return np.concatenate(([1.0], np.cumprod(1 + values)))


def total_return(returns: pd.Series | np.ndarray) -> float:
    """Compounded return over the whole sample."""
    return float(np.prod(1 + _returns_array(returns)) - 1)


def cagr(returns: pd.Series | np.ndarray, periods_per_year: int = TRADING_DAYS_PER_YEAR) -> float:
    """Compound annual growth rate; -100 % once the capital is lost."""
    values = _returns_array(returns)
    if values.size == 0:
        return math.nan
    growth = float(np.prod(1 + values))
    if growth <= 0:
        return -1.0
    return growth ** (periods_per_year / values.size) - 1


def annualized_volatility(
    returns: pd.Series | np.ndarray, periods_per_year: int = TRADING_DAYS_PER_YEAR
) -> float:
    values = _returns_array(returns)
    if values.size < 2:
        return math.nan
    return float(values.std(ddof=1) * math.sqrt(periods_per_year))


def sharpe_ratio(
    returns: pd.Series | np.ndarray,
    periods_per_year: int = TRADING_DAYS_PER_YEAR,
    risk_free: float = 0.0,
) -> float:
    """Annualised Sharpe ratio of the excess return over ``risk_free`` (annual rate)."""
    excess = _returns_array(returns) - _per_period(risk_free, periods_per_year)
    # A constant series has no risk; its computed std is rounding noise, not zero.
    if excess.size < 2 or np.ptp(excess) == 0:
        return math.nan
    return float(excess.mean() / excess.std(ddof=1) * math.sqrt(periods_per_year))


def sortino_ratio(
    returns: pd.Series | np.ndarray,
    periods_per_year: int = TRADING_DAYS_PER_YEAR,
    target: float = 0.0,
) -> float:
    """Annualised Sortino ratio against the minimum acceptable return ``target``."""
    excess = _returns_array(returns) - _per_period(target, periods_per_year)
    if excess.size == 0:
        return math.nan
    downside = math.sqrt(float(np.mean(np.minimum(excess, 0.0) ** 2)))
    if downside == 0:
        return math.nan
    return float(excess.mean() / downside * math.sqrt(periods_per_year))


def drawdown(returns: pd.Series | np.ndarray) -> pd.Series | np.ndarray:
    """Relative distance of the equity below its running peak after every bar (<= 0)."""
    wealth = _wealth(_returns_array(returns))
    values = (wealth / np.maximum.accumulate(wealth) - 1)[1:]
    if isinstance(returns, pd.Series):
        return pd.Series(values, index=returns.index, name="drawdown")
    return values


def max_drawdown(returns: pd.Series | np.ndarray) -> float:
    """Deepest drawdown as a negative fraction (0.0 when the equity never falls)."""
    values = np.asarray(drawdown(returns), dtype=float)
    return float(min(values.min(), 0.0)) if values.size else 0.0


def max_drawdown_duration(returns: pd.Series | np.ndarray) -> int:
    """Longest run of bars spent below a previous peak (unrecovered runs count too)."""
    longest = current = 0
    for underwater in np.asarray(drawdown(returns), dtype=float) < 0:
        current = current + 1 if underwater else 0
        longest = max(longest, current)
    return longest


def calmar_ratio(
    returns: pd.Series | np.ndarray, periods_per_year: int = TRADING_DAYS_PER_YEAR
) -> float:
    deepest = max_drawdown(returns)
    if deepest == 0:
        return math.nan
    return cagr(returns, periods_per_year) / abs(deepest)


def exposure(position: pd.Series | np.ndarray) -> float:
    """Fraction of bars with an open position."""
    values = np.asarray(position)
    return float(np.mean(values != 0)) if values.size else math.nan


def trade_statistics(trades: pd.DataFrame) -> dict[str, float]:
    """Statistics of closed trades (``lab.engine`` trade table; pnl includes all costs)."""
    count = len(trades)
    if count == 0:
        return {
            "trades": 0,
            "win_rate": math.nan,
            "profit_factor": math.nan,
            "avg_trade_return": math.nan,
            "avg_win_return": math.nan,
            "avg_loss_return": math.nan,
            "avg_holding_days": math.nan,
        }
    pnl = trades["pnl"].to_numpy(dtype=float)
    trade_returns = trades["return"].to_numpy(dtype=float)
    wins, losses = pnl > 0, pnl < 0
    gross_loss = -pnl[losses].sum()
    holding = pd.to_datetime(trades["exit_time"]) - pd.to_datetime(trades["entry_time"])
    return {
        "trades": count,
        "win_rate": float(wins.mean()),
        "profit_factor": float(pnl[wins].sum() / gross_loss) if gross_loss > 0 else math.nan,
        "avg_trade_return": float(trade_returns.mean()),
        "avg_win_return": float(trade_returns[wins].mean()) if wins.any() else math.nan,
        "avg_loss_return": float(trade_returns[losses].mean()) if losses.any() else math.nan,
        "avg_holding_days": float(holding.dt.total_seconds().mean() / 86_400),
    }


def summarize_returns(
    returns: pd.Series | np.ndarray,
    periods_per_year: int = TRADING_DAYS_PER_YEAR,
    risk_free: float = 0.0,
) -> dict[str, float]:
    """Return-based metrics of any equity curve (e.g. a buy-and-hold benchmark).

    Sortino uses the risk-free rate as its minimum acceptable return.
    """
    return {
        "total_return": total_return(returns),
        "cagr": cagr(returns, periods_per_year),
        "volatility": annualized_volatility(returns, periods_per_year),
        "sharpe": sharpe_ratio(returns, periods_per_year, risk_free),
        "sortino": sortino_ratio(returns, periods_per_year, risk_free),
        "max_drawdown": max_drawdown(returns),
        "max_drawdown_bars": max_drawdown_duration(returns),
        "calmar": calmar_ratio(returns, periods_per_year),
    }


def summarize(result: BacktestResult, risk_free: float = 0.0) -> pd.Series:
    """All metrics of one backtest: return-based, exposure, trades and costs."""
    metrics = summarize_returns(result.returns, result.config.periods_per_year, risk_free)
    metrics["exposure"] = exposure(result.position)
    metrics.update(trade_statistics(result.trades))
    metrics.update({f"cost_{name}": float(value) for name, value in result.costs.items()})
    return pd.Series(metrics, dtype=float)


__all__ = [
    "TRADING_DAYS_PER_YEAR",
    "annualized_volatility",
    "cagr",
    "calmar_ratio",
    "drawdown",
    "exposure",
    "max_drawdown",
    "max_drawdown_duration",
    "sharpe_ratio",
    "sortino_ratio",
    "summarize",
    "summarize_returns",
    "total_return",
    "trade_statistics",
]
