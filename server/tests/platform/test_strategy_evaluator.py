from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from utils.strategy_evaluator import eval_expr


@pytest.fixture
def df() -> pd.DataFrame:
    index = pd.DatetimeIndex(
        pd.date_range("2024-01-01", periods=5, freq="D", tz="UTC").tolist(), name="timestamp"
    )
    return pd.DataFrame(
        {
            "RSI": [20.0, 35.0, 50.0, np.nan, 80.0],
            "EMA_10": [10.0, 11.0, 12.0, 13.0, 14.0],
            "SMA_10": [11.0, 11.0, 11.0, 11.0, 11.0],
            "Close": [100.0, 101.0, 102.0, 103.0, 104.0],
        },
        index=index,
    )


def values(series: pd.Series) -> list[bool]:
    return series.tolist()


def test_simple_comparison(df):
    assert values(eval_expr("RSI < 30", df)) == [True, False, False, False, False]


def test_and_or_not(df):
    assert values(eval_expr("RSI < 60 and EMA_10 > SMA_10", df)) == [
        False,
        False,
        True,
        False,
        False,
    ]
    assert values(eval_expr("RSI < 30 or RSI > 70", df)) == [True, False, False, False, True]
    assert values(eval_expr("not RSI < 30", df)) == [False, True, True, True, True]


def test_bitwise_operators_and_chained_comparison(df):
    assert values(eval_expr("(RSI > 30) & (RSI < 60)", df)) == [False, True, True, False, False]
    assert values(eval_expr("30 < RSI < 60", df)) == [False, True, True, False, False]
    assert values(eval_expr("~(RSI > 30)", df)) == [True, False, False, True, False]


def test_arithmetic_and_negative_numbers(df):
    assert values(eval_expr("Close > SMA_10 * 9.25", df)) == [False, False, True, True, True]
    assert values(eval_expr("EMA_10 - SMA_10 > -0.5", df)) == [False, True, True, True, True]


def test_missing_values_never_produce_a_signal(df):
    result = eval_expr("RSI > 0", df)
    assert not result.iloc[3]


def test_result_is_aligned_boolean_series(df):
    result = eval_expr("RSI < 30", df)
    assert result.index.equals(df.index)
    assert result.dtype == bool


@pytest.mark.parametrize(
    "expr",
    [
        "__import__('os').system('echo pwned')",
        "Close.__class__",
        "().__class__.__bases__",
        "(lambda: 1)()",
        "Close[0] > 1",
        "'abc' == 'abc'",
        "UNKNOWN_COLUMN > 1",
        "RSI <",
        "RSI in [1, 2]",
    ],
)
def test_invalid_or_unsafe_expressions_give_no_signal(df, expr):
    result = eval_expr(expr, df)
    assert result.index.equals(df.index)
    assert not result.any()


def test_failed_condition_does_not_turn_into_nan_signals(df):
    """Regression: the old fallback had a RangeIndex, giving truthy NaN after assignment."""
    df = df.copy()
    df["Buy"] = eval_expr("UNKNOWN_COLUMN > 1", df)
    assert df["Buy"].dtype == bool
    assert not df["Buy"].any()
