"""Safe evaluation of rule-strategy conditions.

Replaces the former ``eval()``-based implementation. Conditions such as
``"RSI < 30 and EMA_10 > SMA_10"`` are parsed into a Python AST and only a small
whitelist of nodes is interpreted: column names, numbers, comparisons,
``and``/``or``/``not``, ``&``/``|``/``~`` and basic arithmetic. Anything else
(function calls, attribute access, subscripts, strings, ...) is rejected.
"""

from __future__ import annotations

import ast
import operator
from collections.abc import Callable
from functools import reduce
from typing import Any

import pandas as pd

_COMPARISONS: dict[type[ast.cmpop], Callable[[Any, Any], Any]] = {
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}
_ARITHMETIC: dict[type[ast.operator], Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


class UnsafeExpressionError(ValueError):
    """The condition uses a construct outside the whitelist or an unknown name."""


def eval_expr(expr: str, df: pd.DataFrame) -> pd.Series:
    """Evaluate a condition row by row and return a boolean Series aligned to ``df``.

    An invalid condition yields ``False`` for every row (no trading signal), as
    before. The former fallback Series had a default RangeIndex, so assigning it
    to a frame indexed by time produced NaN values, which are truthy and could
    open positions; the result is now always aligned to ``df.index``.
    """
    try:
        result = _evaluate(ast.parse(expr, mode="eval").body, df)
    except (SyntaxError, UnsafeExpressionError, TypeError, ValueError) as exc:
        print(f"Error in eval_expr: {exc}")
        print(f"Error: {expr}")
        return pd.Series(False, index=df.index)
    return _as_bool(result, df)


def _evaluate(node: ast.AST, df: pd.DataFrame) -> Any:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (bool, int, float)):
            return node.value
        raise UnsafeExpressionError(f"unsupported constant {node.value!r}")

    if isinstance(node, ast.Name):
        if node.id in df.columns:
            return df[node.id]
        raise UnsafeExpressionError(f"unknown name {node.id!r}")

    if isinstance(node, ast.BoolOp):
        values = [_as_bool(_evaluate(value, df), df) for value in node.values]
        combine = operator.and_ if isinstance(node.op, ast.And) else operator.or_
        return reduce(combine, values)

    if isinstance(node, ast.UnaryOp):
        operand = _evaluate(node.operand, df)
        if isinstance(node.op, (ast.Not, ast.Invert)):
            return ~_as_bool(operand, df)
        if isinstance(node.op, ast.USub):
            return -operand
        if isinstance(node.op, ast.UAdd):
            return +operand

    if isinstance(node, ast.Compare):
        left = _evaluate(node.left, df)
        results = []
        for op, comparator in zip(node.ops, node.comparators, strict=True):
            right = _evaluate(comparator, df)
            compare = _COMPARISONS.get(type(op))
            if compare is None:
                raise UnsafeExpressionError(f"unsupported comparison {type(op).__name__}")
            results.append(_as_bool(compare(left, right), df))
            left = right
        return reduce(operator.and_, results)

    if isinstance(node, ast.BinOp):
        left, right = _evaluate(node.left, df), _evaluate(node.right, df)
        if isinstance(node.op, (ast.BitAnd, ast.BitOr)):
            combine = operator.and_ if isinstance(node.op, ast.BitAnd) else operator.or_
            return combine(_as_bool(left, df), _as_bool(right, df))
        arithmetic = _ARITHMETIC.get(type(node.op))
        if arithmetic is not None:
            return arithmetic(left, right)

    raise UnsafeExpressionError(f"unsupported expression element {type(node).__name__}")


def _as_bool(value: Any, df: pd.DataFrame) -> pd.Series:
    if isinstance(value, pd.Series):
        return value.reindex(df.index).fillna(False).astype(bool)
    return pd.Series(bool(value), index=df.index)
