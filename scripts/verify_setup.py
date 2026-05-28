import os
import sys
import logging

# Ensure root directory is in python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.config import Config
from history.repository import Repository
from core.runner import MainRunner

# Setup detailed logging to stdout
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger("verify_setup")

def verify_database_only():
    """Verify database connection and schema creation without exchange keys."""
    logger.info("Starting database verification test...")
    logger.info(f"Connecting to database URL: {Config.DATABASE_URL}")
    
    try:
        repo = Repository(Config.DATABASE_URL)
        repo.init_db()
        logger.info("Successfully connected to Postgres and created database schema!")
        
        # Write a dummy strategy profile to verify CRUD write
        profile = repo.get_or_create_strategy_profile(
            name="test_verification_profile",
            risk_appetite="moderate",
            goals="Verify database CRUD functionality"
        )
        logger.info(f"Database write test successful. Retrieved profile ID: {profile.id}")
        return True
    except Exception as e:
        logger.error(f"Database verification failed: {e}", exc_info=True)
        return False

def verify_full_system():
    """Verify full system including exchange keys and portfolio state fetching."""
    logger.info("Starting full system integration test (DB + Exchange)...")
    runner = MainRunner()
    try:
        runner.setup()
        runner.run_once()
        runner.shutdown()
        logger.info("Full system verification test completed successfully!")
        return True
    except Exception as e:
        logger.error(f"Full system integration test failed: {e}", exc_info=True)
        if runner:
            runner.shutdown()
        return False

if __name__ == "__main__":
    logger.info("=== Binance AI Trading Bot Verification ===")
    
    # Check if keys are provided
    api_key_set = bool(Config.BINANCE_API_KEY)
    api_secret_set = bool(Config.BINANCE_API_SECRET)
    
    if not api_key_set or not api_secret_set:
        logger.warning(
            "BINANCE_API_KEY or BINANCE_API_SECRET are not set in the .env file.\n"
            "Skipping exchange integration test. Testing database connectivity only."
        )
        db_ok = verify_database_only()
        if db_ok:
            logger.info("Database verification passed. To verify CCXT connection, populate .env with testnet keys.")
            sys.exit(0)
        else:
            logger.error("Database verification failed.")
            sys.exit(1)
    else:
        # Run full verification
        success = verify_full_system()
        sys.exit(0 if success else 1)
