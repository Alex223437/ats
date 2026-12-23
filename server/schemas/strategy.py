from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from schemas.ticker import Ticker
from services.rule_engine import INDICATORS

Mode = Literal["Manual", "NotifyOnly", "SemiAuto", "FullAuto"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class Signal(BaseModel):
    indicator: str
    value: float
    operator: Literal["<", "<=", "==", ">=", ">"] | None = ">"


class OrderSize(BaseModel):
    """How much an order buys: dollars, percent of the cash, or else shares."""

    trade_amount: float = Field(gt=0, le=10_000_000)
    use_notional: bool = False
    use_balance_percent: bool = False
    # Whether a sell signal may open a short position when nothing is held.
    allow_short: bool = False

    @model_validator(mode="after")
    def check_size(self):
        if self.use_notional and self.use_balance_percent:
            raise ValueError("The size is either in dollars or in percent of the balance.")
        if self.use_balance_percent and self.trade_amount > 100:
            raise ValueError("An order can use at most 100 % of the balance.")
        if self.use_notional and self.trade_amount < 1:
            raise ValueError("Alpaca takes orders from $1.")
        if self.allow_short and not self.whole_shares:
            raise ValueError("Only whole shares can be sold short, set the size in shares.")
        return self

    @property
    def whole_shares(self) -> bool:
        in_shares = not (self.use_notional or self.use_balance_percent)
        return in_shares and float(self.trade_amount).is_integer()


class CustomStrategyCreate(OrderSize):
    """A strategy made of indicator rules."""

    strategy_type: Literal["custom"] = "custom"
    title: Title
    buy_signals: list[Signal]
    sell_signals: list[Signal]
    signal_logic: Literal["AND", "OR"]
    confirmation_candles: int = Field(ge=1, le=50)
    default_timeframe: Literal["1Min", "5Min", "1H", "1D"]
    market_check_frequency: Literal["1 Minute", "5 Minutes", "15 Minutes", "1 Hour", "1 Day"]
    automation_mode: Mode
    stop_loss: float | None = Field(None, ge=0)
    take_profit: float | None = Field(None, ge=0)
    sl_tp_is_percent: bool = True

    @field_validator("buy_signals", "sell_signals")
    @classmethod
    def known_indicators(cls, rules):
        # The rule engine's indicators; saved strategies from before are read as they are.
        unknown = {rule.indicator for rule in rules} - set(INDICATORS)
        if unknown:
            names, known = ", ".join(sorted(unknown)), ", ".join(INDICATORS)
            raise ValueError(f"Unknown indicator {names}; use one of {known}.")
        return rules

    @model_validator(mode="after")
    def check_exits(self):
        if (self.stop_loss or self.take_profit) and not self.whole_shares:
            raise ValueError("Stop loss and take profit need a size in whole shares.")
        if self.stop_loss and self.sl_tp_is_percent and self.stop_loss >= 100:
            raise ValueError("A stop loss of 100 % or more never sells.")
        return self


class NetworkStrategyCreate(OrderSize):
    """A strategy with a neural network of its own; it trades the ticker it learns."""

    strategy_type: Literal["ml_tf"] = "ml_tf"
    title: Title
    training_ticker: Ticker
    training_from_date: dt.date
    training_to_date: dt.date
    automation_mode: Mode

    @model_validator(mode="after")
    def check_period(self):
        if self.training_from_date >= self.training_to_date:
            raise ValueError("The training period has to start before it ends.")
        return self


StrategyCreate = Annotated[
    CustomStrategyCreate | NetworkStrategyCreate, Field(discriminator="strategy_type")
]


class StrategyResponse(BaseModel):
    """A saved strategy; fields that its kind does not use are left out or null."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    strategy_type: str
    title: str
    tickers: list[str]
    is_enabled: bool
    last_checked: dt.datetime | None
    last_error: str | None
    # By ticker: the last signal it gave, and the shares it holds (negative: sold short).
    last_signals: dict[str, str] = {}
    holds: dict[str, float] = {}

    trade_amount: float
    use_notional: bool
    use_balance_percent: bool
    allow_short: bool
    automation_mode: str

    buy_signals: list[Signal] | None = None
    sell_signals: list[Signal] | None = None
    signal_logic: str | None = None
    confirmation_candles: int | None = None
    default_timeframe: str | None = None
    market_check_frequency: str | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    sl_tp_is_percent: bool | None = None

    training_ticker: str | None = None
    training_from_date: dt.date | None = None
    training_to_date: dt.date | None = None
    last_trained_at: dt.datetime | None = None

    @field_validator("buy_signals", "sell_signals", mode="before")
    @classmethod
    def rules(cls, rules):
        return rules or None  # a network has none; the database keeps an empty object

    @field_validator("tickers", mode="before")
    @classmethod
    def names(cls, links):
        return [link if isinstance(link, str) else link.user_stock.ticker for link in links]


class StrategyTickerLink(BaseModel):
    tickers: list[Ticker]
