import os
import sys
import logging

# Ensure root directory is in python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.config import Config
from history.repository import Repository
from history.models import Trigger
from core.runner import MainRunner

# Setup detailed logging to stdout
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger("verify_phase2")

class MockExchange:
    """Mock CCXT exchange for Phase 2 runner testing without external network calls."""
    
    def __init__(self):
        self.urls = {"api": "https://testnet.binance.vision/api"}
        self.markets = {"BTC/USDT": {"id": "BTCUSDT", "symbol": "BTC/USDT"}}

    def load_markets(self):
        return self.markets

    def fetch_balance(self):
        return {
            "info": {},
            "USDT": {"free": 10000.0, "used": 0.0, "total": 10000.0},
            "BTC": {"free": 0.5, "used": 0.0, "total": 0.5}
        }

    def fetch_tickers(self, symbols=None):
        return {
            "BTC/USDT": {"symbol": "BTC/USDT", "last": 58000.0, "info": {}}
        }

    def fetch_ticker(self, symbol):
        return {"symbol": symbol, "last": 58000.0, "info": {}}

    def fetch_ohlcv(self, symbol, timeframe="1h", since=None, limit=50):
        # Return mock OHLCV candlesticks: timestamp, open, high, low, close, volume
        # We make the close price trend downwards to trigger any drop/RSI conditions
        candles = []
        base_time = 1716000000000
        for i in range(limit):
            candles.append([
                base_time + (i * 3600000), 
                60000.0 - i * 100, 
                60100.0 - i * 100, 
                59900.0 - i * 100, 
                60000.0 - i * 100,  # closing price
                10.0
            ])
        return candles

def run_phase2_verification():
    logger.info("Initializing repository and connecting to Postgres...")
    repo = Repository(Config.DATABASE_URL)
    repo.init_db()
    
    strategy_name = "momentum_trading_v1"
    
    # Get or create strategy profile
    profile = repo.get_or_create_strategy_profile(strategy_name)
    
    # Make sure we have triggers configured
    session = repo.get_session()
    try:
        # Clear existing triggers to avoid clutter
        session.query(Trigger).filter_by(strategy_id=profile.id).delete()
        session.commit()
        
        # 1. Price drop trigger that WILL fire: BTC price is 58000, threshold is 60000.0 (cross below)
        repo.add_trigger(
            strategy_id=profile.id,
            name="BTC Alert: Price under 60k",
            condition_type="price_cross_below",
            parameters={"symbol": "BTC/USDT", "threshold": 60000.0}
        )
        
        # 2. Price drop trigger that WILL NOT fire: threshold is 50000.0
        repo.add_trigger(
            strategy_id=profile.id,
            name="BTC Alert: Crash under 50k",
            condition_type="price_cross_below",
            parameters={"symbol": "BTC/USDT", "threshold": 50000.0}
        )
        
        logger.info("Configured triggers: one will fire, one will not.")
    except Exception as e:
        session.rollback()
        logger.error(f"Failed to clear or add triggers: {e}")
        raise
    finally:
        repo.remove_session()
        
    # Initialize MainRunner
    logger.info("Initializing MainRunner with MockExchange...")
    runner = MainRunner()
    
    # Import necessary classes
    from actions.portfolio import PortfolioTool
    from triggers.evaluator import TriggerEvaluator
    from core.context import ContextAssembler
    
    # Inject mock setup attributes manually to skip CCXT network calls
    runner.repository = repo
    runner.exchange = MockExchange()
    runner.portfolio_tool = PortfolioTool(runner.exchange)
    runner.trigger_evaluator = TriggerEvaluator(runner.exchange, repo)
    runner.context_assembler = ContextAssembler(repo)
    runner.is_running = True
    
    logger.info("Running runner cycle...")
    runner.run_once(strategy_name)
    
    # Assert triggers were evaluated and updated
    session = repo.get_session()
    try:
        fired_trigger = session.query(Trigger).filter_by(name="BTC Alert: Price under 60k").first()
        ignored_trigger = session.query(Trigger).filter_by(name="BTC Alert: Crash under 50k").first()
        
        assert fired_trigger.last_evaluated is not None
        assert fired_trigger.last_fired is not None
        assert ignored_trigger.last_evaluated is not None
        assert ignored_trigger.last_fired is None
        
        logger.info("Database validation successful! Fired trigger updated, ignored trigger remained un-fired.")
    finally:
        repo.remove_session()
        
    runner.shutdown()
    logger.info("Phase 2 Main Loop Verification passed!")

if __name__ == "__main__":
    try:
        run_phase2_verification()
        sys.exit(0)
    except Exception as e:
        logger.error(f"Verification failed: {e}", exc_info=True)
        sys.exit(1)
