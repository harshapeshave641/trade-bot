import logging
from typing import Dict, Any
from history.repository import Repository
from history.models import StrategyProfile
from core.strategy import StrategyRules

logger = logging.getLogger(__name__)

class StrategyManagerTool:
    """Action tool for managing, retrieving, and updating active StrategyProfiles."""
    
    def __init__(self, repository: Repository):
        self.repository = repository

    def get_profile_summary(self, name: str) -> str:
        """Returns a prose description of the strategy configuration rules."""
        profile = self.repository.get_strategy_profile(name)
        if not profile:
            return f"Strategy profile '{name}' was not found in the system."
            
        rules_obj = StrategyRules(profile.rules or {})
        
        prose = (
            f"Strategy Profile Name: {profile.name}\n"
            f"Risk Profile: {profile.risk_appetite.upper()}\n"
            f"Goals: {profile.goals or 'No specific goals defined.'}\n"
            f"Active Status: {'Active' if profile.is_active else 'Inactive'}\n"
            f"Configured Rules:\n"
            f"  - Maximum exposure percentage: {rules_obj.max_exposure_pct}%\n"
            f"  - Maximum position size: {rules_obj.max_position_size_usdt} USDT\n"
            f"  - Allowed trade symbols: {', '.join(rules_obj.allowed_symbols)}\n"
            f"  - Stop Loss limit: {rules_obj.stop_loss_pct}%\n"
            f"  - Take Profit target: {rules_obj.take_profit_pct}%\n"
            f"  - Daily Loss limit: {rules_obj.daily_loss_limit_usdt} USDT"
        )
        return prose

    def update_rules(self, name: str, new_rules: Dict[str, Any]) -> str:
        """Updates the rules of a strategy profile and returns a prose summary."""
        session = self.repository.get_session()
        try:
            profile = session.query(StrategyProfile).filter_by(name=name).first()
            if not profile:
                return f"Error: Strategy profile '{name}' not found."
            
            # Merge existing rules with new ones
            current_rules = profile.rules or {}
            current_rules.update(new_rules)
            
            # Validate rules by instantiating helper
            rules_helper = StrategyRules(current_rules)
            profile.rules = rules_helper.to_dict()
            
            session.commit()
            logger.info(f"Updated rules for strategy profile: {name}")
            return f"Strategy profile '{name}' rules updated successfully. Current max exposure is set to {rules_helper.max_exposure_pct}%."
        except Exception as e:
            session.rollback()
            logger.error(f"Failed to update strategy rules: {e}", exc_info=True)
            return f"Error updating strategy rules: {e}"
        finally:
            self.repository.remove_session()
