import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, JSON, Text
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

class StrategyProfile(Base):
    """Represents the strategy configuration, risk profiles, and operational parameters."""
    __tablename__ = "strategy_profiles"
    
    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    risk_appetite = Column(String(50), nullable=False)  # conservative, moderate, aggressive
    goals = Column(Text, nullable=True)
    rules = Column(JSON, nullable=True)  # List of operational rules
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow, nullable=False)
    
    triggers = relationship("Trigger", back_populates="strategy", cascade="all, delete-orphan")
    decisions = relationship("Decision", back_populates="strategy")
    trades = relationship("Trade", back_populates="strategy")


class Trigger(Base):
    """Represents a sensing trigger configured for a strategy (e.g., RSI limit, price cross)."""
    __tablename__ = "triggers"
    
    id = Column(Integer, primary_key=True)
    strategy_id = Column(Integer, ForeignKey("strategy_profiles.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(100), nullable=False)
    condition_type = Column(String(50), nullable=False)  # price_cross, vol_spike, time_interval, etc.
    parameters = Column(JSON, nullable=False)  # threshold, timeframes, etc.
    is_active = Column(Boolean, default=True, nullable=False)
    last_evaluated = Column(DateTime, nullable=True)
    last_fired = Column(DateTime, nullable=True)
    
    strategy = relationship("StrategyProfile", back_populates="triggers")


class PortfolioSnapshot(Base):
    """Periodic record of balance and total value in USDT."""
    __tablename__ = "portfolio_snapshots"
    
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    total_usdt_value = Column(Float, nullable=False)
    balances = Column(JSON, nullable=False)  # Dict of asset to balance details e.g., {"BTC": {"free": 0.1, "used": 0.0}}


class Decision(Base):
    """Record of LLM thoughts, proposed actions, and RiskGuard approval/rejections."""
    __tablename__ = "decisions"
    
    id = Column(Integer, primary_key=True)
    strategy_id = Column(Integer, ForeignKey("strategy_profiles.id"), nullable=False)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    trigger_context = Column(Text, nullable=False)  # The prose context given to LLM
    reasoning_cot = Column(Text, nullable=False)    # Chain of thought output from LLM
    proposed_action = Column(Text, nullable=False)   # Proposed trade/action detail
    is_approved_by_guard = Column(Boolean, nullable=False)
    guard_rejection_reason = Column(Text, nullable=True)
    
    strategy = relationship("StrategyProfile", back_populates="decisions")
    trades = relationship("Trade", back_populates="decision")


class Trade(Base):
    """Record of actual executed trades on the exchange (real or paper)."""
    __tablename__ = "trades"
    
    id = Column(Integer, primary_key=True)
    strategy_id = Column(Integer, ForeignKey("strategy_profiles.id"), nullable=False)
    decision_id = Column(Integer, ForeignKey("decisions.id"), nullable=True)
    symbol = Column(String(20), nullable=False)       # e.g., BTC/USDT
    side = Column(String(10), nullable=False)         # buy, sell
    price = Column(Float, nullable=False)
    amount = Column(Float, nullable=False)
    cost = Column(Float, nullable=False)              # price * amount
    fee = Column(Float, nullable=True)
    fee_currency = Column(String(10), nullable=True)
    binance_order_id = Column(String(100), nullable=True)
    executed_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    is_paper = Column(Boolean, default=True, nullable=False)
    
    strategy = relationship("StrategyProfile", back_populates="trades")
    decision = relationship("Decision", back_populates="trades")


class Lesson(Base):
    """Represents historical insights/lessons generated about trades or general strategy runs."""
    __tablename__ = "lessons"
    
    id = Column(Integer, primary_key=True)
    strategy_id = Column(Integer, ForeignKey("strategy_profiles.id", ondelete="CASCADE"), nullable=False)
    trade_id = Column(Integer, ForeignKey("trades.id", ondelete="SET NULL"), nullable=True)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    content = Column(Text, nullable=False)
    
    strategy = relationship("StrategyProfile")
    trade = relationship("Trade")
