import logging
from typing import List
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

    def calculate_kpis(self, strategy_id: int) -> dict:
        """Calculates closed trades performance metrics (FIFO realized profit/loss, win rate, profit factor)."""
        session = self.repository.get_session()
        try:
            trades = (
                session.query(Trade)
                .filter_by(strategy_id=strategy_id)
                .order_by(Trade.executed_at.asc())
                .all()
            )
            
            symbol_buys = {}
            total_closed = 0
            wins = 0
            losses = 0
            total_realized_profit = 0.0
            total_realized_loss = 0.0
            
            for t in trades:
                symbol = t.symbol
                side = t.side.lower()
                
                if side == "buy":
                    symbol_buys.setdefault(symbol, []).append({"price": t.price, "amount": t.amount})
                elif side == "sell":
                    sell_qty = t.amount
                    sell_pnl = 0.0
                    buys = symbol_buys.get(symbol, [])
                    while sell_qty > 0 and buys:
                        buy = buys[0]
                        if buy["amount"] <= sell_qty:
                            matched_qty = buy["amount"]
                            sell_qty -= matched_qty
                            buys.pop(0)
                        else:
                            matched_qty = sell_qty
                            buy["amount"] -= matched_qty
                            sell_qty = 0
                            
                        pnl = (t.price - buy["price"]) * matched_qty
                        sell_pnl += pnl
                        
                    if sell_pnl > 0:
                        wins += 1
                        total_realized_profit += sell_pnl
                        total_closed += 1
                    elif sell_pnl < 0:
                        losses += 1
                        total_realized_loss += abs(sell_pnl)
                        total_closed += 1
                    elif sell_pnl == 0.0:
                        pass
            
            net_profit = total_realized_profit - total_realized_loss
            win_rate = (wins / total_closed * 100.0) if total_closed > 0 else 0.0
            profit_factor = (total_realized_profit / total_realized_loss) if total_realized_loss > 0 else total_realized_profit
            
            return {
                "total_closed_trades": total_closed,
                "win_rate": win_rate,
                "profit_factor": profit_factor,
                "realized_net_profit": net_profit
            }
        finally:
            self.repository.remove_session()

    def get_relevant_lessons(self, strategy_id: int, trigger_names: List[str], limit: int = 3) -> List[str]:
        """Retrieves top N historical lessons semantically/keyword matched to active trigger names."""
        session = self.repository.get_session()
        try:
            from history.models import Lesson
            lessons = session.query(Lesson).filter_by(strategy_id=strategy_id).all()
            if not lessons:
                return []
                
            # Build list of search terms/tokens from trigger names
            search_tokens = set()
            for name in trigger_names:
                for token in name.lower().split():
                    clean = "".join(c for c in token if c.isalnum())
                    if len(clean) > 2:
                        search_tokens.add(clean)
            
            scored_lessons = []
            for lesson in lessons:
                content_lower = lesson.content.lower()
                score = sum(content_lower.count(token) for token in search_tokens)
                scored_lessons.append((score, lesson.timestamp, lesson.content))
                
            scored_lessons.sort(key=lambda x: (x[0], x[1]), reverse=True)
            return [content for _, _, content in scored_lessons[:limit]]
        finally:
            self.repository.remove_session()
