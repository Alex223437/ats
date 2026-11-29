"""Differential test: lab.engine against vectorbt, an independent implementation.

Runs only where vectorbt is installed (CI job "reference", requirements-reference.txt).
Setting REQUIRE_REFERENCE=1 turns a missing vectorbt into a failure instead of a skip.

vectorbt has no borrow fee and handles stop levels differently, so the comparison
covers signal-driven trading with commission and slippage; stops and the borrow
fee are covered by the hand-computed scenarios in test_engine.py.
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd
import pytest

from lab.engine import CostModel, ExecutionConfig, run_backtest

if os.getenv("REQUIRE_REFERENCE") == "1":
    import vectorbt as vbt
else:
    vbt = pytest.importorskip("vectorbt")

pytestmark = pytest.mark.filterwarnings("ignore")

INITIAL_CASH = 10_000.0
COMMISSION_BPS, SLIPPAGE_BPS = 10.0, 5.0


def random_bars(n: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = 50 * np.cumprod(1 + rng.normal(0.0003, 0.02, n))
    open_ = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, 0.005, n))
    high = np.maximum(open_, close) * (1 + rng.uniform(0, 0.02, n))
    low = np.minimum(open_, close) * (1 - rng.uniform(0, 0.02, n))
    days = pd.date_range("2020-01-02 05:00", periods=n, freq="D", tz="UTC").tolist()
    index = pd.DatetimeIndex(days, name="timestamp").as_unit("ns")
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": 1_000.0}, index=index
    )


def random_signal(bars: pd.DataFrame, seed: int, values: tuple[int, ...]) -> pd.Series:
    rng = np.random.default_rng(seed)
    raw = rng.choice(values, size=len(bars))
    hold = rng.random(len(bars)) < 0.8
    for i in range(1, len(raw)):
        if hold[i]:
            raw[i] = raw[i - 1]
    return pd.Series(raw, index=bars.index, dtype=float)


def vectorbt_portfolio(bars: pd.DataFrame, signal: pd.Series, direction: str):
    # lab executes the signal of bar t at the open of bar t + 1.
    desired = signal.shift(1).fillna(0)
    common = {
        "close": bars["close"],
        "price": bars["open"],
        "fees": COMMISSION_BPS / 10_000,
        "slippage": SLIPPAGE_BPS / 10_000,
        "init_cash": INITIAL_CASH,
        "size": np.inf,
        "freq": "1D",
    }
    if direction == "longonly":
        return vbt.Portfolio.from_signals(
            entries=desired == 1, exits=desired != 1, direction="longonly", **common
        )
    if direction == "shortonly":
        return vbt.Portfolio.from_signals(
            entries=desired == -1, exits=desired != -1, direction="shortonly", **common
        )
    return vbt.Portfolio.from_signals(
        entries=desired == 1,
        exits=desired != 1,
        short_entries=desired == -1,
        short_exits=desired != -1,
        **common,
    )


@pytest.mark.parametrize(
    ("direction", "values"),
    [("longonly", (0, 1)), ("shortonly", (-1, 0)), ("both", (-1, 0, 1))],
)
@pytest.mark.parametrize("seed", range(5))
def test_equity_matches_vectorbt(direction, values, seed):
    bars = random_bars(500, seed)
    signal = random_signal(bars, seed, values)
    config = ExecutionConfig(
        initial_capital=INITIAL_CASH,
        costs=CostModel(commission_bps=COMMISSION_BPS, slippage_bps=SLIPPAGE_BPS),
        close_at_end=False,  # vectorbt leaves the last position open
    )

    ours = run_backtest(bars, signal, config)
    reference = vectorbt_portfolio(bars, signal, direction)

    np.testing.assert_allclose(ours.equity.to_numpy(), reference.value().to_numpy(), rtol=1e-12)
    open_at_end = int(ours.position.iloc[-1] != 0)
    assert len(ours.trades) + open_at_end == int(reference.trades.count())
