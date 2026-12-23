"""The neural network of the bachelor thesis: its data, and one short training for real."""

from __future__ import annotations

import datetime as dt
import importlib.util
import os

import numpy as np
import pandas as pd
import pytest

from services import network

pytest.importorskip("ta")
HAVE_TF = importlib.util.find_spec("tensorflow") is not None
if os.getenv("REQUIRE_TENSORFLOW") == "1" and not HAVE_TF:
    raise RuntimeError("REQUIRE_TENSORFLOW=1, but TensorFlow is not installed")


def bars(n=700, seed=1):
    rng = np.random.default_rng(seed)
    index = pd.date_range("2025-01-01", periods=n, freq="h", tz="UTC")
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.006, n)))
    frame = {"Open": close * 0.999, "High": close * 1.004, "Low": close * 0.996, "Close": close}
    return pd.DataFrame({**frame, "Volume": rng.integers(1_000, 90_000, n)}, index=index)


@pytest.fixture(autouse=True)
def own_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(network, "NETWORKS_DIR", tmp_path)


def test_a_label_is_what_the_price_did_in_the_next_three_bars():
    close = pd.Series([100, 100, 100, 100.8, 100, 99.3, 100.0])
    labels = network.labels(close)
    assert list(labels[:4]) == ["buy", "hold", "sell", "sell"]
    assert labels[4:].isna().all()


def test_a_sequence_ends_before_the_bar_it_speaks_about():
    x = network._sequences(np.arange(40, dtype=float).reshape(-1, 1))
    assert x.shape == (10, 30, 1)
    assert (x[0, 0, 0], x[0, -1, 0]) == (0, 29)  # for bar 30


def test_the_features_need_a_few_hours_of_history_and_are_all_there():
    features = network.features(bars())
    assert list(features.columns) == network.FEATURES
    assert 650 < len(features) < 700
    assert not features.isna().any().any()


def test_what_cannot_be_trained_is_refused_with_the_reason():
    with pytest.raises(network.NetworkError, match="the network needs 500"):
        network.train(1, bars(400))
    flat = bars()
    flat["Close"] = 100 + np.random.default_rng(0).normal(0, 0.01, len(flat))
    with pytest.raises(network.NetworkError, match="hardly moved"):
        network.train(1, flat)
    with pytest.raises(network.NetworkError, match="before it ends"):
        network.training_bars("SPY", dt.date(2025, 1, 1), dt.date(2025, 1, 1))
    with pytest.raises(network.NetworkError, match="not trained yet"):
        network.predict(1, bars())


def test_the_training_reads_the_feed_of_the_signals(monkeypatch):
    seen = []

    class Source:
        def get_bars(self, request):
            seen.append(request)
            return bars().rename(columns=str.lower)

    monkeypatch.setattr(network, "AlpacaBarSource", Source)
    tomorrow = dt.date.today() + dt.timedelta(days=1)
    assert "Close" in network.training_bars("SPY", dt.date(2024, 1, 1), tomorrow)
    assert (seen[0].timeframe, seen[0].feed, seen[0].adjustment) == ("1Hour", "iex", "split")
    assert seen[0].end.date() < dt.date.today()  # the running day is not over


@pytest.mark.skipif(not HAVE_TF, reason="TensorFlow is not installed")
def test_a_trained_network_speaks_about_every_bar_and_can_be_deleted():
    network.train(7, bars(), epochs=1)
    assert network.exists(7) and not network.exists(8)

    later = bars(200, seed=2)
    predictions = network.predict(7, later)
    assert predictions.index[-1] == later.index[-1]
    assert len(predictions) == len(network.features(later)) - network.SEQUENCE
    assert set(predictions["signal"]) <= {"buy", "hold", "sell"}
    assert predictions["confidence"].between(1 / 3 - 1e-6, 1).all()
    assert network.predict(7, bars(45)).empty  # too short to say anything

    assert network.delete(7) and not network.exists(7)
    assert not network.delete(7)
