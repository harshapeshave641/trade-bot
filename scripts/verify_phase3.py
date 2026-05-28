import os
import sys
import logging

# Ensure root directory is in python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.config import Config
from history.repository import Repository
from history.models import Trigger, Decision, Trade
from core.runner import MainRunner

# Setup detailed logging to stdout
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger("verify_phase3")

class MockExchange:
    def __init__(self):
        self.urls = {"api": "https://testnet.binance.vision/api"}
        self.markets = {"BTC/USDT": {"id": "BTCUSDT", "symbol": "BTC/USDT"}}

    def load_markets(self):
        return self.markets

    def fetch_balance(self):
        return {
            "info": {},
            "USDT": {"free": 10000.0, "used": 0.0, "total": 10000.0},
            "BTC": {"free": 0.0, "used": 0.0, "total": 0.0}
        }

    def fetch_tickers(self, symbols=None):
        return {"BTC/USDT": {"symbol": "BTC/USDT", "last": 58000.0}}

    def fetch_ticker(self, symbol):
        return {"symbol": symbol, "last": 58000.0}

    def fetch_ohlcv(self, symbol, timeframe="1h", since=None, limit=50):
        return [[1716000000000 + i * 3600000, 60000.0, 60000.0, 60000.0, 60000.0, 10.0] for i in range(limit)]

    def create_order(self, symbol, type, side, amount, price=None):
        return {
            "id": "order_mock_999",
            "symbol": symbol,
            "side": side,
            "type": type,
            "amount": amount,
            "price": price or 58000.0,
            "cost": amount * (price or 58000.0),
            "fee": {"cost": 0.05, "currency": "USDT"}
        }

def run_phase3_verification():
    logger.info("Initializing repository and database...")
    repo = Repository(Config.DATABASE_URL)
    repo.init_db()
    
    strategy_name = "safety_trading_v1"
    
    # 1. Create strategy profile with strict rules (max_position_size = 200 USDT)
    logger.info("Setting up strategy with strict safety parameters...")
    
    session = repo.get_session()
    try:
        profile = session.query(repo.get_strategy_profile(strategy_name).__class__).filter_by(name=strategy_name).first()
        if not profile:
            profile = repo.get_or_create_strategy_profile(strategy_name)
            # Re-fetch in this session
            profile = session.query(profile.__class__).filter_by(id=profile.id).first()
            
        # Clear triggers and decisions
        session.query(Trigger).filter_by(strategy_id=profile.id).delete()
        session.query(Trade).filter_by(strategy_id=profile.id).delete()
        session.query(Decision).filter_by(strategy_id=profile.id).delete()
        
        profile.rules = {
            "max_exposure_pct": 50.0,
            "max_position_size_usdt": 200.0,  # Strict: 200 USDT max
            "allowed_symbols": ["BTC/USDT"],
            "stop_loss_pct": 5.0,
            "take_profit_pct": 10.0,
            "daily_loss_limit_usdt": 100.0
        }
        session.commit()
        strategy_id = profile.id
    finally:
        repo.remove_session()
        
    # Add trigger to fire
    repo.add_trigger(
        strategy_id=strategy_id,
        name="BTC Price Drop Alert",
        condition_type="price_cross_below",
        parameters={"symbol": "BTC/USDT", "threshold": 60000.0}
    )
        
    # Setup runner with MockExchange
    runner = MainRunner()
    
    from actions.portfolio import PortfolioTool
    from actions.trading import TradingTool
    from triggers.evaluator import TriggerEvaluator
    from core.context import ContextAssembler
    from llm.agent import LLMAgent
    
    runner.repository = repo
    runner.exchange = MockExchange()
    runner.portfolio_tool = PortfolioTool(runner.exchange)
    runner.trading_tool = TradingTool(runner.exchange)
    runner.trigger_evaluator = TriggerEvaluator(runner.exchange, repo)
    runner.context_assembler = ContextAssembler(repo)
    runner.llm_agent = LLMAgent()
    runner.is_running = True
    
    # Test 1: Should REJECT proposed buy (0.005 BTC @ 58000 USDT = 290 USDT > 200 limit)
    logger.info("--- TEST 1: Expecting Safety Guard Rejection ---")
    runner.run_once(strategy_name)
    
    # Verify rejection logged in database
    session = repo.get_session()
    try:
        rejection_decision = session.query(Decision).filter_by(strategy_id=profile.id, is_approved_by_guard=False).first()
        assert rejection_decision is not None
        assert "exceeds the strategy maximum limit" in rejection_decision.guard_rejection_reason
        logger.info(f"Test 1 PASSED: Guard correctly rejected the proposal. Rejection Reason: {rejection_decision.guard_rejection_reason}")
    finally:
        repo.remove_session()
        
    # Test 2: Raise max_position_size limit to 500 USDT, should APPROVE and execute order
    logger.info("--- TEST 2: Expecting Approval and Execution ---")
    session = repo.get_session()
    try:
        profile = session.query(repo.get_strategy_profile(strategy_name).__class__).filter_by(name=strategy_name).first()
        profile.rules["max_position_size_usdt"] = 500.0  # Increase limit
        # Flag rules dirty
        from sqlalchemy.orm.attributes import flag_modified
        flag_modified(profile, "rules")
        session.commit()
    finally:
        repo.remove_session()
        
    # Re-run cycle
    runner.run_once(strategy_name)
    
    # Verify approval and trade in DB
    session = repo.get_session()
    try:
        approved_decision = session.query(Decision).filter_by(strategy_id=profile.id, is_approved_by_guard=True).first()
        assert approved_decision is not None
        
        executed_trade = session.query(Trade).filter_by(strategy_id=profile.id).first()
        assert executed_trade is not None
        assert executed_trade.binance_order_id == "order_mock_999"
        assert executed_trade.amount == 0.005
        
        logger.info("Test 2 PASSED: Guard approved the proposal and trade was executed successfully!")
    finally:
        repo.remove_session()
        
    runner.shutdown()
    logger.info("Phase 3 LLM Agent + Safety Verification completed successfully!")

if __name__ == "__main__":
    try:
        run_phase3_verification()
        sys.exit(0)
    except Exception as e:
        logger.error(f"Verification failed: {e}", exc_info=True)
        sys.exit(1)
