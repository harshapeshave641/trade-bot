import time
import logging
from typing import Dict, Any, List, Optional

logger = logging.getLogger(__name__)

class MarketCache:
    """
    Persistent in-memory cache to store tickers, OHLCV candles, strategy rules, 
    and open positions. Includes TTL-based expiration to prevent redundant API queries.
    """
    
    def __init__(self, ticker_ttl: float = 10.0, ohlcv_ttl: float = 30.0):
        self.ticker_ttl = ticker_ttl
        self.ohlcv_ttl = ohlcv_ttl
        
        self._tickers: Dict[str, Dict[str, Any]] = {}  # symbol -> {data, timestamp}
        self._ohlcv: Dict[str, Dict[str, Any]] = {}    # symbol_timeframe -> {data, timestamp}
        
        self.strategy_rules: Dict[str, Any] = {}
        self.balances: Dict[str, Any] = {}
        self.positions: Dict[str, Dict[str, Any]] = {}  # symbol -> {amount, entry_price}

    def get_ticker(self, symbol: str) -> Optional[Dict[str, Any]]:
        entry = self._tickers.get(symbol)
        if entry and (time.time() - entry["timestamp"] < self.ticker_ttl):
            return entry["data"]
        return None

    def set_ticker(self, symbol: str, data: Dict[str, Any]):
        self._tickers[symbol] = {
            "data": data,
            "timestamp": time.time()
        }

    def get_ohlcv(self, symbol: str, timeframe: str) -> Optional[List[List[float]]]:
        key = f"{symbol}_{timeframe}"
        entry = self._ohlcv.get(key)
        if entry and (time.time() - entry["timestamp"] < self.ohlcv_ttl):
            return entry["data"]
        return None

    def set_ohlcv(self, symbol: str, timeframe: str, data: List[List[float]]):
        key = f"{symbol}_{timeframe}"
        self._ohlcv[key] = {
            "data": data,
            "timestamp": time.time()
        }

    def clear(self):
        self._tickers.clear()
        self._ohlcv.clear()
        self.positions.clear()
        self.balances.clear()
        logger.debug("MarketCache cleared.")
