"""Trading simulation (backtest) without look-ahead; see ``simulator`` for the model."""

from .config import CostModel, ExecutionConfig
from .simulator import EXIT_REASONS, TRADE_COLUMNS, BacktestResult, run_backtest

__all__ = [
    "EXIT_REASONS",
    "TRADE_COLUMNS",
    "BacktestResult",
    "CostModel",
    "ExecutionConfig",
    "run_backtest",
]
