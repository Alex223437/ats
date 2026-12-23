from sqlalchemy import Column, ForeignKey, Integer
from sqlalchemy.orm import relationship

from database import Base


class StrategyTicker(Base):
    """A ticker a strategy trades and the position its signals ask for."""

    __tablename__ = "strategy_tickers"

    id = Column(Integer, primary_key=True, index=True)
    strategy_id = Column(Integer, ForeignKey("strategies.id", ondelete="CASCADE"))
    user_stock_id = Column(Integer, ForeignKey("user_stocks.id", ondelete="CASCADE"))
    # 1 long, 0 out, -1 short. A stop loss empties the position but not this: as in the
    # backtest, the strategy buys again only after a sell signal.
    target = Column(Integer, nullable=False, default=0, server_default="0")

    strategy = relationship("Strategy", back_populates="tickers")
    user_stock = relationship("UserStock", back_populates="strategy_links")
