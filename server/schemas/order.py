from typing import Literal

from pydantic import BaseModel, Field, model_validator

from schemas.ticker import Ticker

Price = float | None


class OrderCreate(BaseModel):
    """An order placed by hand: a number of shares, or an amount in dollars."""

    symbol: Ticker
    side: Literal["buy", "sell"]
    order_type: Literal["market", "limit", "stop", "stop_limit", "trailing_stop"]
    time_in_force: Literal["day", "gtc"]

    qty: float | None = Field(None, gt=0)
    notional: float | None = Field(None, gt=0)

    limit_price: Price = Field(None, gt=0)
    stop_price: Price = Field(None, gt=0)
    trail_price: Price = Field(None, gt=0)
    trail_percent: Price = Field(None, gt=0)

    @model_validator(mode="after")
    def check(self):
        if (self.qty is None) == (self.notional is None):
            raise ValueError("Enter either a number of shares or an amount in dollars")
        if self.notional and (self.order_type != "market" or self.time_in_force != "day"):
            raise ValueError("An amount in dollars trades at market and is valid today")
        if self.order_type in ("limit", "stop_limit") and self.limit_price is None:
            raise ValueError("Enter the limit price")
        if self.order_type in ("stop", "stop_limit") and self.stop_price is None:
            raise ValueError("Enter the stop price")
        if self.order_type == "trailing_stop" and (
            (self.trail_price is None) == (self.trail_percent is None)
        ):
            raise ValueError("Enter the distance of the stop either in dollars or in percent")
        return self

    def to_alpaca(self) -> dict:
        prices = ("limit_price", "stop_price", "trail_price", "trail_percent")
        order = {
            "symbol": self.symbol,
            "side": self.side,
            "type": self.order_type,
            "time_in_force": self.time_in_force,
            "qty": None if self.qty is None else str(self.qty),
            "notional": None if self.notional is None else str(round(self.notional, 2)),
            **{name: _text(getattr(self, name)) for name in prices},
        }
        return {key: value for key, value in order.items() if value is not None}


def _text(price: Price) -> str | None:
    return None if price is None else str(price)
