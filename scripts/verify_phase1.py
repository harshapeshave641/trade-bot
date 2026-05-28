import os
import sys
import logging

# Ensure root directory is in python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.config import Config
from history.repository import Repository
from history.models import Trigger
from history.extractor import MockHistoryExtractor
from core.context import ContextAssembler

# Setup detailed logging to stdout
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger("verify_phase1")

def run_phase1_verification():
    logger.info("Initializing repository and connecting to Postgres...")
    repo = Repository(Config.DATABASE_URL)
    repo.init_db()
    
    strategy_name = "momentum_trading_v1"
    
    # 1. Create strategy profile with custom rules
    logger.info("Creating mock strategy profile...")
    profile = repo.get_or_create_strategy_profile(
        name=strategy_name,
        risk_appetite="moderate",
        goals="Optimize profit targets based on moving average crossovers."
    )
    
    # Set custom rules dictionary
    session = repo.get_session()
    try:
        profile.rules = {
            "max_exposure_pct": 50.0,
            "max_position_size_usdt": 500.0,
            "allowed_symbols": ["BTC/USDT", "ETH/USDT"],
            "stop_loss_pct": 4.0,
            "take_profit_pct": 12.0,
            "daily_loss_limit_usdt": 200.0
        }
        session.commit()
    except Exception as e:
        session.rollback()
        logger.error(f"Failed to update profile rules: {e}")
        raise
    finally:
        repo.remove_session()
        
    # 2. Add triggers
    logger.info("Setting up active trigger conditions...")
    # Check if triggers already exist
    session = repo.get_session()
    try:
        trigger_count = session.query(Trigger).filter_by(strategy_id=profile.id).count()
        if trigger_count == 0:
            repo.add_trigger(
                strategy_id=profile.id,
                name="BTC Price Drop Alert",
                condition_type="price_cross_below",
                parameters={"symbol": "BTC/USDT", "threshold": 60000.0}
            )
            repo.add_trigger(
                strategy_id=profile.id,
                name="BTC RSI Oversold",
                condition_type="rsi_below",
                parameters={"symbol": "BTC/USDT", "threshold": 30.0, "timeframe": "1h"}
            )
    finally:
        repo.remove_session()

    # 3. Create portfolio snapshot
    logger.info("Creating a portfolio snapshot...")
    mock_balances = {
        "USDT": {"amount": 1000.0, "free": 1000.0, "used": 0.0, "usdt_value": 1000.0},
        "BTC": {"amount": 0.015, "free": 0.015, "used": 0.0, "usdt_value": 900.0}
    }
    repo.create_portfolio_snapshot(total_usdt_value=1900.0, balances=mock_balances)

    # 4. Inject mock trades
    logger.info("Injecting mock trade history...")
    extractor = MockHistoryExtractor(exchange=None, repository=repo)
    extractor.sync_trades(strategy_id=profile.id, symbol="BTC/USDT")

    # 5. Log a mock decision
    logger.info("Logging a mock decision record...")
    repo.create_decision(
        strategy_id=profile.id,
        trigger_context="The RSI indicator dropped to 28 on the 1h chart.",
        reasoning_cot="ANALYSIS: BTC is oversold.\nHYPOTHESIS: Price will bounce.\nCONFIDENCE: HIGH\nACTION PLAN: Buy 0.005 BTC.",
        proposed_action="BUY 0.005 BTC",
        is_approved=True
    )
    
    # 6. Assemble context
    logger.info("Running ContextAssembler...")
    assembler = ContextAssembler(repo)
    context_doc = assembler.assemble_context(strategy_name)
    
    # Print result
    print("\n" + "=" * 50)
    print("ASSEMBLED NARRATIVE CONTEXT:")
    print("=" * 50)
    print(context_doc)
    print("=" * 50 + "\n")
    
    assert "momentum_trading_v1" in context_doc
    assert "1900.00 USDT" in context_doc
    assert "BTC Price Drop Alert" in context_doc
    assert "Recent executions" in context_doc
    logger.info("Context assembly verification check PASSED!")

if __name__ == "__main__":
    try:
        run_phase1_verification()
        sys.exit(0)
    except Exception as e:
        logger.error(f"Verification failed: {e}", exc_info=True)
        sys.exit(1)
