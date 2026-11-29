"""Scenarios with results computed by hand, plus invariants of the simulation."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from lab.engine import CostModel, ExecutionConfig, run_backtest

C = 100_000.0


def bars_from(rows: list[tuple[float, float, float, float]]) -> pd.DataFrame:
    """Bars from (open, high, low, close) tuples, one per day."""
    days = pd.date_range("2024-01-02 05:00", periods=len(rows), freq="D", tz="UTC").tolist()
    index = pd.DatetimeIndex(days, name="timestamp").as_unit("ns")
    df = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=index, dtype=float)
    df["volume"] = 1_000.0
    return df


def signal_for(bars: pd.DataFrame, values: list[int]) -> pd.Series:
    return pd.Series(values, index=bars.index, dtype=float)


def config(**kwargs) -> ExecutionConfig:
    return ExecutionConfig(initial_capital=C, **kwargs)


# Four bars used by the basic scenarios.
TREND = [(10, 10, 10, 10), (11, 12, 10.5, 11.5), (12, 13, 11.5, 12.5), (13, 13.5, 12.5, 13)]


# -- basic execution ---------------------------------------------------------------


def test_no_signal_means_no_trades_and_flat_equity():
    bars = bars_from(TREND)
    result = run_backtest(bars, signal_for(bars, [0, 0, 0, 0]), config())
    assert result.trades.empty
    assert (result.equity == C).all()
    assert result.costs["total"] == 0


def test_signal_is_executed_at_next_open():
    bars = bars_from(TREND)
    result = run_backtest(bars, signal_for(bars, [1, 1, 0, 0]), config())

    trade = result.trades.iloc[0]
    assert trade["entry_time"] == bars.index[1]  # decided at close of bar 0
    assert trade["entry_price"] == 11  # open of bar 1, not close of bar 0
    assert trade["exit_time"] == bars.index[3]
    assert trade["exit_price"] == 13
    assert trade["exit_reason"] == "signal"
    assert trade["return"] == pytest.approx(13 / 11 - 1)
    assert result.position.tolist() == [0, 1, 1, 0]
    np.testing.assert_allclose(result.equity, [C, C * 11.5 / 11, C * 12.5 / 11, C * 13 / 11])


def test_commission_and_slippage():
    bars = bars_from(TREND)
    costs = CostModel(commission_bps=10, slippage_bps=5)
    result = run_backtest(bars, signal_for(bars, [1, 1, 0, 0]), config(costs=costs))

    c, s = 0.001, 0.0005
    entry_fill, exit_fill = 11 * (1 + s), 13 * (1 - s)
    notional = C / (1 + c)
    shares = notional / entry_fill
    proceeds = shares * exit_fill
    expected_final = proceeds * (1 - c)

    trade = result.trades.iloc[0]
    assert trade["entry_price"] == pytest.approx(entry_fill)
    assert trade["exit_price"] == pytest.approx(exit_fill)
    assert result.final_equity == pytest.approx(expected_final)
    assert trade["pnl"] == pytest.approx(expected_final - C)
    assert result.costs["commission"] == pytest.approx(notional * c + proceeds * c)
    assert result.costs["slippage"] == pytest.approx(shares * (11 * s + 13 * s))


def test_short_position_with_borrow_fee():
    bars = bars_from(TREND)
    costs = CostModel(borrow_bps_per_year=252)  # 1 bp per daily bar
    result = run_backtest(bars, signal_for(bars, [-1, -1, 0, 0]), config(costs=costs))

    shares = C / 11
    borrow = shares * (11.5 + 12.5) * 1e-4  # charged at the closes of bars 1 and 2
    expected_final = C + C - shares * 13 - borrow

    trade = result.trades.iloc[0]
    assert trade["side"] == "short"
    assert result.costs["borrow"] == pytest.approx(borrow)
    assert result.final_equity == pytest.approx(expected_final)
    assert result.position.tolist() == [0, -1, -1, 0]


def test_reversal_closes_and_opens_at_the_same_open():
    bars = bars_from(TREND)
    result = run_backtest(bars, signal_for(bars, [1, -1, -1, 0]), config())

    first, second = result.trades.iloc[0], result.trades.iloc[1]
    assert (first["side"], second["side"]) == ("long", "short")
    assert first["exit_time"] == second["entry_time"] == bars.index[2]
    assert first["exit_price"] == second["entry_price"] == 12


def test_short_signal_means_flat_when_shorting_is_not_allowed():
    bars = bars_from(TREND)
    result = run_backtest(bars, signal_for(bars, [-1, -1, 0, 0]), config(allow_short=False))
    assert result.trades.empty
    assert (result.equity == C).all()


def test_signal_of_the_last_bar_is_never_executed():
    bars = bars_from(TREND)
    result = run_backtest(bars, signal_for(bars, [0, 0, 0, 1]), config())
    assert result.trades.empty


def test_open_position_is_closed_at_the_end():
    bars = bars_from(TREND)
    result = run_backtest(bars, signal_for(bars, [0, 1, 1, 1]), config())

    trade = result.trades.iloc[0]
    assert trade["exit_reason"] == "end_of_data"
    assert trade["exit_price"] == 13  # last close
    assert result.position.iloc[-1] == 0


def test_open_position_can_be_left_open_at_the_end():
    bars = bars_from(TREND)
    result = run_backtest(bars, signal_for(bars, [0, 1, 1, 1]), config(close_at_end=False))

    assert result.trades.empty
    assert result.position.iloc[-1] == 1
    assert result.final_equity == pytest.approx(C * 13 / 12)


# -- stop-loss and take-profit -----------------------------------------------------

FLAT = (100, 100, 100, 100)
ENTRY = (100, 101, 99, 100)  # long or short entered at 100


@pytest.mark.parametrize(
    ("side", "bar2", "levels", "exit_price", "reason"),
    [
        # long: stop 95, target 110
        (1, (98, 99, 94, 96), {"stop_loss": 0.05}, 95, "stop_loss"),
        (1, (90, 92, 88, 91), {"stop_loss": 0.05}, 90, "stop_loss"),  # gap below the stop
        (1, (105, 111, 104, 108), {"take_profit": 0.10}, 110, "take_profit"),
        (1, (112, 115, 111, 113), {"take_profit": 0.10}, 112, "take_profit"),  # gap above
        (1, (100, 111, 94, 100), {"stop_loss": 0.05, "take_profit": 0.10}, 95, "stop_loss"),
        # short: stop 105, target 90
        (-1, (102, 106, 101, 103), {"stop_loss": 0.05}, 105, "stop_loss"),
        (-1, (108, 109, 107, 108), {"stop_loss": 0.05}, 108, "stop_loss"),  # gap above
        (-1, (95, 96, 89, 90), {"take_profit": 0.10}, 90, "take_profit"),
        (-1, (100, 106, 89, 100), {"stop_loss": 0.05, "take_profit": 0.10}, 105, "stop_loss"),
    ],
)
def test_exit_levels(side, bar2, levels, exit_price, reason):
    bars = bars_from([FLAT, ENTRY, bar2, (100, 101, 99, 100)])
    result = run_backtest(bars, signal_for(bars, [side] * 4), config(**levels))

    trade = result.trades.iloc[0]
    assert trade["exit_reason"] == reason
    assert trade["exit_time"] == bars.index[2]
    assert trade["exit_price"] == pytest.approx(exit_price)
    assert trade["return"] == pytest.approx(side * (exit_price / 100 - 1))


def test_stop_loss_can_trigger_on_the_entry_bar():
    bars = bars_from([FLAT, (100, 101, 94, 96), (96, 97, 95, 96)])
    result = run_backtest(bars, signal_for(bars, [1, 1, 1]), config(stop_loss=0.05))

    trade = result.trades.iloc[0]
    assert trade["exit_time"] == bars.index[1]
    assert trade["exit_price"] == 95


def test_no_re_entry_until_the_signal_changes():
    bars = bars_from(
        [
            FLAT,
            ENTRY,
            (98, 99, 94, 96),  # stop at 95
            (96, 97, 95, 96),  # signal still 1: stay flat
            (97, 98, 96, 97),  # signal 1 again, but it changed to 0 at bar 3
            (98, 99, 97, 98),  # re-entry at the open
            (99, 100, 98, 99),
        ]
    )
    signal = signal_for(bars, [1, 1, 1, 0, 1, 1, 1])
    result = run_backtest(bars, signal, config(stop_loss=0.05))

    assert result.trades["exit_reason"].tolist() == ["stop_loss", "end_of_data"]
    assert result.trades.iloc[1]["entry_time"] == bars.index[5]
    assert result.position.tolist() == [0, 1, 0, 0, 0, 1, 0]


# -- invariants -------------------------------------------------------------------


def random_bars(n: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = 50 * np.cumprod(1 + rng.normal(0.0003, 0.02, n))
    open_ = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, 0.005, n))
    high = np.maximum(open_, close) * (1 + rng.uniform(0, 0.02, n))
    low = np.minimum(open_, close) * (1 - rng.uniform(0, 0.02, n))
    return bars_from(list(zip(open_, high, low, close, strict=True)))


def random_signal(bars: pd.DataFrame, seed: int, values=(-1, 0, 1)) -> pd.Series:
    rng = np.random.default_rng(seed)
    raw = rng.choice(values, size=len(bars))
    hold = rng.random(len(bars)) < 0.8  # keep the previous value most of the time
    for i in range(1, len(raw)):
        if hold[i]:
            raw[i] = raw[i - 1]
    return signal_for(bars, raw.tolist())


FULL_CONFIG = config(
    costs=CostModel(commission_bps=5, slippage_bps=3, borrow_bps_per_year=50),
    stop_loss=0.04,
    take_profit=0.08,
)


@pytest.mark.parametrize("seed", range(5))
def test_trade_returns_compound_to_the_total_return(seed):
    bars = random_bars(300, seed)
    result = run_backtest(bars, random_signal(bars, seed), FULL_CONFIG)

    assert len(result.trades) > 5
    assert set(result.trades["exit_reason"]) <= {
        "signal",
        "stop_loss",
        "take_profit",
        "end_of_data",
    }
    compounded = np.prod(1 + result.trades["return"].to_numpy())
    assert result.final_equity / C == pytest.approx(compounded)
    assert (1 + result.returns).prod() == pytest.approx(result.final_equity / C)


@pytest.mark.parametrize("seed", range(5))
def test_future_data_does_not_change_the_past(seed):
    bars = random_bars(200, seed)
    signal = random_signal(bars, seed)
    cutoff = 120
    cfg = ExecutionConfig(
        initial_capital=C,
        costs=FULL_CONFIG.costs,
        stop_loss=0.04,
        take_profit=0.08,
        close_at_end=False,
    )

    changed_bars = bars.copy()
    changed_bars.iloc[cutoff + 1 :] = random_bars(200, seed + 100).iloc[cutoff + 1 :].to_numpy()
    changed_signal = signal.copy()
    changed_signal.iloc[cutoff:] = -signal.iloc[cutoff:]  # the signal at the cutoff acts later

    original = run_backtest(bars, signal, cfg)
    changed = run_backtest(changed_bars, changed_signal, cfg)
    pd.testing.assert_series_equal(original.equity[: cutoff + 1], changed.equity[: cutoff + 1])


def test_always_long_without_costs_is_buy_and_hold():
    bars = random_bars(100, 1)
    result = run_backtest(bars, signal_for(bars, [1] * 100), config(close_at_end=False))

    expected = C * bars["close"] / bars["open"].iloc[1]
    expected.iloc[0] = C
    np.testing.assert_allclose(result.equity, expected)


# -- validation -------------------------------------------------------------------


def test_signal_must_match_the_bars():
    bars = bars_from(TREND)
    with pytest.raises(ValueError, match="same index"):
        run_backtest(bars, pd.Series([0, 0, 0], index=bars.index[:3], dtype=float))
    with pytest.raises(ValueError, match="NaN"):
        run_backtest(bars, signal_for(bars, [0, 1, 0, 0]).where(lambda s: s > 0))
    with pytest.raises(ValueError, match="-1, 0 or 1"):
        run_backtest(bars, signal_for(bars, [0, 2, 0, 0]))


@pytest.mark.parametrize(
    "kwargs",
    [
        {"initial_capital": 0},
        {"stop_loss": 0},
        {"stop_loss": 1.5},
        {"take_profit": -0.1},
        {"periods_per_year": 0},
    ],
)
def test_invalid_configuration_is_rejected(kwargs):
    with pytest.raises(ValueError):
        ExecutionConfig(**kwargs)


def test_negative_costs_are_rejected():
    with pytest.raises(ValueError, match="commission_bps"):
        CostModel(commission_bps=-1)
