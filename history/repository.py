import logging
from typing import List
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, scoped_session
from history.models import Base, StrategyProfile, Trigger, PortfolioSnapshot, Decision, Trade, Lesson

logger = logging.getLogger(__name__)

class Repository:
    """Handles all database operations for the bot (ORM-based repository pattern)."""
    
    def __init__(self, database_url: str):
        self.engine = create_engine(database_url, pool_pre_ping=True)
        self.session_factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.Session = scoped_session(self.session_factory)
        
    def init_db(self):
        """Creates the tables if they do not exist."""
        try:
            logger.info("Initializing database schema...")
            Base.metadata.create_all(self.engine)
            logger.info("Database schema initialized successfully.")
        except Exception as e:
            logger.error(f"Error initializing database: {e}", exc_info=True)
            raise

    def get_session(self):
        """Returns a scoped session instance."""
        return self.Session()

    def remove_session(self):
        """Removes the current scoped session."""
        self.Session.remove()

    # --- Strategy Profile Operations ---
    
    def get_strategy_profile(self, name: str) -> StrategyProfile:
        """Fetch strategy profile by name."""
        session = self.get_session()
        try:
            return session.query(StrategyProfile).filter_by(name=name).first()
        finally:
            self.remove_session()

    def get_or_create_strategy_profile(self, name: str, risk_appetite: str = "moderate", goals: str = "") -> StrategyProfile:
        """Fetch or insert strategy profile."""
        session = self.get_session()
        try:
            profile = session.query(StrategyProfile).filter_by(name=name).first()
            if not profile:
                profile = StrategyProfile(
                    name=name,
                    risk_appetite=risk_appetite,
                    goals=goals,
                    rules=[],
                    is_active=True
                )
                session.add(profile)
                session.commit()
                # Refresh to load attributes
                session.refresh(profile)
                logger.info(f"Created new strategy profile: {name}")
            return profile
        except Exception as e:
            session.rollback()
            logger.error(f"Error getting/creating strategy profile {name}: {e}", exc_info=True)
            raise
        finally:
            self.remove_session()

    # --- Trigger Operations ---

    def add_trigger(self, strategy_id: int, name: str, condition_type: str, parameters: dict, is_active: bool = True) -> Trigger:
        """Add trigger conditions to a strategy."""
        session = self.get_session()
        try:
            trigger = Trigger(
                strategy_id=strategy_id,
                name=name,
                condition_type=condition_type,
                parameters=parameters,
                is_active=is_active
            )
            session.add(trigger)
            session.commit()
            session.refresh(trigger)
            return trigger
        except Exception as e:
            session.rollback()
            logger.error(f"Error adding trigger {name}: {e}", exc_info=True)
            raise
        finally:
            self.remove_session()

    def get_active_triggers(self, strategy_id: int):
        """Fetch all active triggers for a strategy profile."""
        session = self.get_session()
        try:
            return session.query(Trigger).filter_by(strategy_id=strategy_id, is_active=True).all()
        finally:
            self.remove_session()

    # --- Portfolio Snapshots ---

    def create_portfolio_snapshot(self, total_usdt_value: float, balances: dict) -> PortfolioSnapshot:
        """Create a new portfolio balance snapshot."""
        session = self.get_session()
        try:
            snapshot = PortfolioSnapshot(
                total_usdt_value=total_usdt_value,
                balances=balances
            )
            session.add(snapshot)
            session.commit()
            session.refresh(snapshot)
            logger.info(f"Portfolio snapshot created with value: ${total_usdt_value:.2f}")
            return snapshot
        except Exception as e:
            session.rollback()
            logger.error(f"Error creating portfolio snapshot: {e}", exc_info=True)
            raise
        finally:
            self.remove_session()

    # --- Decisions & Trades ---

    def create_decision(self, strategy_id: int, trigger_context: str, reasoning_cot: str, proposed_action: str, is_approved: bool, rejection_reason: str = None) -> Decision:
        """Log a runner decision or RiskGuard action/rejection."""
        session = self.get_session()
        try:
            decision = Decision(
                strategy_id=strategy_id,
                trigger_context=trigger_context,
                reasoning_cot=reasoning_cot,
                proposed_action=proposed_action,
                is_approved_by_guard=is_approved,
                guard_rejection_reason=rejection_reason
            )
            session.add(decision)
            session.commit()
            session.refresh(decision)
            logger.info(f"Logged decision (ID: {decision.id}, Approved: {is_approved})")
            return decision
        except Exception as e:
            session.rollback()
            logger.error(f"Error creating decision record: {e}", exc_info=True)
            raise
        finally:
            self.remove_session()

    def create_trade(self, strategy_id: int, decision_id: int, symbol: str, side: str, price: float, amount: float, cost: float, fee: float = 0.0, fee_currency: str = "USDT", binance_order_id: str = None, is_paper: bool = True) -> Trade:
        """Log a trade execution in the database."""
        session = self.get_session()
        try:
            trade = Trade(
                strategy_id=strategy_id,
                decision_id=decision_id,
                symbol=symbol,
                side=side,
                price=price,
                amount=amount,
                cost=cost,
                fee=fee,
                fee_currency=fee_currency,
                binance_order_id=binance_order_id,
                is_paper=is_paper
            )
            session.add(trade)
            session.commit()
            session.refresh(trade)
            logger.info(f"Logged Trade: {side.upper()} {amount} {symbol} @ {price}")
            return trade
        except Exception as e:
            session.rollback()
            logger.error(f"Error creating trade record: {e}", exc_info=True)
            raise
        finally:
            self.remove_session()

    # --- Lesson Operations ---

    def create_lesson(self, strategy_id: int, trade_id: int, content: str) -> Lesson:
        """Saves a Reflector-generated lesson to the database."""
        session = self.get_session()
        try:
            lesson = Lesson(
                strategy_id=strategy_id,
                trade_id=trade_id,
                content=content
            )
            session.add(lesson)
            session.commit()
            session.refresh(lesson)
            logger.info(f"Logged new lesson (ID: {lesson.id}) for Strategy {strategy_id}.")
            return lesson
        except Exception as e:
            session.rollback()
            logger.error(f"Error creating lesson: {e}", exc_info=True)
            raise
        finally:
            self.remove_session()

    def get_lessons(self, strategy_id: int, limit: int = 5) -> List[Lesson]:
        """Fetches recent lessons generated for a strategy profile."""
        session = self.get_session()
        try:
            return (
                session.query(Lesson)
                .filter_by(strategy_id=strategy_id)
                .order_by(Lesson.timestamp.desc())
                .limit(limit)
                .all()
            )
        finally:
            self.remove_session()
