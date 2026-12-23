from datetime import datetime

from sqlalchemy import JSON, Boolean, Column, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from database import Base


class SignalLog(Base):
    """A signal of a strategy and what came of it."""

    __tablename__ = "signal_logs"

    id = Column(Integer, primary_key=True, index=True)

    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    strategy_id = Column(Integer, ForeignKey("strategies.id", ondelete="CASCADE"), nullable=False)

    ticker = Column(String, nullable=False)
    action = Column(String, nullable=False)
    price = Column(Float, nullable=False)
    debug_data = Column(JSON, nullable=True)  # the bar of the signal and its indicators
    executed = Column(Boolean, default=False)  # whether it sent an order
    result = Column(String, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)

    strategy = relationship("Strategy", back_populates="signals")
    user = relationship("User", back_populates="signals")
