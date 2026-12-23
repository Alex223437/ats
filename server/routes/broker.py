from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import User, UserBroker
from routes.auth import CurrentUser
from schemas.broker import BrokerConnectionResponse, UserBrokerSettingsUpdate
from services.alpaca import AlpacaAccount, BrokerError, account_of, total_profit

broker_router = APIRouter(prefix="/user/brokers", tags=["Brokers"])


def broker_of(user: User, db: Session, name: str = "alpaca") -> UserBroker:
    broker = db.query(UserBroker).filter_by(user_id=user.id, broker=name.lower()).first()
    if broker is None:
        raise HTTPException(status_code=404, detail="Alpaca is not connected")
    return broker


@broker_router.post("", response_model=BrokerConnectionResponse)
def connect_broker(
    data: UserBrokerSettingsUpdate, user: CurrentUser, db: Annotated[Session, Depends(get_db)]
):
    """Connect the account, or replace the keys of the connected one; the keys must work."""
    AlpacaAccount(data.api_key, data.api_secret, data.base_url).account()

    broker = db.query(UserBroker).filter_by(user_id=user.id, broker=data.broker).first()
    if broker is None:
        broker = UserBroker(user_id=user.id, broker=data.broker)
        db.add(broker)
    broker.api_key, broker.api_secret = data.api_key, data.api_secret
    broker.base_url, broker.is_connected = data.base_url, True
    db.commit()
    db.refresh(broker)
    return broker


@broker_router.get("", response_model=list[BrokerConnectionResponse])
def get_connected_brokers(user: CurrentUser, db: Annotated[Session, Depends(get_db)]):
    return db.query(UserBroker).filter_by(user_id=user.id).all()


@broker_router.delete("/{broker_name}")
def disconnect_broker(broker_name: str, user: CurrentUser, db: Annotated[Session, Depends(get_db)]):
    db.delete(broker_of(user, db, broker_name))
    db.commit()
    return {"success": True, "message": f"{broker_name} disconnected"}


@broker_router.get("/{broker_name}/check")
def check_broker_connection(
    broker_name: str, user: CurrentUser, db: Annotated[Session, Depends(get_db)]
):
    """The state of the account; ``connected`` is false when its keys do not work."""
    broker = broker_of(user, db, broker_name)
    try:
        client = account_of(broker)
        account = client.account()
        profit = total_profit(account, client.fills())
    except BrokerError as error:
        return {"connected": False, "error": str(error)}

    return {
        "connected": True,
        "paper": client.paper,
        "account_status": account["status"],
        "cash": float(account["cash"]),
        "buying_power": float(account["buying_power"]),
        "portfolio_value": float(account["portfolio_value"]),
        "today_pnl": round(float(account["equity"]) - float(account["last_equity"]), 2),
        "total_pnl": profit,
    }
