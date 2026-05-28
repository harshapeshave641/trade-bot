import os
import sys
import logging

# Ensure root directory is in python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.config import Config
from history.repository import Repository
from history.models import Trigger, Decision, Trade, Lesson, StrategyProfile
from core.runner import MainRunner

# Setup detailed logging to stdout
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger("verify_phase5")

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
            "id": "order_mock_777",
            "symbol": symbol,
            "side": side,
            "type": type,
            "amount": amount,
            "price": price or 58000.0,
            "cost": amount * (price or 58000.0),
            "fee": {"cost": 0.05, "currency": "USDT"}
        }

def run_phase5_verification():
    logger.info("Initializing repository and database...")
    repo = Repository(Config.DATABASE_URL)
    repo.init_db()
    
    strategy_name = "evolution_trading_v1"
    
    # Setup strategy profile
    session = repo.get_session()
    try:
        profile = session.query(StrategyProfile).filter_by(name=strategy_name).first()
        if not profile:
            profile = repo.get_or_create_strategy_profile(strategy_name)
            profile = session.query(StrategyProfile).filter_by(id=profile.id).first()
            
        # Clear database records to start clean
        session.query(Trigger).filter_by(strategy_id=profile.id).delete()
        session.query(Trade).filter_by(strategy_id=profile.id).delete()
        session.query(Decision).filter_by(strategy_id=profile.id).delete()
        session.query(Lesson).filter_by(strategy_id=profile.id).delete()
        
        profile.rules = {
            "max_exposure_pct": 50.0,
            "max_position_size_usdt": 1000.0,
            "allowed_symbols": ["BTC/USDT"],
            "stop_loss_pct": 5.0,
            "take_profit_pct": 10.0,
            "daily_loss_limit_usdt": 100.0
        }
        session.commit()
        strategy_id = profile.id
    finally:
        repo.remove_session()
        
    # Add trigger drop condition to fire simulated agent decision
    repo.add_trigger(
        strategy_id=strategy_id,
        name="BTC Price Drop Alert",
        condition_type="price_cross_below",
        parameters={"symbol": "BTC/USDT", "threshold": 60000.0}
    )
    
    # Initialize MainRunner
    runner = MainRunner()
    
    from actions.portfolio import PortfolioTool
    from actions.trading import TradingTool
    from triggers.evaluator import TriggerEvaluator
    from core.context import ContextAssembler
    from llm.agent import LLMAgent
    from llm.reflector import AsyncReflector
    
    runner.repository = repo
    runner.exchange = MockExchange()
    runner.portfolio_tool = PortfolioTool(runner.exchange)
    runner.trading_tool = TradingTool(runner.exchange)
    runner.trigger_evaluator = TriggerEvaluator(runner.exchange, repo)
    runner.context_assembler = ContextAssembler(repo)
    runner.llm_agent = LLMAgent()
    runner.reflector = AsyncReflector(repo)
    runner.is_running = True
    
    logger.info("Executing main loop run_once...")
    runner.run_once(strategy_name)
    
    # Assert proposed trigger logged as inactive
    session = repo.get_session()
    try:
        proposed_trig = session.query(Trigger).filter_by(name="BTC RSI Oversold 25").first()
        assert proposed_trig is not None
        assert proposed_trig.is_active is False
        logger.info(f"Trigger proposal saved successfully (is_active: {proposed_trig.is_active})")
        
        # Assert lesson created by reflector
        lesson = session.query(Lesson).filter_by(strategy_id=strategy_id).first()
        assert lesson is not None
        assert "Reflected on BUY trade" in lesson.content
        logger.info(f"Reflector Lesson logged successfully: {lesson.content}")
        
    finally:
        repo.remove_session()
        
    # Verify dashboard contains new panels
    dashboard_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dashboard.html")
    assert os.path.exists(dashboard_path)
    with open(dashboard_path, "r") as f:
        html_content = f.read()
        
    assert "panel-lessons" in html_content
    assert "panel-triggers" in html_content
    assert "BTC RSI Oversold 25" in html_content
    assert "PENDING APPROVAL" in html_content
    
    runner.shutdown()
    logger.info("Phase 5 Evolution and Self-Improvement Verification completed successfully!")

if __name__ == "__main__":
    try:
        run_phase5_verification()
        sys.exit(0)
    except Exception as e:
        logger.error(f"Verification failed: {e}", exc_info=True)
        sys.exit(1)
