"""Strategies: rules, learned classifiers, causality and the training cutoff."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from lab import models
from lab.engine import ExecutionConfig, run_backtest
from lab.features import rsi
from lab.labels import forward_return


@pytest.fixture(scope="module")
def market(momentum_market):
    return {f"S{i}": momentum_market(2_500, seed=i) for i in range(3)}


CUTOFF = 1_499  # bar position: training uses bars up to here, the rest is out of sample


def out_of_sample_accuracy(strategy, bars):
    probability = strategy.probability_up(bars).iloc[CUTOFF + 1 :]
    actual = forward_return(bars, strategy.horizon).iloc[CUTOFF + 1 :]
    known = probability.notna() & actual.notna()
    return float(((probability[known] >= 0.5) == (actual[known] > 0)).mean())


# --- rules ---------------------------------------------------------------------------


def test_buy_and_hold_is_always_long(market):
    assert models.BuyAndHold().signal(market["S0"]).eq(1.0).all()


def test_sma_crossover_follows_the_trend(momentum_market):
    down_then_up = np.r_[np.linspace(200, 100, 300), np.linspace(100, 300, 300)]
    bars = momentum_market(600, seed=1)
    bars[["open", "high", "low", "close"]] = np.c_[
        down_then_up, down_then_up * 1.01, down_then_up * 0.99, down_then_up
    ]
    signal = models.SmaCrossover(50, 200).signal(bars)
    assert signal.iloc[:199].eq(0).all()  # no slow average yet
    assert signal.iloc[250:300].eq(0).all()  # falling market
    assert signal.iloc[-50:].eq(1).all()  # rising market
    with pytest.raises(ValueError):
        models.SmaCrossover(200, 50)


def _with_closes(bars: pd.DataFrame, closes: np.ndarray) -> pd.DataFrame:
    bars = bars.iloc[: len(closes)].copy()
    bars[["open", "high", "low", "close"]] = np.c_[closes, closes * 1.01, closes * 0.99, closes]
    return bars


def test_time_series_momentum_follows_the_twelve_month_return(momentum_market):
    up_then_down = np.r_[np.linspace(100, 200, 400), np.linspace(200, 100, 400)]
    bars = _with_closes(momentum_market(800, seed=1), up_then_down)
    signal = models.TimeSeriesMomentum(252).signal(bars)
    assert signal.iloc[:252].eq(0).all()  # no 12-month history yet
    assert signal.iloc[252:400].eq(1).all()  # rising market
    assert signal.iloc[652:].eq(0).all()  # 252 bars into the fall: below a year ago
    assert signal.name == "tsmom_252"
    with pytest.raises(ValueError):
        models.TimeSeriesMomentum(0)


def test_rsi_reversion_holds_from_oversold_to_overbought(momentum_market):
    path = np.r_[np.linspace(100, 70, 50), np.linspace(70, 100, 50), np.linspace(100, 70, 50)]
    bars = _with_closes(momentum_market(150, seed=2), path)
    signal = models.RsiReversion(14, 30, 70).signal(bars)
    value = 100 * rsi(bars["close"], 14)
    assert value.iloc[:14].isna().all() and signal.iloc[:14].eq(0).all()  # warm-up -> flat
    assert signal.iloc[14:50].eq(1).all()  # oversold in the fall -> long
    exit_bar = int(np.flatnonzero((value > 70).to_numpy())[0])
    assert 50 < exit_bar < 100 and signal.iloc[50:exit_bar].eq(1).all()  # held while rising
    assert signal.iloc[exit_bar:100].eq(0).all()  # overbought -> flat
    assert signal.iloc[-10:].eq(1).all()  # oversold again
    assert signal.name == "rsi_14_30_70"
    with pytest.raises(ValueError):
        models.RsiReversion(14, 70, 30)


@pytest.mark.parametrize("rule", models.rules(), ids=lambda r: r.name)
def test_rule_signal_at_a_bar_never_depends_on_later_bars(market, rule):
    bars = market["S1"]
    full = rule.signal(bars)
    assert set(full.unique()) <= {0.0, 1.0}
    for cut in (100, 300, 1_800):
        pd.testing.assert_series_equal(rule.signal(bars.iloc[:cut]), full.iloc[:cut])


def test_rules_are_listed_for_rebuilding():
    assert [r.name for r in models.rules()] == [
        "buy_and_hold",
        "sma_50_200",
        "tsmom_252",
        "rsi_14_30_70",
    ]
    assert set(models.RULES) == {type(r).__name__ for r in models.rules()}


# --- learned strategies ----------------------------------------------------------------


@pytest.mark.parametrize("factory", [models.logistic_regression, models.gradient_boosting])
def test_classifier_learns_a_planted_pattern_out_of_sample(market, factory, momentum_market):
    strategy = factory().fit(market, end=market["S0"].index[CUTOFF])
    # AR(1) with phi = 0.4: the best possible sign accuracy is about 0.63.
    assert out_of_sample_accuracy(strategy, momentum_market(2_500, seed=99)) > 0.58
    assert strategy.training_rows_ == 3 * (CUTOFF + 1 - 199 - 2)


@pytest.mark.parametrize("factory", [models.logistic_regression, models.gradient_boosting])
def test_signal_at_a_bar_never_depends_on_later_bars(market, factory):
    strategy = factory().fit(market, end=market["S0"].index[CUTOFF])
    bars = market["S1"]
    full = strategy.signal(bars)
    for cut in (300, 1_800, 2_400):
        pd.testing.assert_series_equal(strategy.signal(bars.iloc[:cut]), full.iloc[:cut])


def test_fit_sees_no_bar_after_the_cutoff(market, momentum_market):
    end = market["S0"].index[CUTOFF]
    rewritten = {s: b.copy() for s, b in market.items()}
    for bars in rewritten.values():
        bars.iloc[CUTOFF + 1 :, :4] *= 2.0  # a different future
    a = models.logistic_regression().fit(market, end=end)
    b = models.logistic_regression().fit(rewritten, end=end)
    probe = momentum_market(400, seed=7)
    pd.testing.assert_series_equal(a.probability_up(probe), b.probability_up(probe))


def test_fits_are_reproducible(market):
    end = market["S0"].index[CUTOFF]
    probe = market["S2"]
    first = models.gradient_boosting().fit(market, end=end).probability_up(probe)
    second = models.gradient_boosting().fit(market, end=end).probability_up(probe)
    pd.testing.assert_series_equal(first, second)


def test_entry_threshold_and_short_side(market):
    strategy = models.logistic_regression(entry=0.52, allow_short=True)
    strategy.fit(market, end=market["S0"].index[CUTOFF])
    bars = market["S1"]
    p = strategy.probability_up(bars)
    signal = strategy.signal(bars)
    assert set(signal.unique()) <= {-1.0, 0.0, 1.0}
    assert signal[p >= 0.52].eq(1).all()
    assert signal[p <= 0.48].eq(-1).all()
    assert signal[(p > 0.48) & (p < 0.52)].eq(0).all()
    assert signal[p.isna()].eq(0).all() and p.isna().sum() == 199  # warm-up -> flat


def test_unfitted_or_untrainable_strategies_are_refused(market):
    with pytest.raises(RuntimeError, match="not fitted"):
        models.logistic_regression().signal(market["S0"])
    with pytest.raises(ValueError, match="not enough training data"):
        models.logistic_regression().fit(market, end=market["S0"].index[100])


def test_strategy_runs_through_the_engine(market):
    strategy = models.logistic_regression().fit(market, end=market["S0"].index[CUTOFF])
    test_bars = market["S1"].iloc[CUTOFF + 1 :]
    result = run_backtest(test_bars, strategy.signal(test_bars), ExecutionConfig())
    assert len(result.trades) > 10
    description = strategy.describe()
    assert description["training_rows"] == strategy.training_rows_
    assert description["trained_until"].startswith(str(market["S0"].index[CUTOFF].date()))
