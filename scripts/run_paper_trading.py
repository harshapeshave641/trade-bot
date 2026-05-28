import os
import sys
import time
import logging

# Ensure root directory is in python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.config import Config
from core.runner import MainRunner
from history.repository import Repository
from history.models import Trigger

# Setup detailed logging to stdout
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("bot_execution.log")
    ]
)

logger = logging.getLogger("paper_trading")

def initialize_paper_strategy(repo: Repository):
    """Inserts a default strategy profile and active triggers if they don't exist."""
    strategy_name = "default_paper_strategy"
    
    # Get or create strategy profile
    profile = repo.get_or_create_strategy_profile(strategy_name)
    
    session = repo.get_session()
    try:
        # Populate rules if empty
        if not profile.rules:
            profile.rules = {
                "max_exposure_pct": 50.0,
                "max_position_size_usdt": 100.0,  # 100 USDT max position size
                "allowed_symbols": ["BTC/USDT", "ETH/USDT"],
                "stop_loss_pct": 5.0,
                "take_profit_pct": 10.0,
                "daily_loss_limit_usdt": 200.0
            }
            session.commit()
            logger.info("Initialized strategy rules.")
            
        # Check active triggers
        trig_count = session.query(Trigger).filter_by(strategy_id=profile.id).count()
        if trig_count == 0:
            repo.add_trigger(
                strategy_id=profile.id,
                name="BTC Price Drop 60k",
                condition_type="price_cross_below",
                parameters={"symbol": "BTC/USDT", "threshold": 60000.0}
            )
            repo.add_trigger(
                strategy_id=profile.id,
                name="ETH Price Drop 3k",
                condition_type="price_cross_below",
                parameters={"symbol": "ETH/USDT", "threshold": 3000.0}
            )
            logger.info("Initialized default paper sensing triggers.")
    finally:
        repo.remove_session()
        
    return strategy_name

def start_paper_trading():
    logger.info("=== Starting Binance AI Bot in Paper Trading Mode ===")
    
    # 1. Initialize DB and insert paper trading configurations
    repo = Repository(Config.DATABASE_URL)
    repo.init_db()
    strategy_name = initialize_paper_strategy(repo)
    
    # 2. Setup Runner
    runner = MainRunner()
    try:
        runner.setup()
    except Exception as e:
        logger.error(
            f"Failed to start runner: {e}\n"
            "Please ensure you have configured valid BINANCE_API_KEY and BINANCE_API_SECRET "
            "for Binance Testnet inside your .env file."
        )
        sys.exit(1)
        
    # 3. Enter polling loop
    polling_interval = 15  # seconds
    logger.info(f"Runner is active. Starting polling loop (interval: {polling_interval}s). Press Ctrl+C to stop.")
    
    try:
        while True:
            try:
                runner.run_once(strategy_name)
            except Exception as loop_err:
                logger.error(f"Error encountered during loop execution cycle: {loop_err}")
                
            time.sleep(polling_interval)
            
    except KeyboardInterrupt:
        logger.info("Shutdown signal received via keyboard.")
    finally:
        runner.shutdown()
        logger.info("Paper trading session halted.")

if __name__ == "__main__":
    start_paper_trading()
