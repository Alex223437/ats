"""Configuration of the trading simulation."""

from __future__ import annotations

from dataclasses import dataclass, field

_BPS = 10_000


@dataclass(frozen=True)
class CostModel:
    """Trading costs, all in basis points (1 bp = 0.01 %).

    * ``commission_bps`` – fee per fill as a fraction of the traded notional;
    * ``slippage_bps`` – adverse move of every fill price against the reference
      price (buy higher, sell lower); covers the spread and market impact;
    * ``borrow_bps_per_year`` – annual fee for borrowing shares, charged on the
      market value of a short position at every bar close.
    """

    commission_bps: float = 0.0
    slippage_bps: float = 0.0
    borrow_bps_per_year: float = 0.0

    def __post_init__(self) -> None:
        for name in ("commission_bps", "slippage_bps", "borrow_bps_per_year"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must not be negative")

    @property
    def commission_rate(self) -> float:
        return self.commission_bps / _BPS

    @property
    def slippage_rate(self) -> float:
        return self.slippage_bps / _BPS

    @property
    def borrow_rate_per_year(self) -> float:
        return self.borrow_bps_per_year / _BPS


@dataclass(frozen=True)
class ExecutionConfig:
    """How signals are turned into trades.

    ``stop_loss`` and ``take_profit`` are fractions of the entry fill price
    (``0.02`` = 2 %); ``None`` disables them. With ``allow_short=False`` a short
    signal (-1) means "be flat". ``periods_per_year`` converts the annual borrow
    fee to one bar (252 for daily bars).
    """

    initial_capital: float = 100_000.0
    costs: CostModel = field(default_factory=CostModel)
    stop_loss: float | None = None
    take_profit: float | None = None
    allow_short: bool = True
    close_at_end: bool = True
    periods_per_year: int = 252

    def __post_init__(self) -> None:
        if self.initial_capital <= 0:
            raise ValueError("initial_capital must be positive")
        if self.stop_loss is not None and not 0 < self.stop_loss < 1:
            raise ValueError(f"stop_loss must be between 0 and 1, got {self.stop_loss}")
        if self.take_profit is not None and self.take_profit <= 0:
            raise ValueError(f"take_profit must be positive, got {self.take_profit}")
        if self.periods_per_year <= 0:
            raise ValueError("periods_per_year must be positive")
