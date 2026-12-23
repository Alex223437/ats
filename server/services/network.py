"""The neural network of the bachelor thesis: a CNN and an LSTM over the last 30 hourly bars.

It predicts whether the price moves by more than 0.7 % within three bars. Features, labels,
architecture and training are those of the bachelor thesis, so the platform still runs the
network the thesis describes. Its known weak points are kept with it: the inputs are scaled on
the whole training period at once, and the last fifth of the period both stops the training
and is the only check of the result. ``lab.neural`` is the successor without them.

Every strategy has a network of its own in ``NETWORKS_DIR/<strategy id>``. The network learns
prices as they are, so it only makes sense for the ticker it was trained on.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from lab.data import AlpacaBarSource, BarRequest

NETWORKS_DIR = Path(os.getenv("NETWORKS_DIR", "networks"))
MODEL, SCALING = "network.keras", "scaling.json"

FEATURES = [
    "Open",
    "High",
    "Low",
    "Close",
    "Volume",
    "EMA_10",
    "EMA_50",
    "RSI_14",
    "Daily_Return",
    "Volatility",
    "HL_Range",
    "Candle_Body",
    "Volume_Rolling_5",
    "Volume_Rolling_20",
    "MACD",
    "MACD_Signal",
    "BB_Band_Pct",
    "ATR",
]
SEQUENCE = 30
HORIZON, MOVE = 3, 0.007
EPOCHS, BATCH, PATIENCE = 30, 32, 10
VALIDATION = 0.2
MIN_BARS = 500


class NetworkError(ValueError):
    """The network cannot be trained or used; the message is for the user."""


def folder(strategy_id: int) -> Path:
    return NETWORKS_DIR / str(int(strategy_id))


def exists(strategy_id: int) -> bool:
    return (folder(strategy_id) / SCALING).exists()


def delete(strategy_id: int) -> bool:
    """Delete the network of a strategy; whether there was one."""
    trained = folder(strategy_id).exists()
    shutil.rmtree(folder(strategy_id), ignore_errors=True)
    return trained


def features(bars: pd.DataFrame) -> pd.DataFrame:
    """The inputs of the network for every bar that has them all."""
    import ta  # only the network needs it

    frame = bars[["Open", "High", "Low", "Close", "Volume"]].astype(float).copy()
    close = frame["Close"]
    frame["EMA_10"] = close.ewm(span=10, adjust=False).mean()
    frame["EMA_50"] = close.ewm(span=50, adjust=False).mean()

    change = close.diff()
    gain = change.where(change > 0, 0).rolling(14).mean()
    loss = -change.where(change < 0, 0).rolling(14).mean()
    frame["RSI_14"] = 100 - 100 / (1 + gain / loss)

    frame["Daily_Return"] = close.pct_change()
    frame["Volatility"] = frame["Daily_Return"].rolling(14).std()
    frame["HL_Range"] = frame["High"] - frame["Low"]
    frame["Candle_Body"] = close - frame["Open"]
    frame["Volume_Rolling_5"] = frame["Volume"].rolling(5).mean()
    frame["Volume_Rolling_20"] = frame["Volume"].rolling(20).mean()

    frame["MACD"] = (
        close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    )
    frame["MACD_Signal"] = frame["MACD"].ewm(span=9, adjust=False).mean()
    bands = ta.volatility.BollingerBands(close=close, window=20, window_dev=2)
    low, high = bands.bollinger_lband(), bands.bollinger_hband()
    frame["BB_Band_Pct"] = (close - low) / (high - low)
    frame["ATR"] = ta.volatility.AverageTrueRange(
        high=frame["High"], low=frame["Low"], close=close, window=14
    ).average_true_range()
    return frame.replace([np.inf, -np.inf], np.nan).dropna()


def labels(close: pd.Series) -> pd.Series:
    """What the price did in the next bars; missing for the last ones."""
    move = close.shift(-HORIZON) / close - 1
    named = np.select([move <= -MOVE, move > MOVE], ["sell", "buy"], "hold")
    return pd.Series(named, index=close.index).where(move.notna())


def _sequences(inputs: np.ndarray) -> np.ndarray:
    """For every bar after the first 30 the 30 bars before it."""
    windows = np.lib.stride_tricks.sliding_window_view(inputs, SEQUENCE, axis=0)
    return windows[:-1].transpose(0, 2, 1)


def train(strategy_id: int, bars: pd.DataFrame, epochs: int = EPOCHS) -> None:
    """Train a network on hourly bars and store it for the strategy."""
    frame = features(bars)
    known = labels(frame["Close"]).dropna()
    frame = frame.loc[known.index]
    if len(frame) < MIN_BARS:
        raise NetworkError(
            f"The period has only {len(frame)} hourly bars, the network needs {MIN_BARS}."
        )
    low, span = frame[FEATURES].min().to_numpy(), np.ptp(frame[FEATURES].to_numpy(), axis=0)
    span = np.where(span == 0, 1.0, span)
    x = _sequences((frame[FEATURES].to_numpy() - low) / span)
    classes, y = np.unique(known.to_numpy(str)[SEQUENCE:], return_inverse=True)
    if len(classes) < 2:
        raise NetworkError("The price hardly moved in this period, there is nothing to learn.")

    # Imported here: TensorFlow takes seconds and ~400 MB to load.
    from tensorflow.keras import callbacks, layers, models

    split = len(x) - int(np.ceil(VALIDATION * len(x)))
    seen, counts = np.unique(y[:split], return_counts=True)
    model = models.Sequential(
        [
            layers.Input(shape=x.shape[1:]),
            layers.Conv1D(64, kernel_size=3, activation="relu"),
            layers.MaxPooling1D(pool_size=2),
            layers.LSTM(64),
            layers.Dropout(0.3),
            layers.Dense(32, activation="relu"),
            layers.Dense(len(classes), activation="softmax"),
        ]
    )
    model.compile(optimizer="adam", loss="sparse_categorical_crossentropy", metrics=["accuracy"])
    model.fit(
        x[:split],
        y[:split],
        epochs=epochs,
        batch_size=BATCH,
        validation_data=(x[split:], y[split:]),
        callbacks=[
            callbacks.EarlyStopping(
                monitor="val_loss", patience=PATIENCE, restore_best_weights=True
            )
        ],
        # Quiet hours are far more common than moves: every class weighs the same in total.
        class_weight={int(c): split / (len(seen) * n) for c, n in zip(seen, counts, strict=True)},
        verbose=0,
    )

    target = folder(strategy_id)
    target.mkdir(parents=True, exist_ok=True)
    model.save(target / MODEL)
    scaling = {"low": low.tolist(), "span": span.tolist(), "classes": classes.tolist()}
    (target / SCALING).write_text(json.dumps(scaling))  # last: it says the network is whole


def predict(strategy_id: int, bars: pd.DataFrame) -> pd.DataFrame:
    """``signal`` (buy, hold, sell) and ``confidence`` for every bar with enough history."""
    if not exists(strategy_id):
        raise NetworkError("The network is not trained yet.")
    from tensorflow.keras.models import load_model

    scaling = json.loads((folder(strategy_id) / SCALING).read_text())
    frame = features(bars)
    if len(frame) <= SEQUENCE:
        return pd.DataFrame({"signal": [], "confidence": []}, index=frame.index[:0])
    x = _sequences((frame[FEATURES].to_numpy() - scaling["low"]) / scaling["span"])
    chances = load_model(folder(strategy_id) / MODEL).predict(x, verbose=0)
    return pd.DataFrame(
        {
            "signal": np.array(scaling["classes"])[chances.argmax(axis=1)],
            "confidence": chances.max(axis=1).astype(float),
        },
        index=frame.index[SEQUENCE:],
    )


def training_bars(ticker: str, start: dt.date, end: dt.date) -> pd.DataFrame:
    """Hourly bars from the feed the signals use later.

    The bachelor thesis trained on Polygon's bars of the whole market and then traded on IEX,
    a few percent of its volume: the network saw volumes it had never met.
    """
    today = dt.datetime.now(dt.timezone.utc).date()
    end = min(end, today - dt.timedelta(days=1))
    if start >= end:
        raise NetworkError("The training period has to start before it ends.")
    request = BarRequest(ticker, start, end, "1Hour", "split", "iex")
    return AlpacaBarSource().get_bars(request).rename(columns=str.capitalize)
