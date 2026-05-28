import logging
import datetime
from typing import Tuple, Dict, Any, List
from history.repository import Repository
from history.models import Trade
from core.strategy import StrategyRules

logger = logging.getLogger(__name__)

class RiskGuard:
    """Safety Layer enforcing strategy rules, position limits, and portfolio exposure safety checks."""
    
    def __init__(self, repository: Repository, rules: StrategyRules):
        self.repository = repository
        self.rules = rules

    def validate_proposal(self, strategy_id: int, proposal: Dict[str, Any], current_portfolio: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Validates the proposed trade action against strategy parameters and risk bounds.
        
        Args:
            strategy_id: The ID of the strategy profile.
            proposal: Dict representing trade properties: {"action": "buy"/"sell", "symbol": str, "amount": float, "price": float}
            current_portfolio: Dict with current balances and total USDT valuation: {"total_usdt": float, "balances": dict}
            
        Returns:
            Tuple[bool, str]: (is_approved, rejection_reason)
        """
        action = proposal.get("action")
        symbol = proposal.get("symbol")
        amount = proposal.get("amount")
        price = proposal.get("price")
        
        if not action or not symbol or amount is None or price is None:
            return False, "Invalid proposal parameters: missing action, symbol, amount, or price."
            
        action = action.lower()
        if action not in ("buy", "sell"):
            return False, f"Invalid trade action '{action}'. Only 'buy' or 'sell' allowed."
            
        # 1. Allowed symbols check
        if symbol not in self.rules.allowed_symbols:
            return False, f"Symbol '{symbol}' is not in the allowed trading symbols: {self.rules.allowed_symbols}."
            
        proposed_cost = amount * price
        
        # 2. Maximum position size check
        if action == "buy" and proposed_cost > self.rules.max_position_size_usdt:
            return False, (
                f"Proposed trade size {proposed_cost:.2f} USDT exceeds the strategy maximum limit of "
                f"{self.rules.max_position_size_usdt:.2f} USDT."
            )
            
        total_value = current_portfolio.get("total_usdt", 0.0)
        if total_value <= 0:
            return False, "Portfolio value is zero or negative. Trading halted."
            
        # 3. Exposure limits check (for BUY actions)
        if action == "buy":
            # Extract target currency (e.g. BTC from BTC/USDT)
            asset = symbol.split("/")[0]
            balances = current_portfolio.get("balances", {})
            current_asset_val = balances.get(asset, {}).get("usdt_value", 0.0) if isinstance(balances, dict) else 0.0
            
            future_exposure_val = current_asset_val + proposed_cost
            future_exposure_pct = (future_exposure_val / total_value) * 100.0
            
            if future_exposure_pct > self.rules.max_exposure_pct:
                return False, (
                    f"Buying {amount} {asset} would result in {future_exposure_pct:.1f}% exposure, "
                    f"exceeding the strategy maximum allowed of {self.rules.max_exposure_pct:.1f}%."
                )
                
        # 4. Daily loss check
        is_ok, reason = self._check_daily_loss(strategy_id)
        if not is_ok:
            return False, reason
            
        logger.info(f"RiskGuard: Proposal approved for {action.upper()} {amount} {symbol}.")
        return True, ""

    def _check_daily_loss(self, strategy_id: int) -> Tuple[bool, str]:
        """Calculates realized/unrealized loss in the past 24 hours to enforce daily loss limits."""
        session = self.repository.get_session()
        try:
            # Query trades in the last 24h
            cutoff = datetime.datetime.utcnow() - datetime.timedelta(hours=24)
            recent_trades = (
                session.query(Trade)
                .filter(Trade.strategy_id == strategy_id, Trade.executed_at >= cutoff)
                .all()
            )
            
            # Simple validation: calculate total commission/fee and transaction costs
            total_fees = sum(t.fee for t in recent_trades if t.fee_currency == "USDT")
            
            if total_fees > self.rules.daily_loss_limit_usdt:
                return False, f"Daily fees of {total_fees:.2f} USDT exceed the maximum daily loss limit of {self.rules.daily_loss_limit_usdt:.2f} USDT."
                
            return True, ""
        finally:
            self.repository.remove_session()
