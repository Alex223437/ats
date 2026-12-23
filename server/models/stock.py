from sqlalchemy import Column, Integer, String, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from database import Base

class UserStock(Base):
    __tablename__ = "user_stocks"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"))
    ticker = Column(String, nullable=False)

    user = relationship("User", back_populates="stocks")
    # Without the cascade a removed ticker left its links behind with nothing at the end.
    strategy_links = relationship(
        "StrategyTicker", back_populates="user_stock", cascade="all, delete-orphan"
    )

    __table_args__ = (UniqueConstraint('user_id', 'ticker'),)
