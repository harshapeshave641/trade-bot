import os
import sys
import logging
from typing import List, Dict, Any

# Ensure root directory is in python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.strategy import StrategyRules
from core.guard import RiskGuard
from triggers.conditions import check_price_cross_below, check_price_cross_above

logger = logging.getLogger("backtester")

class Backtester:
    """Sensing & Safety Backtester: simulates historical candle feeds and evaluates rules compliance."""
    
    def __init__(self, initial_usdt: float, rules_dict: Dict[str, Any]):
        self.cash = initial_usdt
        self.asset_amount = 0.0
        self.rules = StrategyRules(rules_dict)
        self.trades = []

    def run_backtest(self, symbol: str, candles: List[List[float]]) -> Dict[str, Any]:
        """
        Runs backtest over historical candles (each candle: timestamp, open, high, low, close, volume).
        """
        logger.info(f"Starting backtest for {symbol} over {len(candles)} periods...")
        
        # Instantiate stateless dummy RiskGuard (no db session dependency for daily limit, but we pass None repository)
        # We can bypass daily loss limit DB query during backtesting by using a customized Guard check or overriding the method.
        class StatelessGuard(RiskGuard):
            def _check_daily_loss(self, strategy_id):
                return True, ""
                
        guard = StatelessGuard(None, self.rules)
        
        for i in range(1, len(candles)):
            current_candle = candles[i]
            prev_candle = candles[i - 1]
            
            current_price = current_candle[4]  # Close price
            
            # Simple simulation of a fired trigger:
            # Let's say we have an active trigger condition: buy if price crosses below a MA or specific thresholds
            # Or simplified: if price fell more than 2% in this candle, fire Price Drop Trigger
            price_drop = (current_price - prev_candle[4]) / prev_candle[4]
            
            if price_drop < -0.02:  # 2% drop trigger
                logger.debug(f"Period {i}: Price dropped {price_drop*100:.1f}%. Trigger fired.")
                
                # Propose BUY of 0.01 units
                proposal = {
                    "action": "buy",
                    "symbol": symbol,
                    "amount": 0.05,
                    "price": current_price
                }
                
                portfolio_state = {
                    "total_usdt": self.cash + (self.asset_amount * current_price),
                    "balances": {
                        symbol.split("/")[0]: {"usdt_value": self.asset_amount * current_price}
                    }
                }
                
                is_approved, reason = guard.validate_proposal(1, proposal, portfolio_state)
                cost = proposal["amount"] * proposal["price"]
                
                if is_approved and self.cash >= cost:
                    self.cash -= cost
                    self.asset_amount += proposal["amount"]
                    self.trades.append({
                        "period": i,
                        "action": "BUY",
                        "amount": proposal["amount"],
                        "price": current_price,
                        "cost": cost
                    })
                    logger.debug(f"Executed BUY: {proposal['amount']} {symbol} @ {current_price}")
                    
            elif price_drop > 0.02 and self.asset_amount > 0.0:  # 2% rise trigger
                # Propose SELL
                sell_amount = min(0.05, self.asset_amount)
                proposal = {
                    "action": "sell",
                    "symbol": symbol,
                    "amount": sell_amount,
                    "price": current_price
                }
                
                portfolio_state = {
                    "total_usdt": self.cash + (self.asset_amount * current_price),
                    "balances": {
                        symbol.split("/")[0]: {"usdt_value": self.asset_amount * current_price}
                    }
                }
                
                is_approved, reason = guard.validate_proposal(1, proposal, portfolio_state)
                if is_approved:
                    revenue = sell_amount * current_price
                    self.cash += revenue
                    self.asset_amount -= sell_amount
                    self.trades.append({
                        "period": i,
                        "action": "SELL",
                        "amount": sell_amount,
                        "price": current_price,
                        "cost": revenue
                    })
                    logger.debug(f"Executed SELL: {sell_amount} {symbol} @ {current_price}")

        # Summary
        final_price = candles[-1][4]
        final_value = self.cash + (self.asset_amount * final_price)
        total_return = ((final_value - (self.cash + self.asset_amount * candles[0][4])) / (self.cash + self.asset_amount * candles[0][4])) * 100.0 if (self.cash + self.asset_amount * candles[0][4]) > 0 else 0.0
        
        return {
            "initial_capital": self.cash + self.asset_amount * candles[0][4],
            "final_value": final_value,
            "total_return_pct": total_return,
            "trades_count": len(self.trades),
            "trades": self.trades
        }
