"""CNN-LSTM sequence classifier – the deep-learning family of the comparison.

The task is the one of the classifiers in ``lab.models``: the probability that the
open-to-open return over ``horizon`` bars from the next open is positive, turned into a
position by the entry threshold (``ProbabilityStrategy``). Data, labels, the training
cutoff and the evaluation are the same; only the input differs. Instead of the feature
vector of the decision bar the network sees the last ``window`` bars of the feature
table (``lab.features``), so it can use the path of the features, not only their
current values::

    window x features -> Conv1D(filters, kernel_size, relu) -> MaxPooling1D(2)
                      -> LSTM(units) -> Dropout(dropout) -> Dense(1, sigmoid)

The convolution extracts short local patterns, the LSTM summarises the sequence. The
bachelor's thesis used the same architecture family (three classes, price levels as
inputs, one instrument, scaler fitted on all data); here it runs under the lab protocol.

Training protocol
-----------------
* A window ending at bar ``t`` holds bars ``t - window + 1 .. t``; its label is the
  forward return at ``t`` (``lab.labels``). Only bars up to the cutoff are used, so the
  windows whose label would reach past it have none (the purge of the label horizon).
  A window never spans two instruments; the windows of all instruments are pooled.
* Early stopping: the latest ``validation_fraction`` of every instrument's labelled
  windows form the stopping set. Training windows end at least ``horizon`` bars before
  it, so no training label overlaps a stopping label in time. Training ends when the
  stopping loss (binary cross-entropy) has not improved for ``patience`` epochs; the
  weights of the best epoch are kept. The stopping windows never update the weights.
* Every feature is standardised with the mean and standard deviation of the bars up to
  the last training window (not of the stopping set or later bars) and clipped to
  ``CLIP`` standard deviations, so a single crash day cannot saturate the network.
* Seeds are fixed and TensorFlow runs with deterministic ops: the same bars give the
  same weights. With several ``seeds`` one network is trained per seed and their
  probabilities are averaged, which reduces the dependence on the initialisation.

TensorFlow is imported only when a network is built: ``lab`` and the other model
families work without it.
"""

from __future__ import annotations

import math
import os
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd

from .features import DEFAULT_FEATURES, compute_features
from .labels import forward_return
from .models import ProbabilityStrategy, Strategy

ARCHITECTURE = "Conv1D-MaxPooling1D-LSTM-Dropout-Dense"
# Standardised feature values are clipped to this many standard deviations.
CLIP = 5.0
# One network per seed, probabilities averaged.
DEFAULT_SEEDS: tuple[int, ...] = (0, 1, 2)


def _keras() -> Any:
    """Keras on TensorFlow with deterministic ops (imported on first use)."""
    # Level 3 hides TensorFlow's C++ log below FATAL: TF 2.19 with Keras 3 logs a harmless
    # error for tf.data pipelines ("NodeDef mentions attribute use_unbounded_threadpool").
    # Python exceptions are unaffected; an explicit TF_CPP_MIN_LOG_LEVEL wins.
    os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
    import keras
    import tensorflow as tf

    tf.config.experimental.enable_op_determinism()
    return keras


def complete_windows(values: np.ndarray, window: int) -> np.ndarray:
    """True at row ``t`` when rows ``t - window + 1 .. t`` all hold finite values."""
    finite = np.isfinite(values).all(axis=1).astype(np.int64)
    filled = np.convolve(finite, np.ones(window, dtype=np.int64))[: len(finite)]
    return filled == window


def windows_at(values: np.ndarray, positions: np.ndarray, window: int) -> np.ndarray:
    """The windows ending at ``positions``: array (len(positions), window, features)."""
    if len(positions) == 0:
        return np.empty((0, window, values.shape[1]), dtype=np.float32)
    view = np.lib.stride_tricks.sliding_window_view(values, window, axis=0)  # (n-w+1, F, w)
    selected = view[np.asarray(positions) - window + 1].transpose(0, 2, 1)
    return np.ascontiguousarray(selected, dtype=np.float32)


def _batches(
    matrix: np.ndarray, ends: np.ndarray, labels: np.ndarray, window: int, size: int, seed: int
) -> Any:
    """Shuffled batches of (windows, labels); every window is gathered from ``matrix``.

    The order is drawn from ``seed`` and changes every epoch, reproducibly.
    """
    _keras()
    import tensorflow as tf

    rows = tf.constant(matrix, dtype=tf.float32)
    offsets = tf.range(-window + 1, 1, dtype=tf.int64)
    data = tf.data.Dataset.from_tensor_slices((ends.astype(np.int64), labels))
    data = data.shuffle(len(ends), seed=seed, reshuffle_each_iteration=True).batch(size)
    data = data.map(lambda end, label: (tf.gather(rows, end[:, None] + offsets), label))
    return data.prefetch(2)


def stopping_split(
    positions: np.ndarray, fraction: float, horizon: int
) -> tuple[np.ndarray, np.ndarray]:
    """Training and stopping windows of one instrument, by the bar they end at.

    The stopping windows are the latest ``fraction`` of ``positions``. A training window
    ending at ``t`` is labelled by opens ``t + 1 .. t + 1 + horizon``, the first stopping
    window at ``v`` by opens ``v + 1 .. v + 1 + horizon``: the two return periods do not
    overlap when ``t <= v - horizon``.
    """
    positions = np.asarray(positions)
    n_stop = math.ceil(fraction * len(positions))
    if n_stop == 0:
        return positions, positions[:0]
    stop = positions[-n_stop:]
    return positions[positions <= stop[0] - horizon], stop


def build_network(
    window: int,
    n_features: int,
    filters: int = 32,
    kernel_size: int = 3,
    units: int = 32,
    dropout: float = 0.3,
    learning_rate: float = 1e-3,
) -> Any:
    """The compiled Keras model (weights drawn from the current global seed)."""
    keras = _keras()
    layers = keras.layers
    model = keras.Sequential(
        [
            keras.Input(shape=(window, n_features)),
            layers.Conv1D(filters, kernel_size, activation="relu"),
            # "same": with an odd number of convolution outputs the last one – the only
            # one that sees the decision bar – would otherwise be dropped.
            layers.MaxPooling1D(2, padding="same"),
            layers.LSTM(units),
            layers.Dropout(dropout),
            layers.Dense(1, activation="sigmoid"),
        ]
    )
    model.compile(optimizer=keras.optimizers.Adam(learning_rate), loss="binary_crossentropy")
    return model


def _until(bars: pd.DataFrame, end: pd.Timestamp | str) -> pd.DataFrame:
    end = pd.Timestamp(end)
    if end.tzinfo is None:
        end = end.tz_localize("UTC")
    return bars.loc[bars.index <= end]


class CnnLstmStrategy(ProbabilityStrategy):
    """Probability of a rise from the last ``window`` bars of features (CNN-LSTM)."""

    def __init__(
        self,
        name: str = "cnn_lstm",
        window: int = 30,
        filters: int = 32,
        kernel_size: int = 3,
        units: int = 32,
        dropout: float = 0.3,
        learning_rate: float = 1e-3,
        batch_size: int = 256,
        max_epochs: int = 50,
        patience: int = 5,
        validation_fraction: float = 0.15,
        seeds: Sequence[int] = DEFAULT_SEEDS,
        horizon: int = 1,
        entry: float = 0.55,
        allow_short: bool = False,
        features: tuple[str, ...] = DEFAULT_FEATURES,
    ):
        super().__init__(name, horizon, entry, allow_short, features)
        if window <= kernel_size:
            raise ValueError("window must be longer than kernel_size")
        if not 0 < validation_fraction < 1:
            raise ValueError("validation_fraction must be in (0, 1)")
        if not 0 <= dropout < 1:
            raise ValueError("dropout must be in [0, 1)")
        if not seeds:
            raise ValueError("at least one seed is needed")
        self.window = window
        self.network = {
            "window": window,
            "filters": filters,
            "kernel_size": kernel_size,
            "units": units,
            "dropout": dropout,
            "learning_rate": learning_rate,
            "batch_size": batch_size,
            "max_epochs": max_epochs,
            "patience": patience,
            "validation_fraction": validation_fraction,
            "seeds": [int(s) for s in seeds],
        }
        self.models_: list[Any] = []
        self.mean_: np.ndarray | None = None
        self.scale_: np.ndarray | None = None
        self.history_: list[dict[str, Any]] = []
        self.stopping_rows_: int = 0

    # --- data ------------------------------------------------------------------------

    def _standardise(self, values: np.ndarray) -> np.ndarray:
        return np.clip((values - self.mean_) / self.scale_, -CLIP, CLIP)

    def _fit_scaler(self, training_rows: Iterable[np.ndarray]) -> None:
        rows = np.concatenate(list(training_rows))
        rows = rows[np.isfinite(rows).all(axis=1)]
        self.mean_ = rows.mean(axis=0)
        scale = rows.std(axis=0)
        self.scale_ = np.where(scale > 0, scale, 1.0)

    # --- interface ---------------------------------------------------------------------

    def fit(self, bars_by_symbol: Mapping[str, pd.DataFrame], end: pd.Timestamp | str) -> Strategy:
        window, horizon = self.window, self.horizon
        parts = []
        for _, bars in sorted(bars_by_symbol.items()):
            bars = _until(bars, end)
            values = compute_features(bars, self.features).to_numpy()
            returns = forward_return(bars, horizon).to_numpy()
            labelled = complete_windows(values, window) & np.isfinite(returns)
            train, stop = stopping_split(
                np.flatnonzero(labelled), self.network["validation_fraction"], horizon
            )
            if len(train):
                parts.append((values, returns, train, stop))
        if not parts:
            raise ValueError("not enough training data before the cutoff")

        self._fit_scaler(values[: train[-1] + 1] for values, _, train, _ in parts)
        # The training windows overlap almost entirely, so they are not materialised:
        # the instruments' standardised rows are stacked into one matrix and every batch
        # gathers its windows from it (memory O(rows), not O(rows x window)). A window
        # ends at a row whose instrument has `window` complete rows up to it, so it never
        # reaches into the previous instrument.
        matrix, ends, rises, x_stop, y_stop = [], [], [], [], []
        offset = 0
        for values, returns, train, stop in parts:
            standardised = self._standardise(values).astype(np.float32)
            matrix.append(standardised)
            ends.append(train + offset)
            rises.append((returns[train] > 0).astype(np.float32))
            x_stop.append(windows_at(standardised, stop, window))
            y_stop.append((returns[stop] > 0).astype(np.float32))
            offset += len(values)
        matrix, ends, rises = np.concatenate(matrix), np.concatenate(ends), np.concatenate(rises)
        x_stop, y_stop = np.concatenate(x_stop), np.concatenate(y_stop)
        if len(np.unique(rises)) < 2 or not len(x_stop):
            raise ValueError("not enough training data before the cutoff")

        keras = _keras()
        net = self.network
        self.models_, self.history_ = [], []
        for seed in net["seeds"]:
            keras.utils.set_random_seed(seed)
            model = build_network(
                window,
                matrix.shape[1],
                net["filters"],
                net["kernel_size"],
                net["units"],
                net["dropout"],
                net["learning_rate"],
            )
            stopper = keras.callbacks.EarlyStopping(
                monitor="val_loss", patience=net["patience"], restore_best_weights=True
            )
            trained = model.fit(
                _batches(matrix, ends, rises, window, net["batch_size"], seed),
                validation_data=(x_stop, y_stop),
                epochs=net["max_epochs"],
                callbacks=[stopper],
                shuffle=False,  # the batches are shuffled by `_batches`
                verbose=0,
            )
            self.models_.append(model)
            self.history_.append(
                {
                    "seed": seed,
                    "best_epoch": stopper.best_epoch + 1,
                    "loss": [float(v) for v in trained.history["loss"]],
                    "val_loss": [float(v) for v in trained.history["val_loss"]],
                }
            )
        self.trained_until_ = pd.Timestamp(end)
        self.training_rows_, self.stopping_rows_ = len(ends), len(x_stop)
        return self

    def probability_up(self, bars: pd.DataFrame) -> pd.Series:
        """Mean probability of the seed networks; NaN until a full window of features."""
        if not self.models_:
            raise RuntimeError(f"{self.name} is not fitted")
        values = compute_features(bars, self.features).to_numpy()
        probability = np.full(len(values), np.nan)
        positions = np.flatnonzero(complete_windows(values, self.window))
        if len(positions):
            x = windows_at(self._standardise(values).astype(np.float32), positions, self.window)
            predictions = [m.predict(x, batch_size=4_096, verbose=0)[:, 0] for m in self.models_]
            probability[positions] = np.mean(predictions, axis=0)
        return pd.Series(probability, index=bars.index, name=f"{self.name}_p_up")

    def fit_info(self) -> dict[str, Any]:
        return {
            **super().fit_info(),
            "stopping_rows": self.stopping_rows_,
            "seeds": [{**h, "epochs": len(h["loss"])} for h in self.history_],
        }

    def describe(self) -> dict[str, Any]:
        return {
            **super().describe(),
            "architecture": ARCHITECTURE,
            "network": dict(self.network),
            "clip": CLIP,
            "stopping_rows": self.stopping_rows_,
            "best_epochs": [h["best_epoch"] for h in self.history_],
        }


def cnn_lstm(**kwargs: Any) -> CnnLstmStrategy:
    """CNN-LSTM strategy; keyword arguments as in ``CnnLstmStrategy``."""
    return CnnLstmStrategy(**kwargs)


__all__ = [
    "ARCHITECTURE",
    "CLIP",
    "CnnLstmStrategy",
    "DEFAULT_SEEDS",
    "build_network",
    "cnn_lstm",
    "complete_windows",
    "stopping_split",
    "windows_at",
]
