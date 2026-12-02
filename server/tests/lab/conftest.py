from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


def _make_bars(n: int = 5, start: str = "2024-01-02 05:00", seed: int = 0) -> pd.DataFrame:
    """Valid daily bars in the canonical format."""
    rng = np.random.default_rng(seed)
    close = 100 * np.cumprod(1 + rng.normal(0, 0.01, n))
    open_ = close * (1 + rng.normal(0, 0.002, n))
    high = np.maximum(open_, close) * 1.01
    low = np.minimum(open_, close) * 0.99
    # Real trading days are irregular, so canonical bars never carry an index ``freq``.
    days = pd.date_range(start, periods=n, freq="D", tz="UTC").tolist()
    index = pd.DatetimeIndex(days, name="timestamp").as_unit("ns")
    return pd.DataFrame(
        {
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": rng.integers(1_000, 10_000, n).astype("float64"),
        },
        index=index,
    )


@pytest.fixture
def make_bars():
    return _make_bars


def _momentum_market(n: int, seed: int, phi: float = 0.4) -> pd.DataFrame:
    """Daily bars whose log returns follow AR(1): yesterday's move predicts today's sign."""
    rng = np.random.default_rng(seed)
    moves = np.zeros(n)
    noise = rng.normal(0, 0.01, n)
    for t in range(1, n):
        moves[t] = phi * moves[t - 1] + noise[t]
    close = 100 * np.exp(np.cumsum(moves))
    open_ = np.r_[close[0], close[:-1]] * np.exp(rng.normal(0, 0.0005, n))
    days = pd.date_range("2016-01-04 05:00", periods=n, freq="D", tz="UTC").tolist()
    return pd.DataFrame(
        {
            "open": open_,
            "high": np.maximum(open_, close) * 1.003,
            "low": np.minimum(open_, close) * 0.997,
            "close": close,
            "volume": rng.integers(1_000, 5_000, n).astype("float64"),
        },
        index=pd.DatetimeIndex(days, name="timestamp").as_unit("ns"),
    )


@pytest.fixture(scope="session")
def momentum_market():
    return _momentum_market
