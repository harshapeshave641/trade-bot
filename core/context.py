import logging
import datetime
from typing import Dict, Any, List
from history.repository import Repository
from history.models import StrategyProfile, PortfolioSnapshot, Trigger
from actions.history import HistoryTool
from actions.strategy_manager import StrategyManagerTool
from history.extractor import HistoryExtractor

logger = logging.getLogger(__name__)

class ContextAssembler:
    """Assembles rich, narrative markdown context for the LLM decision making process."""
    
    def __init__(self, repository: Repository, exchange=None):
        self.repository = repository
        self.exchange = exchange
        self.history_tool = HistoryTool(repository)
        self.strategy_tool = StrategyManagerTool(repository)

    def assemble_context(self, strategy_name: str, fired_triggers: List[Trigger] = None) -> str:
        """
        Assembles all relevant bot state into a single cohesive, narrative markdown document.
        
        Args:
            strategy_name: Name of the strategy profile to assemble context for.
            fired_triggers: List of triggers that fired to invoke this evaluation.
            
        Returns:
            str: Cohesive narrative prose and structured markdown context for LLM.
        """
        session = self.repository.get_session()
        try:
            # 1. Fetch Strategy Profile
            profile = session.query(StrategyProfile).filter_by(name=strategy_name).first()
            if not profile:
                raise ValueError(f"Strategy profile '{strategy_name}' not found.")
                
            # 2. Get latest Portfolio Snapshot
            snapshot = (
                session.query(PortfolioSnapshot)
                .order_by(PortfolioSnapshot.timestamp.desc())
                .first()
            )
            
            # 3. Calculate KPIs
            kpis = self.history_tool.calculate_kpis(profile.id)
            
            # 4. Reconstruct FIFO Open Positions
            extractor = HistoryExtractor(None, self.repository)
            open_positions = extractor.reconstruct_positions(profile.id)
            
            # Get current prices for open positions
            positions_lines = []
            if open_positions:
                for symbol, pos in open_positions.items():
                    qty = pos["amount"]
                    entry = pos["entry_price"]
                    current_price = entry  # fallback
                    
                    if self.exchange:
                        try:
                            ticker = self.exchange.fetch_ticker(symbol)
                            current_price = ticker.get("last", entry)
                        except Exception as e:
                            logger.warning(f"Failed to fetch ticker for {symbol}: {e}")
                            
                    unrealized_pnl = (current_price - entry) * qty
                    positions_lines.append(
                        f"| {symbol} | {qty:.6f} | {entry:.2f} | {current_price:.2f} | {unrealized_pnl:+.2f} USDT |"
                    )
            
            positions_table = "\n".join(positions_lines) if positions_lines else "| No active open positions | | | | |"
            
            # 5. Get recent Trade history narrative (limit 3)
            trades_narrative = self.history_tool.get_recent_history_prose(profile.id, limit=3)
            
            # 6. Retrieve relevant lessons
            trigger_names = [t.name for t in fired_triggers] if fired_triggers else []
            lessons = self.history_tool.get_relevant_lessons(profile.id, trigger_names, limit=3)
            if lessons:
                lessons_prose = "\n".join(f"{i+1}. {lesson}" for i, lesson in enumerate(lessons))
            else:
                lessons_prose = "No relevant historical lessons recorded."
                
            # Formatting Strategy summary
            strategy_summary = self.strategy_tool.get_profile_summary(strategy_name)
            
            # Portfolio Prose
            if snapshot:
                portfolio_narrative_parts = [
                    f"Wallet Value: {snapshot.total_usdt_value:.2f} USDT (snapshot on {snapshot.timestamp.strftime('%Y-%m-%d %H:%M:%S')} UTC)"
                ]
                for asset, info in snapshot.balances.items():
                    asset_val = info.get("usdt_value", 0.0)
                    portfolio_narrative_parts.append(
                        f"- {asset}: {info.get('amount', 0.0):.6f} (valued at {asset_val:.2f} USDT)"
                    )
                portfolio_prose = "\n".join(portfolio_narrative_parts)
            else:
                portfolio_prose = "No portfolio snapshot has been taken yet."

            # Active Triggers
            active_triggers = (
                session.query(Trigger)
                .filter_by(strategy_id=profile.id, is_active=True)
                .all()
            )
            if active_triggers:
                active_trigger_lines = ["The following sensing triggers are currently active and listening:"]
                for trig in active_triggers:
                    active_trigger_lines.append(
                        f"  - Trigger '{trig.name}' (Condition: {trig.condition_type}, Parameters: {trig.parameters})"
                    )
                active_trigger_prose = "\n".join(active_trigger_lines)
            else:
                active_trigger_prose = "No active triggers are currently configured."

            # Fired Triggers
            if fired_triggers:
                trigger_lines = ["The following triggers have fired and prompted this evaluation:"]
                for trig in fired_triggers:
                    trigger_lines.append(
                        f"- '{trig.name}' (Condition: {trig.condition_type})"
                    )
                trigger_prose = "\n".join(trigger_lines)
            else:
                trigger_prose = "Sensing loop evaluation (no triggers fired)."

            # Build markdown
            context_document = (
                f"# Bot Trading Context - {datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC\n\n"
                f"## System Strategy Profile\n"
                f"{strategy_summary}\n\n"
                f"## Current Portfolio Balances\n"
                f"{portfolio_prose}\n\n"
                f"## Active Open Positions (FIFO Cost Basis)\n"
                f"| Symbol | Size | Entry Price | Current Price | Unrealized PnL |\n"
                f"|--------|------|-------------|---------------|----------------|\n"
                f"{positions_table}\n\n"
                f"## Cumulative Performance Metrics (All-Time)\n"
                f"- Total Closed Trades: {kpis['total_closed_trades']}\n"
                f"- Win Rate: {kpis['win_rate']:.1f}%\n"
                f"- Profit Factor: {kpis['profit_factor']:.2f}\n"
                f"- Realized Net Profit: {kpis['realized_net_profit']:.2f} USDT\n\n"
                f"## Recent Completed Trades (Last 3 Fills)\n"
                f"{trades_narrative}\n\n"
                f"## Active Sensing Triggers\n"
                f"{active_trigger_prose}\n\n"
                f"## Fired Sensing Trigger\n"
                f"{trigger_prose}\n\n"
                f"## Retrieved Historical Lessons\n"
                f"{lessons_prose}\n\n"
                f"## Instructions for the Reasoning Agent\n"
                f"Analyze the market context and triggered events. Propose your action plan, hypothesis, and trading decisions "
                f"strictly in accordance with the strategy rules and safety limits."
            )
            
            return context_document
        finally:
            self.repository.remove_session()
