"""Model inputs computed from bars, using only information available at each bar.

Every feature at bar ``t`` depends on bars up to and including ``t`` (rolling windows
end at ``t``, exponential averages are recursive), so appending later bars never
changes an earlier value; ``tests/lab/test_features.py`` checks this property for
every feature. A value whose window is not filled yet is NaN.

Features are scale-free (returns, ratios, z-scores), so one model can be trained on
several instruments. The set is named and fixed: ``feature_set_fingerprint`` identifies
it in a frozen model's manifest.

Conventions: ``ret_k`` = log(close_t / close_{t-k}); ``vol_n`` = standard deviation of
daily log returns over n bars (not annualised); ``sma_dist_n`` = close / SMA_n - 1;
``rsi_14`` = RSI with Wilder smoothing (EWM, alpha = 1/14), scaled to [0, 1];
``macd_hist`` = (EMA12 - EMA26 - EMA9 of their difference) / close; ``bb_pct_b`` =
position within 20-bar Bollinger bands (2 sigma, population std); ``atr_14`` = average
true range (Wilder) / close; ``gap`` = log(open_t / close_{t-1}); ``range`` =
(high - low) / close; ``volume_z_20`` = z-score of log volume over 20 bars.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable

import numpy as np
import pandas as pd

from .data import validate_bars


def _log_return(close: pd.Series, k: int) -> pd.Series:
    return np.log(close / close.shift(k))


def _volatility(close: pd.Series, n: int) -> pd.Series:
    return _log_return(close, 1).rolling(n, min_periods=n).std()


def _sma_distance(close: pd.Series, n: int) -> pd.Series:
    return close / close.rolling(n, min_periods=n).mean() - 1


def _wilder(series: pd.Series, n: int) -> pd.Series:
    return series.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    """Wilder's RSI scaled to [0, 1] (shared by the feature and the RSI rule)."""
    delta = close.diff()
    gain = _wilder(delta.clip(lower=0), n)
    loss = _wilder(-delta.clip(upper=0), n)
    total = gain + loss
    # gain / total = 1 - 1 / (1 + RS); a flat stretch (no gains, no losses) is neutral.
    # "!= 0" keeps the warm-up NaN (a NaN comparison with "> 0" would replace it).
    return (gain / total).where(total != 0, 0.5)


def _macd_histogram(close: pd.Series) -> pd.Series:
    macd = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    histogram = macd - macd.ewm(span=9, adjust=False).mean()
    # The recursions start at the first bar; before 26 + 9 bars the value is noise.
    return (histogram / close).where(np.arange(len(close)) >= 34)


def _bollinger_pct_b(close: pd.Series, n: int = 20, width: float = 2.0) -> pd.Series:
    mean = close.rolling(n, min_periods=n).mean()
    std = close.rolling(n, min_periods=n).std(ddof=0)
    lower, upper = mean - width * std, mean + width * std
    return ((close - lower) / (upper - lower)).where(std != 0, 0.5)


def _atr(bars: pd.DataFrame, n: int = 14) -> pd.Series:
    previous_close = bars["close"].shift(1)
    true_range = pd.concat(
        [
            bars["high"] - bars["low"],
            (bars["high"] - previous_close).abs(),
            (bars["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1, skipna=False)
    return _wilder(true_range, n) / bars["close"]


def _volume_z(volume: pd.Series, n: int = 20) -> pd.Series:
    log_volume = np.log1p(volume)
    mean = log_volume.rolling(n, min_periods=n).mean()
    std = log_volume.rolling(n, min_periods=n).std()
    return ((log_volume - mean) / std).where(std != 0, 0.0)


FEATURES: dict[str, Callable[[pd.DataFrame], pd.Series]] = {
    **{f"ret_{k}": (lambda b, k=k: _log_return(b["close"], k)) for k in (1, 5, 10, 20, 60)},
    **{f"vol_{n}": (lambda b, n=n: _volatility(b["close"], n)) for n in (20, 60)},
    **{f"sma_dist_{n}": (lambda b, n=n: _sma_distance(b["close"], n)) for n in (10, 50, 200)},
    "rsi_14": lambda b: rsi(b["close"], 14),
    "macd_hist": lambda b: _macd_histogram(b["close"]),
    "bb_pct_b": lambda b: _bollinger_pct_b(b["close"]),
    "atr_14": lambda b: _atr(b, 14),
    "gap": lambda b: np.log(b["open"] / b["close"].shift(1)),
    "range": lambda b: (b["high"] - b["low"]) / b["close"],
    "volume_z_20": lambda b: _volume_z(b["volume"], 20),
}
DEFAULT_FEATURES: tuple[str, ...] = tuple(FEATURES)

# Bump whenever a definition above changes: frozen models record it with their features.
DEFINITIONS_VERSION = "1"

# Bars needed before every default feature is defined (sma_dist_200).
WARMUP_BARS = 200
# Exponential averages start at the first bar given; after this many bars the effect of
# the starting point is below 1e-9, so a daily run on recent history matches a backtest
# computed from the beginning of the data.
HISTORY_BARS = 500


def compute_features(
    bars: pd.DataFrame, names: tuple[str, ...] | list[str] = DEFAULT_FEATURES
) -> pd.DataFrame:
    """Feature table aligned with ``bars`` (float64, NaN during each warm-up)."""
    validate_bars(bars)
    unknown = sorted(set(names) - set(FEATURES))
    if unknown:
        raise ValueError(f"unknown features: {unknown}")
    columns = {name: FEATURES[name](bars).astype("float64") for name in names}
    return pd.DataFrame(columns, index=bars.index)


def feature_set_fingerprint(names: tuple[str, ...] | list[str] = DEFAULT_FEATURES) -> str:
    """Short identifier of a feature set (definitions version and names in order)."""
    payload = "\n".join([f"v{DEFINITIONS_VERSION}", *names])
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


__all__ = [
    "DEFAULT_FEATURES",
    "DEFINITIONS_VERSION",
    "FEATURES",
    "HISTORY_BARS",
    "WARMUP_BARS",
    "compute_features",
    "feature_set_fingerprint",
    "rsi",
]
