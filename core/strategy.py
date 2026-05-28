from typing import List, Dict, Any

class StrategyRules:
    """Helper representing the validation rules configured for a strategy profile."""
    
    def __init__(self, rules_dict: Dict[str, Any]):
        self.max_exposure_pct = rules_dict.get("max_exposure_pct", 100.0)  # max % of total balance allowed in single coin
        self.max_position_size_usdt = rules_dict.get("max_position_size_usdt", 1000.0)
        self.allowed_symbols = rules_dict.get("allowed_symbols", ["BTC/USDT", "ETH/USDT"])
        self.stop_loss_pct = rules_dict.get("stop_loss_pct", 5.0)
        self.take_profit_pct = rules_dict.get("take_profit_pct", 10.0)
        self.daily_loss_limit_usdt = rules_dict.get("daily_loss_limit_usdt", 500.0)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "max_exposure_pct": self.max_exposure_pct,
            "max_position_size_usdt": self.max_position_size_usdt,
            "allowed_symbols": self.allowed_symbols,
            "stop_loss_pct": self.stop_loss_pct,
            "take_profit_pct": self.take_profit_pct,
            "daily_loss_limit_usdt": self.daily_loss_limit_usdt
        }
