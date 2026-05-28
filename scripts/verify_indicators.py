import os
import sys
import logging
from typing import List

# Ensure root directory is in python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.config import Config
from history.repository import Repository
from history.models import Trigger, StrategyProfile
from triggers.conditions import (
    calculate_ema,
    check_ema_crossover,
    calculate_macd,
    check_macd_crossover
)
from triggers.evaluator import TriggerEvaluator

# Setup detailed logging to stdout
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger("verify_indicators")

class MockExchangeWithOHLCV:
    def __init__(self, close_prices: List[float]):
        self.close_prices = close_prices

    def fetch_ticker(self, symbol):
        return {"symbol": symbol, "last": self.close_prices[-1]}

    def fetch_ohlcv(self, symbol, timeframe="1h", since=None, limit=50):
        # Return OHLCV where close is at index 4
        return [[1716000000000 + i * 3600000, 0.0, 0.0, 0.0, close, 10.0] for i, close in enumerate(self.close_prices)]

def test_math_and_crossover_functions():
    logger.info("Testing pure Python mathematical indicator calculations...")
    
    # Test EMA calculation
    prices = [10.0] * 20
    ema_vals = calculate_ema(prices, 5)
    assert len(ema_vals) == 20, f"Expected length 20, got {len(ema_vals)}"
    # Flat price EMA should converge to flat value
    assert abs(ema_vals[-1] - 10.0) < 1e-5, f"Expected EMA to converge to 10.0, got {ema_vals[-1]}"
    
    # Test EMA crossover
    # Fast EMA (9) crossover Slow EMA (21)
    # Let's construct a price list where prices start flat at 100, then jump to 200, creating an upward crossover.
    prices_cross = [100.0] * 30 + [200.0] * 10
    
    # Let's check fast and slow EMA on prices_cross
    fast_ema = calculate_ema(prices_cross, 9)
    slow_ema = calculate_ema(prices_cross, 21)
    
    logger.info(f"Fast EMA last: {fast_ema[-1]:.2f}, Slow EMA last: {slow_ema[-1]:.2f}")
    logger.info(f"Fast EMA prev: {fast_ema[-2]:.2f}, Slow EMA prev: {slow_ema[-2]:.2f}")
    
    # Find the crossover index
    crossover_detected = False
    for i in range(22, len(prices_cross)):
        sub_prices = prices_cross[:i+1]
        if check_ema_crossover(sub_prices, 9, 21):
            logger.info(f"Detected EMA crossover at index {i} with sub-prices length {len(sub_prices)}")
            crossover_detected = True
            break
            
    assert crossover_detected, "EMA crossover was not detected on ascending series"
    
    # Test MACD calculation
    prices_macd = [100.0] * 50 + [110.0] * 10 + [120.0] * 10
    macd_line, signal_line = calculate_macd(prices_macd)
    assert len(macd_line) == len(prices_macd)
    assert len(signal_line) == len(prices_macd)
    
    # Test MACD crossover
    macd_crossover_detected = False
    for i in range(35, len(prices_macd)):
        sub_prices = prices_macd[:i+1]
        if check_macd_crossover(sub_prices):
            logger.info(f"Detected MACD crossover at index {i}")
            macd_crossover_detected = True
            break
            
    assert macd_crossover_detected, "MACD crossover was not detected on ascending series"
    logger.info("Mathematical and crossover logic tests PASSED.")

def test_evaluator_integration():
    logger.info("Testing TriggerEvaluator integration with database...")
    repo = Repository(Config.DATABASE_URL)
    repo.init_db()
    
    strategy_name = "indicator_test_strategy"
    session = repo.get_session()
    try:
        profile = session.query(StrategyProfile).filter_by(name=strategy_name).first()
        if not profile:
            profile = repo.get_or_create_strategy_profile(strategy_name)
            profile = session.query(StrategyProfile).filter_by(id=profile.id).first()
            
        session.query(Trigger).filter_by(strategy_id=profile.id).delete()
        session.commit()
        strategy_id = profile.id
    finally:
        repo.remove_session()
        
    # We want to feed prices that cause EMA crossover at the very last element.
    # Let's search for a price series where fast_ema[-1] > slow_ema[-1] and fast_ema[-2] <= slow_ema[-2].
    # Let's find one by trial:
    prices = [100.0] * 50
    # Add a rising trend
    for val in range(101, 120, 2):
        prices.append(float(val))
    # Check where crossover happens
    crossover_idx = -1
    for idx in range(30, len(prices)):
        sub = prices[:idx+1]
        if check_ema_crossover(sub, 9, 21):
            crossover_idx = idx
            break
            
    assert crossover_idx != -1, "Could not find crossing point for test series"
    test_prices = prices[:crossover_idx + 1]
    
    # Ensure EMA crossover is indeed True on this list
    assert check_ema_crossover(test_prices, 9, 21) is True
    # Ensure it was False on the previous list
    assert check_ema_crossover(test_prices[:-1], 9, 21) is False
    
    # Initialize mock exchange and evaluator
    exchange = MockExchangeWithOHLCV(test_prices)
    evaluator = TriggerEvaluator(exchange, repo)
    
    # Register active triggers
    repo.add_trigger(
        strategy_id=strategy_id,
        name="BTC EMA Crossover Test",
        condition_type="ema_crossover",
        parameters={"symbol": "BTC/USDT", "fast_period": 9, "slow_period": 21, "timeframe": "1h"}
    )
    
    # Now run evaluator
    fired = evaluator.evaluate_all(strategy_id)
    assert len(fired) == 1, f"Expected 1 fired trigger, got {len(fired)}"
    assert fired[0].name == "BTC EMA Crossover Test"
    logger.info("TriggerEvaluator integration test PASSED.")

if __name__ == "__main__":
    try:
        test_math_and_crossover_functions()
        test_evaluator_integration()
        logger.info("All verification checks for technical indicators PASSED successfully!")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Verification failed: {e}", exc_info=True)
        sys.exit(1)
