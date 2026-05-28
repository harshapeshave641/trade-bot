import logging
from history.repository import Repository
from history.models import Trade, Decision

logger = logging.getLogger(__name__)

class HistoryTool:
    """Action tool supplying narrative prose summaries of trade history and decisions instead of JSON."""
    
    def __init__(self, repository: Repository):
        self.repository = repository

    def get_recent_history_prose(self, strategy_id: int, limit: int = 5) -> str:
        """
        Retrieves recent trade executions and formats them into a descriptive prose narrative.
        """
        session = self.repository.get_session()
        try:
            trades = (
                session.query(Trade)
                .filter_by(strategy_id=strategy_id)
                .order_by(Trade.executed_at.desc())
                .limit(limit)
                .all()
            )
            
            if not trades:
                return "No recent trade history has been recorded for this strategy."
                
            prose_lines = [f"Recent executions (last {len(trades)} trades):"]
            for t in trades:
                mode_str = "Paper" if t.is_paper else "Live"
                fee_str = f" with a fee of {t.fee:.4f} {t.fee_currency}" if t.fee else ""
                
                prose_lines.append(
                    f"  - On {t.executed_at.strftime('%Y-%m-%d %H:%M:%S')} UTC, "
                    f"the bot executed a {t.side.upper()} order for {t.amount:.6f} {t.symbol.split('/')[0]} "
                    f"at a price of {t.price:.2f} USDT, totaling a cost of {t.cost:.2f} USDT{fee_str} ({mode_str} trading)."
                )
            return "\n".join(prose_lines)
        finally:
            self.repository.remove_session()

    def get_recent_decisions_prose(self, strategy_id: int, limit: int = 5) -> str:
        """
        Retrieves recent decisions and RiskGuard actions, formatted as a prose narrative.
        """
        session = self.repository.get_session()
        try:
            decisions = (
                session.query(Decision)
                .filter_by(strategy_id=strategy_id)
                .order_by(Decision.timestamp.desc())
                .limit(limit)
                .all()
            )
            
            if not decisions:
                return "No decisions have been logged yet."
                
            prose_lines = [f"Recent bot decisions and safety logs (last {len(decisions)} items):"]
            for d in decisions:
                status = "APPROVED" if d.is_approved_by_guard else "REJECTED"
                rejection_str = f" Rejection Reason: '{d.guard_rejection_reason}'." if d.guard_rejection_reason else ""
                
                prose_lines.append(
                    f"  - On {d.timestamp.strftime('%Y-%m-%d %H:%M:%S')} UTC: "
                    f"The LLM proposed action: '{d.proposed_action}'. "
                    f"RiskGuard Status: {status}.{rejection_str}"
                )
            return "\n".join(prose_lines)
        finally:
            self.repository.remove_session()
