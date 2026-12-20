"""CNN-LSTM strategy (lab.neural): windows, the early-stopping split, causality, the
training cutoff, reproducibility and learning a planted pattern.

The network tests need TensorFlow (installed in the Docker image and in the CI job
"neural"); without it they are skipped, and REQUIRE_TENSORFLOW=1 turns that into a
failure. The other tests run everywhere.
"""

from __future__ import annotations

import importlib.util
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from lab import neural, tune, tuning
from lab.features import WARMUP_BARS, compute_features
from lab.labels import forward_return

HAVE_TF = importlib.util.find_spec("tensorflow") is not None
if os.getenv("REQUIRE_TENSORFLOW") == "1" and not HAVE_TF:
    raise RuntimeError("REQUIRE_TENSORFLOW=1, but TensorFlow is not installed")
needs_tf = pytest.mark.skipif(not HAVE_TF, reason="TensorFlow is not installed")

SERVER = Path(__file__).resolve().parents[2]
CUTOFF = 1_499  # bar position: training uses bars up to here, the rest is out of sample
# Small and fast, still able to learn the planted pattern.
SMALL = {
    "window": 10,
    "filters": 16,
    "units": 16,
    "batch_size": 64,
    "max_epochs": 40,
    "patience": 5,
    "seeds": (0,),
}


@pytest.fixture(scope="module")
def market(momentum_market):
    return {f"S{i}": momentum_market(2_500, seed=i) for i in range(3)}


@pytest.fixture(scope="module")
def fitted(market):
    return neural.cnn_lstm(**SMALL).fit(market, end=market["S0"].index[CUTOFF])


def labelled_positions(bars: pd.DataFrame, window: int, horizon: int = 1) -> np.ndarray:
    values = compute_features(bars).to_numpy()
    returns = forward_return(bars, horizon).to_numpy()
    return np.flatnonzero(neural.complete_windows(values, window) & np.isfinite(returns))


# --- data preparation (no TensorFlow needed) -------------------------------------------


def test_windows_end_at_their_bar():
    values = np.arange(40, dtype=float).reshape(20, 2)
    x = neural.windows_at(values, np.array([4, 19]), 5)
    assert x.shape == (2, 5, 2) and x.dtype == np.float32
    np.testing.assert_array_equal(x[0], values[0:5])
    np.testing.assert_array_equal(x[1], values[15:20])
    assert neural.windows_at(values, np.array([], dtype=int), 5).shape == (0, 5, 2)


def test_a_window_is_complete_only_when_all_its_rows_are():
    values = np.ones((12, 2))
    values[:3, 0] = np.nan  # warm-up
    values[7, 1] = np.inf  # a broken row in the middle
    assert np.flatnonzero(neural.complete_windows(values, 3)).tolist() == [5, 6, 10, 11]


@pytest.mark.parametrize("horizon", [1, 5])
def test_stopping_set_is_the_latest_part_and_labels_do_not_overlap(horizon):
    positions = np.arange(208, 1_498)
    train, stop = neural.stopping_split(positions, 0.15, horizon)
    assert len(stop) == math.ceil(0.15 * len(positions)) and stop[-1] == positions[-1]
    # Training window t is labelled by opens t+1 .. t+1+h, stopping window v by v+1 .. v+1+h.
    assert train.max() + 1 + horizon <= stop.min() + 1
    assert train.max() == stop.min() - horizon  # nothing more than necessary is dropped
    assert len(train) + len(stop) == len(positions) - (horizon - 1)


def test_importing_the_lab_does_not_import_tensorflow():
    code = "import sys, lab.neural, lab.tuning; print('tensorflow' in sys.modules)"
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=SERVER, capture_output=True, text=True, check=True
    )
    assert done.stdout.strip() == "False"


def test_unfitted_or_untrainable_strategies_are_refused(market):
    with pytest.raises(RuntimeError, match="not fitted"):
        neural.cnn_lstm(**SMALL).signal(market["S0"])
    with pytest.raises(ValueError, match="not enough training data"):
        neural.cnn_lstm(**SMALL).fit(market, end=market["S0"].index[150])
    with pytest.raises(ValueError, match="window"):
        neural.cnn_lstm(window=3, kernel_size=3)
    with pytest.raises(ValueError, match="seed"):
        neural.cnn_lstm(seeds=())


# --- the network ------------------------------------------------------------------------


@needs_tf
def test_every_bar_of_the_window_reaches_the_output():
    neural._keras().utils.set_random_seed(0)
    model = neural.build_network(window=11, n_features=3)  # 9 convolution outputs: odd
    x = np.random.default_rng(0).normal(size=(1, 11, 3)).astype(np.float32)
    base = model(x).numpy()
    for step in (0, 5, 10):  # the oldest bar, a middle one, the decision bar
        changed = x.copy()
        changed[0, step] += 1.0
        assert not np.allclose(model(changed).numpy(), base, rtol=0, atol=1e-7)


@needs_tf
def test_batches_gather_every_window_once_per_epoch_in_a_reproducible_order():
    matrix = np.arange(60, dtype=np.float32).reshape(30, 2)
    ends = np.array([4, 9, 14, 19, 24, 29])
    labels = np.arange(6, dtype=np.float32)  # label i belongs to ends[i]

    def two_epochs(seed):
        data = neural._batches(matrix, ends, labels, window=5, size=4, seed=seed)
        return [[(x.numpy(), y.numpy()) for x, y in data] for _ in range(2)]

    def order(epoch):
        return np.concatenate([y for _, y in epoch]).astype(int).tolist()

    first, again = two_epochs(3), two_epochs(3)
    for x, y in first[0]:
        for window, label in zip(x, y, strict=True):
            end = ends[int(label)]
            np.testing.assert_array_equal(window, matrix[end - 4 : end + 1])
    assert sorted(order(first[0])) == list(range(6))
    assert order(first[0]) != order(first[1])  # reshuffled every epoch ...
    assert [order(e) for e in first] == [order(e) for e in again]  # ... reproducibly


# --- the strategy -----------------------------------------------------------------------


@needs_tf
def test_learns_a_planted_pattern_out_of_sample(fitted, momentum_market):
    bars = momentum_market(2_500, seed=99)
    probability = fitted.probability_up(bars).iloc[CUTOFF + 1 :]
    actual = forward_return(bars, 1).iloc[CUTOFF + 1 :]
    known = probability.notna() & actual.notna()
    # AR(1) with phi = 0.4: the best possible sign accuracy is about 0.63.
    assert ((probability[known] >= 0.5) == (actual[known] > 0)).mean() > 0.58


@needs_tf
def test_probability_at_a_bar_never_depends_on_later_bars(fitted, market):
    bars = market["S1"]
    full = fitted.probability_up(bars)
    for cut in (300, 1_800, 2_400):
        pd.testing.assert_series_equal(
            fitted.probability_up(bars.iloc[:cut]),
            full.iloc[:cut],
            check_exact=False,
            rtol=0,
            atol=1e-6,
        )


@needs_tf
def test_warm_up_is_the_feature_warm_up_plus_the_window(fitted, market):
    probability = fitted.probability_up(market["S2"])
    first = (WARMUP_BARS - 1) + (SMALL["window"] - 1)
    assert probability.iloc[:first].isna().all() and probability.iloc[first:].notna().all()
    assert fitted.signal(market["S2"]).iloc[:first].eq(0).all()


@needs_tf
def test_fits_are_reproducible_and_see_no_bar_after_the_cutoff(fitted, market, momentum_market):
    rewritten = {s: b.copy() for s, b in market.items()}
    for bars in rewritten.values():
        bars.iloc[CUTOFF + 1 :, :4] *= 2.0  # a different future
    other = neural.cnn_lstm(**SMALL).fit(rewritten, end=market["S0"].index[CUTOFF])
    probe = momentum_market(400, seed=7)
    pd.testing.assert_series_equal(other.probability_up(probe), fitted.probability_up(probe))
    assert other.history_ == fitted.history_


@needs_tf
def test_scaler_and_weights_never_see_the_stopping_set(fitted, market):
    """Rewriting the bars after the last training label changes only the stopping loss."""
    _, stop = neural.stopping_split(
        labelled_positions(market["S0"].iloc[: CUTOFF + 1], SMALL["window"]), 0.15, 1
    )
    later = stop[0] + 2  # the last training label ends at the open of bar stop[0] + 1
    rewritten = {s: b.copy() for s, b in market.items()}
    for bars in rewritten.values():
        bars.iloc[later:, :4] *= 1.5
    other = neural.cnn_lstm(**SMALL).fit(rewritten, end=market["S0"].index[CUTOFF])
    np.testing.assert_array_equal(other.mean_, fitted.mean_)
    np.testing.assert_array_equal(other.scale_, fitted.scale_)
    (a,), (b,) = fitted.history_, other.history_
    common = min(len(a["loss"]), len(b["loss"]))
    assert a["loss"][:common] == b["loss"][:common]  # the same batches and updates ...
    assert a["val_loss"][0] != b["val_loss"][0]  # ... judged on a different stopping set


@needs_tf
def test_seed_networks_are_averaged(fitted, market):
    end = market["S0"].index[CUTOFF]
    pair = neural.cnn_lstm(**{**SMALL, "seeds": (0, 1)}).fit(market, end=end)
    second = neural.cnn_lstm(**{**SMALL, "seeds": (1,)}).fit(market, end=end)
    bars = market["S1"]
    expected = (fitted.probability_up(bars) + second.probability_up(bars)) / 2
    pd.testing.assert_series_equal(
        pair.probability_up(bars), expected, check_exact=False, rtol=0, atol=1e-6
    )
    assert [h["seed"] for h in pair.history_] == [0, 1]


@needs_tf
def test_describe_and_training_history(fitted, market):
    description = fitted.describe()
    assert description["type"] == "CnnLstmStrategy"
    assert description["architecture"] == neural.ARCHITECTURE
    assert description["network"]["window"] == 10 and description["network"]["seeds"] == [0]
    assert description["trained_until"].startswith(str(market["S0"].index[CUTOFF].date()))
    # Labelled windows end at bars 208 .. 1497 (1290 per instrument); the latest 194 stop.
    info = fitted.fit_info()
    assert info["training_rows"] == 3 * 1_096 and info["stopping_rows"] == 3 * 194
    (seed,) = info["seeds"]
    assert seed["epochs"] == len(seed["loss"]) == len(seed["val_loss"])
    assert seed["best_epoch"] == int(np.argmin(seed["val_loss"])) + 1
    assert seed["epochs"] == min(seed["best_epoch"] + SMALL["patience"], SMALL["max_epochs"])


@needs_tf
def test_tuning_records_the_network_fit(market):
    grid = {"cnn_lstm": {name: (value,) for name, value in SMALL.items()}}
    report = tuning.run_tuning(
        market,
        "2020-06-30",
        "2022-06-30",
        grid=grid,
        horizons=(1,),
        entries=(0.5, 0.55),
        short_sides=(False,),
    )
    assert report["n_trials"] == 2
    assert report["selected"]["cnn_lstm"] in {t["label"] for t in report["trials"]}
    (fit,) = report["fits"]
    assert fit["family"] == "cnn_lstm" and fit["model"]["architecture"] == neural.ARCHITECTURE
    (seed,) = fit["seeds"]
    assert seed["epochs"] == len(seed["val_loss"]) and fit["stopping_rows"] > 0
    trials = list(report["returns"].columns)[len(report["references"]) :]
    assert trials == [t["label"] for t in report["trials"]]
    report.pop("returns")
    json.dumps(tune._clean(report), allow_nan=False)  # the record is strict JSON
