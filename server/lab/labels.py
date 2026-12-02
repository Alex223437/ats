"""Prediction targets aligned with the execution model of ``lab.engine``.

A signal decided at the close of bar ``t`` is executed at the open of bar ``t + 1``,
so the return a model should predict at ``t`` starts at that open::

    forward_return_h(t) = open[t + 1 + h] / open[t + 1] - 1

(holding from the next open for ``h`` bars). The last ``h + 1`` bars have no label:
their outcome lies beyond the data. ``training_set`` computes features and labels on
the bars up to the training cutoff only, so no price after the cutoff can reach the
model; dropping the unlabelled rows is exactly the purge of the label horizon at the
end of the training window.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data import validate_bars
from .features import DEFAULT_FEATURES, compute_features


def forward_return(bars: pd.DataFrame, horizon: int = 1) -> pd.Series:
    """Open-to-open return from the next bar's open over ``horizon`` bars (NaN at the end)."""
    if horizon < 1:
        raise ValueError("horizon must be at least 1")
    opens = bars["open"]
    return (opens.shift(-(horizon + 1)) / opens.shift(-1) - 1).rename(f"fwd_return_{horizon}")


def direction(returns: pd.Series, threshold: float = 0.0) -> pd.Series:
    """1 above ``threshold``, -1 below ``-threshold``, 0 in between; NaN stays NaN."""
    if threshold < 0:
        raise ValueError("threshold must not be negative")
    values = np.select([returns > threshold, returns < -threshold], [1.0, -1.0], 0.0)
    return pd.Series(values, index=returns.index, name="direction").where(returns.notna())


def training_set(
    bars: pd.DataFrame,
    end: pd.Timestamp | str | None = None,
    horizon: int = 1,
    threshold: float = 0.0,
    feature_names: tuple[str, ...] | list[str] = DEFAULT_FEATURES,
) -> tuple[pd.DataFrame, pd.Series, pd.Series]:
    """Features ``X``, direction labels ``y`` and forward returns ``r`` from bars up to ``end``.

    Only bars with a timestamp <= ``end`` are used (all bars when ``end`` is None);
    rows with a missing feature (warm-up) or label (last ``horizon + 1`` bars) are dropped.
    """
    validate_bars(bars)
    if end is not None:
        end = pd.Timestamp(end)
        if end.tzinfo is None:
            end = end.tz_localize("UTC")
        bars = bars.loc[bars.index <= end]
    features = compute_features(bars, feature_names)
    returns = forward_return(bars, horizon)
    labels = direction(returns, threshold)
    complete = features.notna().all(axis=1) & returns.notna()
    return features[complete], labels[complete], returns[complete]


__all__ = ["direction", "forward_return", "training_set"]
