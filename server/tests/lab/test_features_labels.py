"""Features use only the past; labels match the execution timing of lab.engine."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from lab import features as feat
from lab.engine import CostModel, ExecutionConfig, run_backtest
from lab.labels import direction, forward_return, training_set


def bars_from(opens, closes, highs=None, lows=None, volumes=None):
    n = len(closes)
    index = pd.DatetimeIndex(
        pd.date_range("2024-01-02 05:00", periods=n, freq="D", tz="UTC").tolist(), name="timestamp"
    ).as_unit("ns")
    opens, closes = np.asarray(opens, float), np.asarray(closes, float)
    highs = np.maximum(opens, closes) * 1.01 if highs is None else np.asarray(highs, float)
    lows = np.minimum(opens, closes) * 0.99 if lows is None else np.asarray(lows, float)
    volumes = np.full(n, 1_000.0) if volumes is None else np.asarray(volumes, float)
    return pd.DataFrame(
        {"open": opens, "high": highs, "low": lows, "close": closes, "volume": volumes},
        index=index,
    )


# --- no look-ahead -------------------------------------------------------------------


@pytest.mark.parametrize("cut", [30, 120, 250, 399])
def test_features_never_change_when_later_bars_are_appended(make_bars, cut):
    bars = make_bars(400, seed=7)
    full = feat.compute_features(bars)
    prefix = feat.compute_features(bars.iloc[:cut])
    pd.testing.assert_frame_equal(full.iloc[:cut], prefix, check_exact=False, rtol=1e-12)


def test_every_feature_is_defined_after_the_warmup(make_bars):
    table = feat.compute_features(make_bars(feat.WARMUP_BARS + 10, seed=1))
    assert table.columns.tolist() == list(feat.DEFAULT_FEATURES)
    assert table.dtypes.eq("float64").all()
    assert table.iloc[feat.WARMUP_BARS :].notna().all().all()
    assert table["sma_dist_200"].iloc[: feat.WARMUP_BARS - 1].isna().all()


def test_starting_point_of_exponential_averages_fades_out(make_bars):
    """A daily run on the last HISTORY_BARS bars matches a run on the whole history."""
    bars = make_bars(feat.HISTORY_BARS + 300, seed=4)
    whole = feat.compute_features(bars).iloc[-1]
    recent = feat.compute_features(bars.iloc[-feat.HISTORY_BARS :]).iloc[-1]
    assert recent.to_numpy() == pytest.approx(whole.to_numpy(), rel=1e-9, abs=1e-12)


# --- hand-computed values ------------------------------------------------------------


def test_returns_distance_gap_and_range():
    closes = [100.0, 110.0, 99.0, 108.9]
    opens = [100.0, 105.0, 104.5, 100.0]
    table = feat.compute_features(bars_from(opens, closes, highs=[101, 111, 106, 110]))
    assert table["ret_1"].iloc[1] == pytest.approx(math.log(1.1))
    assert table["gap"].iloc[2] == pytest.approx(math.log(104.5 / 110))
    assert table["range"].iloc[3] == pytest.approx((110 - 100 * 0.99) / 108.9)
    assert math.isnan(table["ret_5"].iloc[3])


def test_rsi_is_one_without_losses_and_neutral_when_flat():
    # 14 price changes need 15 closes, so the first value is at bar 14.
    rising = feat.compute_features(bars_from(np.arange(1, 31), np.arange(1, 31) + 0.5))
    assert rising["rsi_14"].iloc[14:].eq(1.0).all()
    assert rising["rsi_14"].iloc[:14].isna().all()
    flat = feat.compute_features(bars_from([10.0] * 30, [10.0] * 30))
    assert flat["rsi_14"].iloc[14:].eq(0.5).all()
    assert flat["bb_pct_b"].iloc[19:].eq(0.5).all()
    assert flat["bb_pct_b"].iloc[:19].isna().all()


def test_bollinger_percent_b():
    closes = np.r_[np.full(19, 100.0), 110.0]
    table = feat.compute_features(bars_from(closes, closes))
    mean, std = closes.mean(), closes.std()
    assert table["bb_pct_b"].iloc[-1] == pytest.approx((110 - (mean - 2 * std)) / (4 * std))


def test_unknown_feature_is_refused(make_bars):
    with pytest.raises(ValueError, match="unknown features"):
        feat.compute_features(make_bars(10), ["ret_1", "magic"])


def test_fingerprint_depends_on_names_order_and_version(monkeypatch):
    base = feat.feature_set_fingerprint(["ret_1", "ret_5"])
    assert base != feat.feature_set_fingerprint(["ret_5", "ret_1"])
    monkeypatch.setattr(feat, "DEFINITIONS_VERSION", "2")
    assert base != feat.feature_set_fingerprint(["ret_1", "ret_5"])


# --- labels --------------------------------------------------------------------------


def test_forward_return_is_open_to_open_from_the_next_bar():
    bars = bars_from([10, 11, 12, 13, 14], [10, 11, 12, 13, 14])
    one = forward_return(bars, 1)
    assert one.iloc[:3].tolist() == pytest.approx([12 / 11 - 1, 13 / 12 - 1, 14 / 13 - 1])
    assert one.iloc[3:].isna().all()
    assert forward_return(bars, 2).iloc[0] == pytest.approx(13 / 11 - 1)


def test_direction_with_threshold_keeps_missing_labels():
    labels = direction(pd.Series([0.02, -0.003, 0.004, -0.02, np.nan]), threshold=0.005)
    assert labels.iloc[:4].tolist() == [1.0, 0.0, 0.0, -1.0]
    assert math.isnan(labels.iloc[4])


def test_training_set_uses_no_bar_after_the_cutoff(make_bars):
    bars = make_bars(320, seed=2)
    end = bars.index[279]
    X, y, r = training_set(bars, end=end, horizon=3)
    # The last 3 + 1 bars before the cutoff have no label: purged.
    assert X.index[-1] == bars.index[279 - 4]
    assert X.index[0] == bars.index[feat.WARMUP_BARS - 1]
    changed = bars.copy()
    changed.iloc[280:, :4] *= 1.5  # rewrite the future
    X2, y2, r2 = training_set(changed, end=end, horizon=3)
    pd.testing.assert_frame_equal(X, X2)
    pd.testing.assert_series_equal(y, y2)
    pd.testing.assert_series_equal(r, r2)


def test_oracle_labels_executed_by_the_engine_only_win(make_bars):
    """Label timing matches execution: trading the true next-day direction never loses."""
    bars = make_bars(120, seed=9)
    oracle = direction(forward_return(bars, 1)).fillna(0)
    free = CostModel(commission_bps=0, slippage_bps=0, borrow_bps_per_year=0)
    result = run_backtest(bars, oracle, ExecutionConfig(costs=free))
    assert len(result.trades) > 10
    assert (result.trades["pnl"] > 0).all()


# --- universe ------------------------------------------------------------------------


def test_universe_is_fixed_and_consistent():
    from lab import universe

    assert len(universe.UNIVERSE) == 20
    assert len(set(universe.UNIVERSE)) == 20
    assert universe.BENCHMARK in universe.UNIVERSE
    assert len(universe.STOCKS) == 5 and len(universe.ETFS) == 15
