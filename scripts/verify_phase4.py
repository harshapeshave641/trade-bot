import os
import sys
import logging

# Ensure root directory is in python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.backtester import Backtester
from scripts.generate_dashboard import generate_dashboard

# Setup detailed logging to stdout
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

logger = logging.getLogger("verify_phase4")

def test_backtester():
    logger.info("Starting Backtesting verification...")
    
    # Generate 20 candles with a 3% drop at index 5 and 3% raise at index 10
    candles = []
    for i in range(20):
        price = 60000.0
        if i == 5:
            price = 58000.0  # 3.3% drop
        elif i == 10:
            price = 60500.0  # 4.3% rise
            
        candles.append([
            1716000000000 + i * 3600000,
            price,
            price + 100,
            price - 100,
            price,
            15.0
        ])
        
    rules_dict = {
        "max_exposure_pct": 80.0,
        "max_position_size_usdt": 5000.0,
        "allowed_symbols": ["BTC/USDT"],
        "stop_loss_pct": 5.0,
        "take_profit_pct": 10.0,
        "daily_loss_limit_usdt": 500.0
    }
    
    backtester = Backtester(initial_usdt=10000.0, rules_dict=rules_dict)
    results = backtester.run_backtest("BTC/USDT", candles)
    
    logger.info(f"Backtest Finished. Trades Count: {results['trades_count']}. Final Value: ${results['final_value']:.2f}")
    assert results["trades_count"] > 0
    logger.info("Backtest engine validation passed!")

def test_dashboard_generation():
    logger.info("Starting Dashboard generation verification...")
    generate_dashboard()
    
    dashboard_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dashboard.html")
    assert os.path.exists(dashboard_path)
    
    # Check that key sections exist in the HTML file
    with open(dashboard_path, "r") as f:
        html_content = f.read()
        
    assert "dashboard-title" in html_content
    assert "panel-portfolio" in html_content
    assert "panel-decisions" in html_content
    assert "panel-trades" in html_content
    
    logger.info("Dashboard HTML structure and selector checks passed!")

if __name__ == "__main__":
    try:
        test_backtester()
        test_dashboard_generation()
        logger.info("Phase 4 Execution & Monitoring Verification completed successfully!")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Verification failed: {e}", exc_info=True)
        sys.exit(1)
