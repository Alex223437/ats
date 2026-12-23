"""The Trading page: positions and orders of the connected account, orders by hand.

A request the broker refuses raises ``BrokerError``; main.py answers with its reason.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from database import get_db
from routes.auth import CurrentUser
from routes.broker import broker_of
from schemas.order import OrderCreate
from schemas.ticker import Ticker
from services.alpaca import AlpacaAccount, account_of

trades_router = APIRouter()

LATEST_ORDERS = 50


def connected_account(user: CurrentUser, db: Annotated[Session, Depends(get_db)]) -> AlpacaAccount:
    return account_of(broker_of(user, db))


Account = Annotated[AlpacaAccount, Depends(connected_account)]


def _number(value: Any) -> float | None:
    return None if value is None else float(value)


def _order(order: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": order["id"],
        "symbol": order["symbol"],
        "side": order["side"],
        "type": order["type"],
        "status": order["status"],
        "qty": _number(order.get("qty")),  # None for an amount in dollars
        "notional": _number(order.get("notional")),
        "filled_qty": _number(order.get("filled_qty")),
        "filled_avg_price": _number(order.get("filled_avg_price")),
        "submitted_at": order.get("submitted_at"),
        "filled_at": order.get("filled_at"),
    }


@trades_router.get("/trades")
def get_positions(account: Account):
    numbers = (
        "qty",
        "avg_entry_price",
        "current_price",
        "market_value",
        "unrealized_pl",
        "unrealized_plpc",
    )
    return [
        {"symbol": position["symbol"], **{name: _number(position.get(name)) for name in numbers}}
        for position in account.positions()
    ]


@trades_router.get("/orders")
def get_orders(account: Account):
    """The latest orders in any state: a market order fills before the page can show it."""
    return [_order(order) for order in account.orders("all", LATEST_ORDERS)]


@trades_router.post("/orders")
def create_order(order: OrderCreate, account: Account):
    return _order(account.submit(order.to_alpaca()))


@trades_router.delete("/orders/{order_id}")
def cancel_order(order_id: str, account: Account):
    account.cancel(order_id)
    return {"message": "Order canceled"}


@trades_router.delete("/trades/{symbol}")
def close_position(symbol: Ticker, account: Account):
    return _order(account.close(symbol))
