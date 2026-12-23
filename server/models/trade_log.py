from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import relationship

from database import Base


class TradeLog(Base):
    """One order of a strategy at the broker, from sending it to its fill."""

    __tablename__ = "trade_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    strategy_id = Column(Integer, ForeignKey("strategies.id", ondelete="CASCADE"), nullable=False)
    signal_id = Column(Integer, ForeignKey("signal_logs.id", ondelete="SET NULL"), nullable=True)
    symbol = Column(String, nullable=False)
    action = Column(String, nullable=False)  # buy or sell
    reason = Column(String, nullable=False, default="signal", server_default="signal")

    # Shares ordered (an estimate for an amount in dollars) and shares filled so far.
    quantity = Column(Float, nullable=False)
    filled_quantity = Column(Float, nullable=False, default=0.0, server_default="0")
    # The price at the signal, then the average price of the fill.
    price = Column(Float, nullable=False)
    # What the fill earned in dollars, only for one that closes a position.
    pnl = Column(Float, nullable=True)

    # The state of the order at Alpaca; "pending" before it answered.
    status = Column(String, default="pending")
    client_order_id = Column(String, nullable=True, unique=True)
    broker_order_id = Column(String, nullable=True)
    timestamp = Column(DateTime, default=func.now(), nullable=False)
    filled_at = Column(DateTime, nullable=True)

    strategy = relationship("Strategy", back_populates="trades")
