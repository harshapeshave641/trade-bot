import logging
import time
import ccxt
from config.config import Config
from history.repository import Repository
from actions.portfolio import PortfolioTool
from actions.trading import TradingTool
from triggers.evaluator import TriggerEvaluator
from core.context import ContextAssembler
from core.strategy import StrategyRules
from core.guard import RiskGuard
from llm.agent import LLMAgent
from llm.reflector import AsyncReflector
from monitoring.alerts import send_alert
from scripts.generate_dashboard import generate_dashboard
from core.cache import MarketCache

logger = logging.getLogger(__name__)

class MainRunner:
    """Main runner orchestrating the database connection, CCXT exchange connection, and trading lifecycle."""
    
    def __init__(self, config_class=Config):
        self.config = config_class
        self.repository = None
        self.exchange = None
        self.portfolio_tool = None
        self.trading_tool = None
        self.trigger_evaluator = None
        self.context_assembler = None
        self.llm_agent = LLMAgent()
        self.reflector = None
        self.is_running = False
        self.cache = MarketCache()
        self.cache_warmed = False

    def setup(self):
        """Perform system checks, initialize DB, connect to CCXT."""
        logger.info("Setting up MainRunner...")
        
        # 1. Validate environment configuration
        self.config.validate()
        
        # 2. Setup Repository
        self.repository = Repository(self.config.DATABASE_URL)
        self.repository.init_db()
        
        # 3. Setup CCXT Exchange
        exchange_kwargs = {
            "apiKey": self.config.BINANCE_API_KEY,
            "secret": self.config.BINANCE_API_SECRET,
            "enableRateLimit": True,
            "options": {
                "defaultType": "spot",
                "adjustForTimeDifference": True
            }
        }
        
        # Instantiate Binance exchange
        self.exchange = ccxt.binance(exchange_kwargs)
        
        # Set sandbox (Testnet) mode for paper trading
        if self.config.BINANCE_USE_TESTNET:
            logger.info("Configuring CCXT to use Binance Testnet (sandbox)...")
            self.exchange.set_sandbox_mode(True)
            
        # Verify connectivity by fetching time or basic load
        try:
            self.exchange.load_markets()
            logger.info("Connected to Binance Exchange and loaded markets successfully.")
        except Exception as e:
            logger.error(f"Failed to connect to Binance Exchange: {e}", exc_info=True)
            raise
            
        # Initialize action tools and helpers
        self.portfolio_tool = PortfolioTool(self.exchange)
        self.trading_tool = TradingTool(self.exchange)
        self.trigger_evaluator = TriggerEvaluator(self.exchange, self.repository, self.cache)
        self.context_assembler = ContextAssembler(self.repository, self.exchange)
        self.llm_agent = LLMAgent()
        self.reflector = AsyncReflector(self.repository)
        
        # Set active flag
        self.is_running = True
        logger.info("MainRunner setup complete.")

    def _warm_up_cache(self, strategy_name: str, profile):
        """Warms up the MarketCache with rules, balances, position structures, and database alignment."""
        logger.info(f"Warming up cache for strategy profile: '{strategy_name}'...")
        
        # 1. Store strategy rules
        self.cache.strategy_rules = profile.rules or {}
        
        # 2. Fetch current balances
        try:
            state_dict, _ = self.portfolio_tool.fetch_portfolio_state()
            self.cache.balances = state_dict.get("balances", {})
        except Exception as e:
            logger.error(f"Failed to fetch portfolio balances for cache warmup: {e}")
            
        # 3. Synchronize trade history and reconcile positions
        from history.extractor import HistoryExtractor, MockHistoryExtractor
        if self.config.BINANCE_API_KEY and self.config.BINANCE_API_SECRET and hasattr(self.exchange, "fetch_my_trades"):
            extractor = HistoryExtractor(self.exchange, self.repository)
        else:
            extractor = MockHistoryExtractor(self.exchange, self.repository)
            
        allowed_symbols = self.cache.strategy_rules.get("allowed_symbols", ["BTC/USDT", "ETH/USDT"])
        for symbol in allowed_symbols:
            try:
                extractor.sync_trades(profile.id, symbol, since_days=30)
            except Exception as e:
                logger.error(f"Failed to sync trade history for {symbol} on startup: {e}")
                
        # 4. Reconstruct position metrics (FIFO entry price & quantity)
        try:
            reconstructed_positions = extractor.reconstruct_positions(profile.id)
            self.cache.positions = reconstructed_positions
            logger.info(f"Reconstructed open positions from trade history: {reconstructed_positions}")
        except Exception as e:
            logger.error(f"Failed to reconstruct positions from trade history: {e}")
            
        self.cache_warmed = True
        logger.info("MarketCache warmup complete.")

    def run_once(self, strategy_name: str, max_retries: int = 3, retry_delay: float = 2.0):
        """
        Executes a single sensing/recording loop (portfolio snapshot, trigger evaluation, reasoning logic).
        Includes retry logic for CCXT/Binance API operations.
        """
        if not self.is_running:
            raise RuntimeError("MainRunner is not initialized or running. Run setup() first.")
            
        logger.info(f"Executing main runner cycle for strategy profile: '{strategy_name}'...")
        
        # Fetch profile
        profile = self.repository.get_strategy_profile(strategy_name)
        if not profile:
            raise ValueError(f"Strategy profile '{strategy_name}' not found in database.")
            
        # Startup cache warmup
        if not self.cache_warmed:
            self._warm_up_cache(strategy_name, profile)
        
        # 1. Fetch current portfolio state and log prose summary (with retries)
        state_dict, narrative = None, ""
        for attempt in range(1, max_retries + 1):
            try:
                state_dict, narrative = self.portfolio_tool.fetch_portfolio_state()
                break
            except Exception as e:
                logger.warning(f"Portfolio fetch attempt {attempt}/{max_retries} failed: {e}")
                if attempt == max_retries:
                    logger.error("Max retries reached. Failing runner cycle gracefully.")
                    return
                time.sleep(retry_delay * attempt)
        
        # Save snapshot to database
        self.repository.create_portfolio_snapshot(
            total_usdt_value=state_dict["total_usdt"],
            balances=state_dict["balances"]
        )
        
        # 2. Evaluate active Triggers (with retries)
        fired_triggers = []
        for attempt in range(1, max_retries + 1):
            try:
                fired_triggers = self.trigger_evaluator.evaluate_all(profile.id)
                break
            except Exception as e:
                logger.warning(f"Trigger evaluation attempt {attempt}/{max_retries} failed: {e}")
                if attempt == max_retries:
                    logger.error("Max retries reached for trigger evaluation. Skipping decision phase.")
                    return
                time.sleep(retry_delay * attempt)
                
        # 3. If triggers fired, compile context and run LLM decision step
        if fired_triggers:
            logger.info(f"Fired triggers detected: {[t.name for t in fired_triggers]}. Assembling context...")
            
            # Deactivate fired triggers in DB to prevent infinite trigger loops
            from history.models import Trigger
            session = self.repository.get_session()
            try:
                for t in fired_triggers:
                    db_trigger = session.query(Trigger).filter_by(id=t.id).first()
                    if db_trigger:
                        db_trigger.is_active = False
                session.commit()
            except Exception as db_err:
                logger.error(f"Failed to deactivate fired triggers in DB: {db_err}")
                session.rollback()
            finally:
                self.repository.remove_session()
                
            context_doc = self.context_assembler.assemble_context(strategy_name, fired_triggers)
            
            # Generate decision text
            raw_decision = self.llm_agent.generate_decision(context_doc)
            
            # Parse CoT and action plans
            cot_text, tool_calls = self.llm_agent.parse_response(raw_decision)
            
            # Process proposals
            rules = StrategyRules(profile.rules or {})
            risk_guard = RiskGuard(self.repository, rules)
            
            if not tool_calls:
                logger.info("Decision complete: LLM proposed no trade actions (HOLD).")
                self.repository.create_decision(
                    strategy_id=profile.id,
                    trigger_context=context_doc,
                    reasoning_cot=cot_text,
                    proposed_action="HOLD / NO ACTION",
                    is_approved=True
                )
            else:
                for proposal in tool_calls:
                    action = proposal.get("action", "").lower()
                    if action == "propose_trigger":
                        # Record trigger proposal as inactive in DB
                        self.repository.add_trigger(
                            strategy_id=profile.id,
                            name=proposal.get("name"),
                            condition_type=proposal.get("condition_type"),
                            parameters=proposal.get("parameters", {}),
                            is_active=False
                        )
                        
                        # Log Decision
                        self.repository.create_decision(
                            strategy_id=profile.id,
                            trigger_context=context_doc,
                            reasoning_cot=cot_text,
                            proposed_action=f"PROPOSE TRIGGER: '{proposal.get('name')}'",
                            is_approved=True
                        )
                        
                        send_alert(f"💡 LLM proposed new trigger: '{proposal.get('name')}' ({proposal.get('condition_type')}). Awaiting human approval.")
                        continue
                        
                    action_desc = f"{action.upper()} {proposal.get('amount')} {proposal.get('symbol')} @ {proposal.get('price')}"
                    
                    # Validate via Safety Layer
                    is_approved, rejection_reason = risk_guard.validate_proposal(
                        strategy_id=profile.id,
                        proposal=proposal,
                        current_portfolio=state_dict
                    )
                    
                    # Log Decision record
                    decision = self.repository.create_decision(
                        strategy_id=profile.id,
                        trigger_context=context_doc,
                        reasoning_cot=cot_text,
                        proposed_action=action_desc,
                        is_approved=is_approved,
                        rejection_reason=rejection_reason
                    )
                    
                    # Send alert on events
                    if not is_approved:
                        send_alert(f"⚠️ RiskGuard REJECTED proposal for strategy '{strategy_name}': {rejection_reason}")
                    
                    # If approved by guard, execute trade
                    if is_approved:
                        try:
                            # Place order on exchange
                            trade_details = self.trading_tool.execute_order(
                                symbol=proposal["symbol"],
                                side=proposal["action"],
                                amount=proposal["amount"],
                                price=proposal["price"]
                            )
                            
                            # Log trade execution in DB
                            self.repository.create_trade(
                                strategy_id=profile.id,
                                decision_id=decision.id,
                                symbol=trade_details["symbol"],
                                side=trade_details["side"],
                                price=trade_details["price"],
                                amount=trade_details["amount"],
                                cost=trade_details["cost"],
                                fee=trade_details["fee"],
                                fee_currency=trade_details["fee_currency"],
                                binance_order_id=trade_details["binance_order_id"],
                                is_paper=trade_details["is_paper"]
                            )
                            
                            send_alert(f"✅ Trade EXECUTED successfully: {trade_details['side'].upper()} {trade_details['amount']} {trade_details['symbol']} @ {trade_details['price']}")
                        except Exception as exec_err:
                            logger.error(f"Error placing approved trade: {exec_err}")
                            send_alert(f"🚨 FAILED to execute trade for strategy '{strategy_name}': {exec_err}")
                            
            # Run post-trade reflection to update lessons
            import asyncio
            try:
                if self.reflector:
                    asyncio.run(self.reflector.reflect())
            except Exception as ref_err:
                logger.error(f"Failed to execute async reflection: {ref_err}")

            # Regenerate operation dashboard
            try:
                generate_dashboard()
            except Exception as e:
                logger.error(f"Dashboard generation failed: {e}")
        else:
            logger.info("No triggers fired. Bot remains in sensing loop.")

    def shutdown(self):
        """Gracefully disconnects and releases database connections."""
        logger.info("Shutting down MainRunner...")
        self.is_running = False
        
        # Clean up database sessions
        if self.repository:
            self.repository.remove_session()
            
        logger.info("MainRunner shutdown complete.")

