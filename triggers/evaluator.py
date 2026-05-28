import logging
import datetime
import ccxt
from typing import List, Dict, Any
from history.repository import Repository
from history.models import Trigger
from triggers.conditions import (
    check_price_cross_below,
    check_price_cross_above,
    check_rsi_below,
    check_ema_crossover,
    check_macd_crossover
)

logger = logging.getLogger(__name__)

class TriggerEvaluator:
    """Sensing layer evaluator: polls Binance and triggers rule-based conditions."""
    
    def __init__(self, exchange: ccxt.binance, repository: Repository, cache=None):
        self.exchange = exchange
        self.repository = repository
        self.cache = cache

    def evaluate_all(self, strategy_id: int) -> List[Trigger]:
        """
        Polls necessary market data and evaluates active triggers.
        
        Returns:
            List[Trigger]: List of triggers that fired during this evaluation.
        """
        session = self.repository.get_session()
        try:
            active_triggers = session.query(Trigger).filter_by(strategy_id=strategy_id, is_active=True).all()
            if not active_triggers:
                logger.debug(f"No active triggers to evaluate for strategy ID: {strategy_id}.")
                return []
                
            fired_triggers = []
            
            # Cache tickers and OHLCV to minimize API rate limit usage within loop
            ticker_cache: Dict[str, Dict[str, Any]] = {}
            ohlcv_cache: Dict[str, List[List[float]]] = {}
            
            for trigger in active_triggers:
                trigger.last_evaluated = datetime.datetime.utcnow()
                fired = False
                params = trigger.parameters or {}
                symbol = params.get("symbol")
                
                if not symbol:
                    logger.warning(f"Trigger {trigger.id} '{trigger.name}' is missing 'symbol' parameter. Skipping.")
                    continue
                
                try:
                    if trigger.condition_type in ("price_cross_below", "price_cross_above"):
                        # Fetch ticker price
                        ticker = None
                        if self.cache:
                            ticker = self.cache.get_ticker(symbol)
                        if ticker is None:
                            if symbol not in ticker_cache:
                                logger.info(f"Fetching current price for {symbol}...")
                                ticker_cache[symbol] = self.exchange.fetch_ticker(symbol)
                            ticker = ticker_cache[symbol]
                            if self.cache:
                                self.cache.set_ticker(symbol, ticker)
                            
                        current_price = ticker.get("last")
                        threshold = float(params.get("threshold", 0.0))
                        
                        if current_price is not None:
                            if trigger.condition_type == "price_cross_below":
                                fired = check_price_cross_below(current_price, threshold)
                            elif trigger.condition_type == "price_cross_above":
                                fired = check_price_cross_above(current_price, threshold)
                        else:
                            logger.warning(f"Ticker price is None for {symbol}.")
                            
                    elif trigger.condition_type in ("rsi_below", "ema_crossover", "macd_crossover"):
                        timeframe = params.get("timeframe", "1h")
                        cache_key = f"{symbol}_{timeframe}"
                        
                        # Fetch OHLCV candles
                        candles = None
                        if self.cache:
                            candles = self.cache.get_ohlcv(symbol, timeframe)
                        if candles is None:
                            if cache_key not in ohlcv_cache:
                                logger.info(f"Fetching OHLCV candles for {symbol} ({timeframe})...")
                                ohlcv_cache[cache_key] = self.exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=50)
                            candles = ohlcv_cache[cache_key]
                            if self.cache:
                                self.cache.set_ohlcv(symbol, timeframe, candles)
                            
                        # Extract close prices
                        close_prices = [candle[4] for candle in candles if len(candle) >= 5]
                        
                        if trigger.condition_type == "rsi_below":
                            threshold = float(params.get("threshold", 30.0))
                            fired = check_rsi_below(close_prices, threshold)
                        elif trigger.condition_type == "ema_crossover":
                            fast = int(params.get("fast_period", 9))
                            slow = int(params.get("slow_period", 21))
                            fired = check_ema_crossover(close_prices, fast, slow)
                        elif trigger.condition_type == "macd_crossover":
                            fired = check_macd_crossover(close_prices)
                        
                    else:
                        logger.warning(f"Unknown condition type '{trigger.condition_type}' for trigger ID {trigger.id}.")
                        
                except Exception as ex:
                    logger.error(f"Error evaluating trigger {trigger.id} '{trigger.name}': {ex}", exc_info=True)
                    continue
                
                if fired:
                    trigger.last_fired = datetime.datetime.utcnow()
                    fired_triggers.append(trigger)
                    logger.info(f"🔥 TRIGGER FIRED: '{trigger.name}' condition satisfied!")
            
            if fired_triggers:
                session.commit()
            else:
                session.commit()  # commit the last_evaluated update anyway
                
            return fired_triggers
            
        except Exception as e:
            session.rollback()
            logger.error(f"Failed to evaluate triggers: {e}", exc_info=True)
            raise
        finally:
            self.repository.remove_session()
