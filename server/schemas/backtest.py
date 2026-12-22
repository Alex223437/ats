import datetime as dt

from pydantic import BaseModel, Field


class BacktestRequest(BaseModel):
    """Up to four saved strategies on one ticker and period, against buy-and-hold."""

    strategy_ids: list[int] = Field(min_length=1, max_length=4)
    ticker: str = Field(min_length=1, max_length=12)
    start_date: dt.date
    end_date: dt.date
    allow_short: bool = False
    slippage_bps: float = Field(5.0, ge=0, le=200)
