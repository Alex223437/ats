"""Metrics on hand-computed examples, edge cases and an engine run."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from lab import metrics
from lab.engine import CostModel, ExecutionConfig, run_backtest

P = 252  # periods per year (daily bars)


def series(values, start="2024-01-02"):
    index = pd.DatetimeIndex(pd.date_range(start, periods=len(values), freq="D", tz="UTC"))
    return pd.Series(values, index=index, dtype=float)


# --- returns, growth, volatility -------------------------------------------------


def test_total_return_compounds():
    assert metrics.total_return([0.10, -0.05, 0.02]) == pytest.approx(1.10 * 0.95 * 1.02 - 1)


def test_cagr_annualizes_geometrically():
    # 252 days of +0.1 % is exactly one year of growth.
    assert metrics.cagr([0.001] * P) == pytest.approx(1.001**252 - 1)
    # Half a year of +0.1 % per day: (1.001^126)^(252/126) - 1, the same annual rate.
    assert metrics.cagr([0.001] * 126) == pytest.approx(1.001**252 - 1)


def test_cagr_after_total_loss_is_minus_one():
    assert metrics.cagr([0.5, -1.0, 0.1]) == -1.0


def test_volatility_uses_sample_std():
    # mean 0.01, deviations +-0.01 -> sample variance 4 * 0.0001 / 3
    expected = math.sqrt(4 * 0.0001 / 3) * math.sqrt(P)
    assert metrics.annualized_volatility([0.02, 0.0, 0.02, 0.0]) == pytest.approx(expected)


# --- Sharpe and Sortino ----------------------------------------------------------


def test_sharpe_hand_computed():
    expected = 0.01 / math.sqrt(4 * 0.0001 / 3) * math.sqrt(P)
    assert metrics.sharpe_ratio([0.02, 0.0, 0.02, 0.0]) == pytest.approx(expected)


def test_sharpe_subtracts_the_per_period_risk_free_rate():
    returns = [0.02, 0.0, 0.02, 0.0]
    rf = 1.05 ** (1 / P) - 1
    expected = (0.01 - rf) / math.sqrt(4 * 0.0001 / 3) * math.sqrt(P)
    assert metrics.sharpe_ratio(returns, risk_free=0.05) == pytest.approx(expected)


def test_sharpe_is_invariant_to_leverage_without_risk_free_rate():
    rng = np.random.default_rng(1)
    returns = rng.normal(0.0005, 0.01, 500)
    assert metrics.sharpe_ratio(3 * returns) == pytest.approx(metrics.sharpe_ratio(returns))


def test_sortino_downside_deviation_over_all_periods():
    # mean 0.005; shortfalls 0.01 and 0.02 over 4 periods -> sqrt(0.0005 / 4)
    expected = 0.005 / math.sqrt(0.0005 / 4) * math.sqrt(P)
    assert metrics.sortino_ratio([0.03, -0.01, 0.02, -0.02]) == pytest.approx(expected)


@pytest.mark.parametrize(
    "fn", [metrics.sharpe_ratio, metrics.sortino_ratio, metrics.annualized_volatility, metrics.cagr]
)
def test_statistics_of_an_empty_sample_are_nan(fn):
    assert math.isnan(fn([]))


@pytest.mark.parametrize("fn", [metrics.sharpe_ratio, metrics.annualized_volatility])
def test_sample_deviation_needs_two_periods(fn):
    assert math.isnan(fn([0.01]))


def test_ratios_without_variability_or_downside_are_nan():
    assert math.isnan(metrics.sharpe_ratio([0.01] * 10))
    assert math.isnan(metrics.sortino_ratio([0.01, 0.02, 0.0]))


# --- drawdown ---------------------------------------------------------------------


def test_drawdown_series_and_maximum():
    returns = series([0.10, -0.20, 0.05, 0.30])
    # wealth 1.1, 0.88, 0.924, 1.2012; peak 1.1 until the last bar
    dd = metrics.drawdown(returns)
    assert list(dd.index) == list(returns.index)
    assert dd.tolist() == pytest.approx([0.0, 0.88 / 1.1 - 1, 0.924 / 1.1 - 1, 0.0])
    assert metrics.max_drawdown(returns) == pytest.approx(-0.2)
    assert metrics.max_drawdown_duration(returns) == 2


def test_drawdown_counts_from_the_initial_capital():
    # A loss on the first bar is a drawdown from the initial capital.
    assert metrics.max_drawdown([-0.10, 0.05]) == pytest.approx(-0.10)
    assert metrics.max_drawdown_duration([-0.10, 0.05]) == 2


def test_unrecovered_drawdown_lasts_until_the_end():
    assert metrics.max_drawdown_duration([0.10, -0.20, 0.05, 0.01, 0.01]) == 4


def test_no_drawdown():
    assert metrics.max_drawdown([0.01, 0.0, 0.02]) == 0.0
    assert metrics.max_drawdown_duration([0.01, 0.0, 0.02]) == 0
    assert metrics.max_drawdown([]) == 0.0


def test_calmar_is_cagr_over_max_drawdown():
    returns = [0.10, -0.20, 0.05, 0.30]
    assert metrics.calmar_ratio(returns) == pytest.approx(metrics.cagr(returns) / 0.2)
    assert math.isnan(metrics.calmar_ratio([0.01, 0.02]))


# --- trades and exposure -----------------------------------------------------------


def trades_table(pnl, returns, days):
    entry = pd.Timestamp("2024-01-02", tz="UTC")
    return pd.DataFrame(
        {
            "side": "long",
            "entry_time": [entry] * len(pnl),
            "exit_time": [entry + pd.Timedelta(days=d) for d in days],
            "pnl": pnl,
            "return": returns,
        }
    )


def test_trade_statistics():
    stats = metrics.trade_statistics(
        trades_table([100.0, -50.0, 30.0, -20.0], [0.01, -0.005, 0.003, -0.002], [1, 3, 2, 6])
    )
    assert stats["trades"] == 4
    assert stats["win_rate"] == 0.5
    assert stats["profit_factor"] == pytest.approx(130 / 70)
    assert stats["avg_trade_return"] == pytest.approx(0.0015)
    assert stats["avg_win_return"] == pytest.approx(0.0065)
    assert stats["avg_loss_return"] == pytest.approx(-0.0035)
    assert stats["avg_holding_days"] == pytest.approx(3.0)


def test_trade_statistics_without_losses_or_trades():
    no_losses = metrics.trade_statistics(trades_table([10.0], [0.001], [1]))
    assert math.isnan(no_losses["profit_factor"])
    assert math.isnan(no_losses["avg_loss_return"])
    empty = metrics.trade_statistics(trades_table([], [], []))
    assert empty["trades"] == 0
    assert math.isnan(empty["win_rate"])


def test_exposure():
    assert metrics.exposure([0, 1, 1, 0, -1]) == pytest.approx(0.6)
    assert math.isnan(metrics.exposure([]))


# --- validation and the engine -----------------------------------------------------


def test_invalid_returns_are_refused():
    with pytest.raises(ValueError, match="NaN"):
        metrics.sharpe_ratio([0.01, math.nan])
    with pytest.raises(ValueError, match="one-dimensional"):
        metrics.total_return(np.zeros((2, 2)))


def test_summarize_backtest(make_bars):
    bars = make_bars(60, seed=3)
    signal = pd.Series(np.where(np.arange(60) % 20 < 10, 1, -1), index=bars.index)
    config = ExecutionConfig(costs=CostModel(commission_bps=10, slippage_bps=5))
    result = run_backtest(bars, signal, config)

    summary = metrics.summarize(result)

    assert summary["total_return"] == pytest.approx(result.total_return)
    assert summary["trades"] == len(result.trades)
    assert summary["exposure"] == pytest.approx((result.position != 0).mean())
    assert summary["sharpe"] == pytest.approx(metrics.sharpe_ratio(result.returns))
    assert summary["cost_total"] == pytest.approx(result.costs["total"])
    assert summary["max_drawdown"] <= 0


def test_returns_reproduce_the_equity_curve(make_bars):
    """The metrics rely on returns describing the whole equity path, initial capital included."""
    bars = make_bars(40, seed=5)
    signal = pd.Series(np.where(np.arange(40) % 8 < 4, 1, 0), index=bars.index)
    result = run_backtest(bars, signal, ExecutionConfig(initial_capital=10_000))
    rebuilt = 10_000 * np.cumprod(1 + result.returns.to_numpy())
    assert rebuilt == pytest.approx(result.equity.to_numpy())
