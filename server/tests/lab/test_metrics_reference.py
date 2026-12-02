"""Differential test: lab.metrics against vectorbt's returns accessor.

Runs only where vectorbt is installed (CI job "reference", requirements-reference.txt).
Setting REQUIRE_REFERENCE=1 turns a missing vectorbt into a failure instead of a skip.

vectorbt measures the drawdown from the first bar's close, lab.metrics from the
initial capital; the drawdown-based comparisons therefore start the vectorbt
series with a 0 % return (the initial capital), which makes the two definitions equal.
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd
import pytest

from lab import metrics
from lab.engine import CostModel, ExecutionConfig, run_backtest

if os.getenv("REQUIRE_REFERENCE") == "1":
    import vectorbt as vbt
else:
    vbt = pytest.importorskip("vectorbt")

pytestmark = pytest.mark.filterwarnings("ignore")

P = 252
RTOL = 1e-12


def random_returns(n: int, seed: int) -> pd.Series:
    rng = np.random.default_rng(seed)
    index = pd.date_range("2020-01-01", periods=n, freq="D")
    return pd.Series(rng.normal(0.0004, 0.015, n), index=index)


def accessor(returns: pd.Series):
    return returns.vbt.returns(freq="1D", year_freq=f"{P}D")


def with_initial_capital(returns: pd.Series) -> pd.Series:
    start = returns.index[0] - pd.Timedelta(days=1)
    return pd.concat([pd.Series([0.0], index=[start]), returns])


@pytest.mark.parametrize("seed", range(5))
def test_return_metrics_match_vectorbt(seed):
    returns = random_returns(750, seed)
    ref = accessor(returns)
    assert metrics.total_return(returns) == pytest.approx(ref.total(), rel=RTOL)
    assert metrics.cagr(returns, P) == pytest.approx(ref.annualized(), rel=RTOL)
    assert metrics.annualized_volatility(returns, P) == pytest.approx(
        ref.annualized_volatility(), rel=RTOL
    )
    assert metrics.sharpe_ratio(returns, P) == pytest.approx(ref.sharpe_ratio(), rel=RTOL)
    assert metrics.sortino_ratio(returns, P) == pytest.approx(ref.sortino_ratio(), rel=RTOL)


@pytest.mark.parametrize("seed", range(5))
def test_drawdown_metrics_match_vectorbt(seed):
    returns = random_returns(750, seed)
    ref = accessor(with_initial_capital(returns))
    assert metrics.max_drawdown(returns) == pytest.approx(ref.max_drawdown(), rel=RTOL)
    ref_dd = ref.drawdown().to_numpy()[1:]
    assert np.asarray(metrics.drawdown(returns)) == pytest.approx(ref_dd, rel=RTOL, abs=1e-15)


@pytest.mark.parametrize("seed", range(5))
def test_calmar_matches_vectorbt_when_the_first_bar_gains(seed):
    returns = random_returns(750, seed)
    returns.iloc[0] = abs(returns.iloc[0])  # then both drawdown definitions agree
    assert metrics.calmar_ratio(returns, P) == pytest.approx(
        accessor(returns).calmar_ratio(), rel=RTOL
    )


def test_backtest_summary_matches_vectorbt(make_bars):
    bars = make_bars(400, seed=11)
    signal = pd.Series(np.where(np.arange(400) % 30 < 18, 1, -1), index=bars.index)
    result = run_backtest(
        bars, signal, ExecutionConfig(costs=CostModel(commission_bps=10, slippage_bps=5))
    )
    returns = pd.Series(result.returns.to_numpy(), index=pd.date_range("2020-01-01", periods=400))
    ref = accessor(returns)
    summary = metrics.summarize(result)
    assert summary["sharpe"] == pytest.approx(ref.sharpe_ratio(), rel=RTOL)
    assert summary["sortino"] == pytest.approx(ref.sortino_ratio(), rel=RTOL)
    assert summary["max_drawdown"] == pytest.approx(
        accessor(with_initial_capital(returns)).max_drawdown(), rel=RTOL
    )
