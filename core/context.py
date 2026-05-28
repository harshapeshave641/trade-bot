import logging
import datetime
from typing import Dict, Any, List
from history.repository import Repository
from history.models import StrategyProfile, PortfolioSnapshot, Trigger
from actions.history import HistoryTool
from actions.strategy_manager import StrategyManagerTool

logger = logging.getLogger(__name__)

class ContextAssembler:
    """Assembles rich, narrative markdown context for the LLM decision making process."""
    
    def __init__(self, repository: Repository):
        self.repository = repository
        self.history_tool = HistoryTool(repository)
        self.strategy_tool = StrategyManagerTool(repository)

    def assemble_context(self, strategy_name: str) -> str:
        """
        Assembles all relevant bot state into a single cohesive, narrative markdown document.
        
        Args:
            strategy_name: Name of the strategy profile to assemble context for.
            
        Returns:
            str: Cohesive narrative prose context for LLM.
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
            
            # 3. Get active Triggers
            triggers = (
                session.query(Trigger)
                .filter_by(strategy_id=profile.id, is_active=True)
                .all()
            )
            
            # 4. Get recent Trade history narrative
            trades_narrative = self.history_tool.get_recent_history_prose(profile.id, limit=5)
            
            # 5. Get recent Decisions narrative
            decisions_narrative = self.history_tool.get_recent_decisions_prose(profile.id, limit=5)
            
            # Formulate the document sections
            
            # Strategy Section
            strategy_prose = self.strategy_tool.get_profile_summary(strategy_name)
            
            # Portfolio Section
            if snapshot:
                portfolio_narrative_parts = [
                    f"The portfolio was last snapshot on {snapshot.timestamp.strftime('%Y-%m-%d %H:%M:%S')} UTC "
                    f"with a total estimated valuation of {snapshot.total_usdt_value:.2f} USDT."
                ]
                portfolio_narrative_parts.append("Asset balance details:")
                for asset, info in snapshot.balances.items():
                    asset_val = info.get("usdt_value", 0.0)
                    pct = (asset_val / snapshot.total_usdt_value * 100.0) if snapshot.total_usdt_value > 0 else 0.0
                    portfolio_narrative_parts.append(
                        f"  - {asset}: {info.get('amount', 0.0):.6f} (valued at {asset_val:.2f} USDT, "
                        f"representing {pct:.1f}% exposure)"
                    )
                portfolio_prose = "\n".join(portfolio_narrative_parts)
            else:
                portfolio_prose = "No portfolio snapshot has been taken yet."
                
            # Trigger Section
            if triggers:
                trigger_lines = ["The following sensing triggers are currently active:"]
                for trig in triggers:
                    last_fired_str = trig.last_fired.strftime('%Y-%m-%d %H:%M:%S') if trig.last_fired else "Never"
                    trigger_lines.append(
                        f"  - Trigger '{trig.name}' (Condition: {trig.condition_type}): "
                        f"config parameters are {trig.parameters}. Last fired: {last_fired_str}."
                    )
                trigger_prose = "\n".join(trigger_lines)
            else:
                trigger_prose = "There are no active triggers monitoring the markets right now."

            # Construct the final cohesive narrative markdown
            context_document = (
                f"# BOT DECISION CONTEXT - GENERATED AT {datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC\n\n"
                f"You are the reasoning agent for the Binance AI Trading Bot. Use the context below to inform your analysis. "
                f"You must strictly follow the active strategy rules and respect the safety guard limitations.\n\n"
                f"## 1. Strategy & Risk Parameters\n"
                f"{strategy_prose}\n\n"
                f"## 2. Portfolio Snapshot & Exposure\n"
                f"{portfolio_prose}\n\n"
                f"## 3. Active Sensing Triggers\n"
                f"{trigger_prose}\n\n"
                f"## 4. Executed Trade History\n"
                f"{trades_narrative}\n\n"
                f"## 5. Recent Decisions & Safety Audit\n"
                f"{decisions_narrative}\n\n"
                f"## Instructions for the Reasoning Agent\n"
                f"Perform a comprehensive review of the active triggers, recent trades, and current exposure. "
                f"When proposing actions, formulate a clear, step-by-step hypothesis and respect safety guidelines. "
                f"If you propose to buy or sell, output your reasoning explicitly following the Chain-of-Thought template."
            )
            
            return context_document
            
        finally:
            self.repository.remove_session()
