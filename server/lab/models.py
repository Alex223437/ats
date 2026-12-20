"""Trading strategies – fixed rules and learned models behind one interface.

A strategy turns the bars of one instrument into a target position for every bar
(``1`` long, ``0`` flat, ``-1`` short), decided with the information available at that
bar's close; ``lab.engine`` executes it at the next open. The signal at bar ``t`` never
depends on later bars (tested for every strategy).

* Rules have fixed, published parameters and need no fitting.
* Learned strategies are fitted once on the bars of several instruments up to a cutoff
  (``fit``) and then applied to any bars. Training is pooled across instruments: the
  features are scale-free (``lab.features``), and a single instrument's ~2,500 daily
  bars are too few for a model of its own. The target is the sign of the open-to-open
  return over ``horizon`` bars from the next open (``lab.labels``); the classifier's
  probability of a rise becomes a position through an entry threshold
  (``ProbabilityStrategy``). The scikit-learn classifiers here see the feature vector of
  the decision bar; the CNN-LSTM network in ``lab.neural`` sees a window of past bars.
* Every random element has a fixed seed, so a fit is reproducible.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from .data import validate_bars
from .features import DEFAULT_FEATURES, compute_features, feature_set_fingerprint, rsi
from .labels import training_set


class Strategy(ABC):
    """Target position per bar for one instrument."""

    name: str

    def fit(self, bars_by_symbol: Mapping[str, pd.DataFrame], end: pd.Timestamp | str) -> Strategy:
        """Learn from bars up to ``end`` (inclusive); rules have nothing to learn."""
        return self

    @abstractmethod
    def signal(self, bars: pd.DataFrame) -> pd.Series:
        """Target position (-1, 0, 1) for every bar of ``bars``."""

    def describe(self) -> dict[str, Any]:
        """Name and parameters, for experiment records and model manifests."""
        return {"name": self.name, "type": type(self).__name__}


class BuyAndHold(Strategy):
    """Always long: the benchmark every other strategy is compared with."""

    name = "buy_and_hold"

    def signal(self, bars: pd.DataFrame) -> pd.Series:
        validate_bars(bars)
        return pd.Series(1.0, index=bars.index, name=self.name)


class SmaCrossover(Strategy):
    """Long while the fast simple moving average of the close is above the slow one."""

    def __init__(self, fast: int = 50, slow: int = 200):
        if not 0 < fast < slow:
            raise ValueError("need 0 < fast < slow")
        self.fast, self.slow = fast, slow
        self.name = f"sma_{fast}_{slow}"

    def signal(self, bars: pd.DataFrame) -> pd.Series:
        validate_bars(bars)
        close = bars["close"]
        fast = close.rolling(self.fast, min_periods=self.fast).mean()
        slow = close.rolling(self.slow, min_periods=self.slow).mean()
        # Until the slow average exists the comparison is False: flat.
        return (fast > slow).astype("float64").rename(self.name)

    def describe(self) -> dict[str, Any]:
        return {**super().describe(), "fast": self.fast, "slow": self.slow}


class TimeSeriesMomentum(Strategy):
    """Long while the close is above its value ``lookback`` bars earlier.

    Time-series momentum (Moskowitz, Ooi and Pedersen, 2012): the sign of an
    instrument's own past 12-month return predicts its next month. The close is adjusted
    for splits and dividends, so the comparison is on total return. Long-only like the
    other rules; flat until ``lookback`` bars of history exist.
    """

    def __init__(self, lookback: int = 252):
        if lookback < 1:
            raise ValueError("lookback must be at least 1")
        self.lookback = lookback
        self.name = f"tsmom_{lookback}"

    def signal(self, bars: pd.DataFrame) -> pd.Series:
        validate_bars(bars)
        close = bars["close"]
        # Before `lookback` bars the shifted close is NaN and the comparison False: flat.
        return (close > close.shift(self.lookback)).astype("float64").rename(self.name)

    def describe(self) -> dict[str, Any]:
        return {**super().describe(), "lookback": self.lookback}


class RsiReversion(Strategy):
    """Mean reversion on Wilder's RSI: long from an oversold reading to an overbought one.

    Enters when RSI(``period``) closes below ``low`` and holds until it closes above
    ``high`` (Wilder, 1978: 14 bars, 30 / 70). Flat while the RSI is undefined. The RSI
    is the one of the feature ``rsi_14`` (``lab.features.rsi``).
    """

    def __init__(self, period: int = 14, low: float = 30.0, high: float = 70.0):
        if period < 1:
            raise ValueError("period must be at least 1")
        if not 0 < low < high < 100:
            raise ValueError("need 0 < low < high < 100")
        self.period, self.low, self.high = period, low, high
        self.name = f"rsi_{period}_{low:g}_{high:g}"

    def signal(self, bars: pd.DataFrame) -> pd.Series:
        validate_bars(bars)
        value = 100 * rsi(bars["close"], self.period)
        # Entry and exit events; between them the last event holds.
        event = pd.Series(np.nan, index=bars.index)
        event[value < self.low] = 1.0
        event[value > self.high] = 0.0
        return event.ffill().fillna(0.0).rename(self.name)

    def describe(self) -> dict[str, Any]:
        return {**super().describe(), "period": self.period, "low": self.low, "high": self.high}


class ProbabilityStrategy(Strategy):
    """Position from a learned probability that the return over ``horizon`` bars is positive.

    Long when the probability is at least ``entry``; with ``allow_short`` short when it
    is at most ``1 - entry``; flat otherwise and wherever the probability is undefined
    (a feature still in its warm-up). Subclasses implement ``fit`` and ``probability_up``.
    """

    def __init__(
        self,
        name: str,
        horizon: int = 1,
        entry: float = 0.55,
        allow_short: bool = False,
        features: tuple[str, ...] = DEFAULT_FEATURES,
    ):
        if not 0.5 <= entry < 1:
            raise ValueError("entry must be in [0.5, 1)")
        if horizon < 1:
            raise ValueError("horizon must be at least 1")
        self.name = name
        self.horizon, self.entry, self.allow_short = horizon, entry, allow_short
        self.features = tuple(features)
        self.trained_until_: pd.Timestamp | None = None
        self.training_rows_: int = 0

    @abstractmethod
    def probability_up(self, bars: pd.DataFrame) -> pd.Series:
        """Predicted probability of a positive return; NaN where it is undefined."""

    def signal(self, bars: pd.DataFrame) -> pd.Series:
        probability = self.probability_up(bars)
        position = np.where(probability >= self.entry, 1.0, 0.0)
        if self.allow_short:
            position = np.where(probability <= 1 - self.entry, -1.0, position)
        return pd.Series(position, index=bars.index, name=self.name)  # NaN p -> 0

    def fit_info(self) -> dict[str, Any]:
        """What the last fit used (and, for networks, how training went)."""
        return {"training_rows": self.training_rows_}

    def describe(self) -> dict[str, Any]:
        return {
            **super().describe(),
            "horizon": self.horizon,
            "entry": self.entry,
            "allow_short": self.allow_short,
            "features": list(self.features),
            "feature_set": feature_set_fingerprint(self.features),
            "trained_until": None if self.trained_until_ is None else str(self.trained_until_),
            "training_rows": self.training_rows_,
        }


class ClassifierStrategy(ProbabilityStrategy):
    """A scikit-learn classifier on the feature vector of the decision bar."""

    def __init__(
        self,
        name: str,
        estimator: Any,
        horizon: int = 1,
        entry: float = 0.55,
        allow_short: bool = False,
        features: tuple[str, ...] = DEFAULT_FEATURES,
    ):
        super().__init__(name, horizon, entry, allow_short, features)
        self.estimator = estimator
        self.model_ = None

    def fit(self, bars_by_symbol: Mapping[str, pd.DataFrame], end: pd.Timestamp | str) -> Strategy:
        parts = [
            training_set(bars, end=end, horizon=self.horizon, feature_names=self.features)
            for _, bars in sorted(bars_by_symbol.items())
        ]
        parts = [(X, r) for X, _, r in parts if len(X)]
        if not parts:
            raise ValueError("not enough training data before the cutoff")
        X = pd.concat([X for X, _ in parts], ignore_index=True)
        rises = pd.concat([r for _, r in parts], ignore_index=True) > 0
        if rises.nunique() < 2:
            raise ValueError("not enough training data before the cutoff (one class only)")
        self.model_ = clone(self.estimator).fit(X.to_numpy(), rises.astype(int).to_numpy())
        self.trained_until_ = pd.Timestamp(end)
        self.training_rows_ = len(X)
        return self

    def probability_up(self, bars: pd.DataFrame) -> pd.Series:
        """Predicted probability of a positive return; NaN where a feature is missing."""
        if self.model_ is None:
            raise RuntimeError(f"{self.name} is not fitted")
        table = compute_features(bars, self.features)
        complete = table.notna().all(axis=1).to_numpy()
        probability = np.full(len(table), np.nan)
        if complete.any():
            probability[complete] = self.model_.predict_proba(table.to_numpy()[complete])[:, 1]
        return pd.Series(probability, index=bars.index, name=f"{self.name}_p_up")

    def describe(self) -> dict[str, Any]:
        return {**super().describe(), "estimator": repr(self.estimator)}


def rules() -> list[Strategy]:
    """The fixed rules of the comparison with their published parameters.

    Buy-and-hold is the benchmark; the technical-analysis rules cover trend following
    (moving-average crossover, time-series momentum) and mean reversion (RSI).
    """
    return [BuyAndHold(), SmaCrossover(50, 200), TimeSeriesMomentum(252), RsiReversion(14, 30, 70)]


# Rule classes by name, for rebuilding a frozen rule from its manifest.
RULES: dict[str, type[Strategy]] = {
    cls.__name__: cls for cls in (BuyAndHold, SmaCrossover, TimeSeriesMomentum, RsiReversion)
}


def logistic_regression(C: float = 0.1, **kwargs: Any) -> ClassifierStrategy:
    """Regularised logistic regression on standardised features (scaler fitted in training).

    ``C`` is the inverse L2 regularisation strength; other keyword arguments go to
    ``ClassifierStrategy`` (name, horizon, entry, allow_short, features).
    """
    estimator = Pipeline(
        [
            ("scale", StandardScaler()),
            ("model", LogisticRegression(C=C, max_iter=2_000)),
        ]
    )
    return ClassifierStrategy(kwargs.pop("name", "logreg"), estimator, **kwargs)


def gradient_boosting(
    max_depth: int = 3,
    learning_rate: float = 0.05,
    max_iter: int = 200,
    l2_regularization: float = 1.0,
    **kwargs: Any,
) -> ClassifierStrategy:
    """Shallow gradient-boosted trees.

    No internal early stopping: scikit-learn would hold out a *random* validation subset,
    mixing days from the whole training period; the number of trees is a tuned parameter.
    """
    estimator = HistGradientBoostingClassifier(
        max_depth=max_depth,
        learning_rate=learning_rate,
        max_iter=max_iter,
        l2_regularization=l2_regularization,
        early_stopping=False,
        random_state=0,
    )
    return ClassifierStrategy(kwargs.pop("name", "gboost"), estimator, **kwargs)


__all__ = [
    "RULES",
    "BuyAndHold",
    "ClassifierStrategy",
    "ProbabilityStrategy",
    "RsiReversion",
    "SmaCrossover",
    "Strategy",
    "TimeSeriesMomentum",
    "gradient_boosting",
    "logistic_regression",
    "rules",
]
