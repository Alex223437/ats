from sqlalchemy import Column, Integer, String, DateTime, func
from sqlalchemy.orm import relationship
from database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    password = Column(String, nullable=False)
    created_at = Column(DateTime, default=func.now(), nullable=False)  
    updated_at = Column(DateTime, default=func.now(), onupdate=func.now(), nullable=False)  
    # In the order they were added, also after a change of a row.
    stocks = relationship(
        "UserStock", back_populates="user", cascade="all, delete", order_by="UserStock.id"
    )
    strategies = relationship("Strategy", back_populates="user", cascade="all, delete")
    brokers = relationship("UserBroker", back_populates="user", cascade="all, delete-orphan")
    signals = relationship("SignalLog", back_populates="user", cascade="all, delete-orphan")
    preferences = relationship("UserPreferences", back_populates="user", uselist=False, cascade="all, delete")