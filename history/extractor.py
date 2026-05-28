import logging
import datetime
import ccxt
from typing import List, Dict, Any
from history.repository import Repository
from history.models import Trade

logger = logging.getLogger(__name__)

class HistoryExtractor:
    """Fetches, normalizes, and stores execution trade history from Binance using CCXT."""
    
    def __init__(self, exchange: ccxt.binance, repository: Repository):
        self.exchange = exchange
        self.repository = repository

    def sync_trades(self, strategy_id: int, symbol: str, since_days: int = 30) -> int:
        """
        Fetches trades for a symbol from Binance, normalizes them, and saves them to the DB.
        
        Args:
            strategy_id: The ID of the strategy profile this trade sync belongs to.
            symbol: The trading pair symbol (e.g., BTC/USDT).
            since_days: Fetch trades since this many days ago.
            
        Returns:
            int: Number of new trades successfully imported and saved.
        """
        try:
            logger.info(f"Syncing trades for {symbol} over the last {since_days} days...")
            
            # Calculate since timestamp in milliseconds
            since_dt = datetime.datetime.utcnow() - datetime.timedelta(days=since_days)
            since_timestamp = int(since_dt.timestamp() * 1000)
            
            # Fetch trades from exchange
            raw_trades = self.exchange.fetch_my_trades(symbol=symbol, since=since_timestamp)
            logger.info(f"Fetched {len(raw_trades)} raw trades from exchange for {symbol}.")
            
            imported_count = 0
            session = self.repository.get_session()
            
            try:
                for t in raw_trades:
                    trade_id = str(t.get("id"))
                    
                    # Deduplicate: check if trade already exists
                    existing = session.query(Trade).filter_by(binance_order_id=trade_id).first()
                    if existing:
                        continue
                    
                    # Normalize fee
                    fee_amount = None
                    fee_currency = None
                    fee_info = t.get("fee")
                    if fee_info and isinstance(fee_info, dict):
                        fee_amount = fee_info.get("cost")
                        fee_currency = fee_info.get("currency")
                    
                    # Handle executed datetime
                    timestamp = t.get("timestamp")
                    if timestamp:
                        executed_at = datetime.datetime.utcfromtimestamp(timestamp / 1000.0)
                    else:
                        executed_at = datetime.datetime.utcnow()
                    
                    # Create normalized DB model
                    trade = Trade(
                        strategy_id=strategy_id,
                        binance_order_id=trade_id,
                        symbol=t.get("symbol", symbol),
                        side=t.get("side"),
                        price=float(t.get("price", 0.0)),
                        amount=float(t.get("amount", 0.0)),
                        cost=float(t.get("cost", 0.0)),
                        fee=float(fee_amount) if fee_amount is not None else 0.0,
                        fee_currency=fee_currency or "USDT",
                        executed_at=executed_at,
                        is_paper=self.exchange.urls.get("api") is not None and "testnet" in str(self.exchange.urls.get("api"))
                    )
                    
                    session.add(trade)
                    imported_count += 1
                
                if imported_count > 0:
                    session.commit()
                    logger.info(f"Successfully committed {imported_count} new trades to the database.")
                else:
                    logger.info("No new trades found to import.")
                    
                return imported_count
                
            except Exception as e:
                session.rollback()
                logger.error(f"Error processing trade sync: {e}", exc_info=True)
                raise
            finally:
                self.repository.remove_session()
                
        except Exception as e:
            logger.error(f"Failed to sync trades from exchange: {e}", exc_info=True)
            raise

    def reconstruct_positions(self, strategy_id: int) -> Dict[str, Dict[str, float]]:
        """
        Reconstructs the active positions and their cost-basis using FIFO matching
        on historical trades retrieved from the database.
        
        Returns:
            Dict[str, Dict[str, float]]: e.g., {"BTC/USDT": {"amount": 0.005, "entry_price": 58000.0}}
        """
        session = self.repository.get_session()
        try:
            trades = (
                session.query(Trade)
                .filter_by(strategy_id=strategy_id)
                .order_by(Trade.executed_at.asc())
                .all()
            )
            
            # Group trades by symbol
            symbol_trades = {}
            for t in trades:
                symbol_trades.setdefault(t.symbol, []).append(t)
                
            reconstructed = {}
            for symbol, t_list in symbol_trades.items():
                buys = []  # List of {"price": float, "amount": float}
                for t in t_list:
                    side = t.side.lower()
                    if side == "buy":
                        buys.append({"price": t.price, "amount": t.amount})
                    elif side == "sell":
                        sell_qty = t.amount
                        while sell_qty > 0 and buys:
                            if buys[0]["amount"] <= sell_qty:
                                sell_qty -= buys[0]["amount"]
                                buys.pop(0)
                            else:
                                buys[0]["amount"] -= sell_qty
                                sell_qty = 0
                                
                total_qty = sum(b["amount"] for b in buys)
                if total_qty > 0:
                    total_cost = sum(b["price"] * b["amount"] for b in buys)
                    avg_price = total_cost / total_qty
                    reconstructed[symbol] = {
                        "amount": total_qty,
                        "entry_price": avg_price
                    }
            return reconstructed
        finally:
            self.repository.remove_session()
class MockHistoryExtractor(HistoryExtractor):
    """Fallback extractor that injects mock trades when credentials are not configured or testnet is empty."""
    
    def sync_trades(self, strategy_id: int, symbol: str, since_days: int = 30) -> int:
        logger.info(f"[Mock] Simulating trade sync for {symbol} (no exchange connection)...")
        session = self.repository.get_session()
        try:
            # Check if any trades already exist for this strategy to prevent duplicate mock injection
            existing_count = session.query(Trade).filter_by(strategy_id=strategy_id, symbol=symbol).count()
            if existing_count > 0:
                logger.info(f"[Mock] Trades already exist for strategy {strategy_id}. Skipping mock injection.")
                return 0
                
            # Create two dummy trades
            trade1 = Trade(
                strategy_id=strategy_id,
                binance_order_id="mock_order_001",
                symbol=symbol,
                side="buy",
                price=50000.0,
                amount=0.01,
                cost=500.0,
                fee=0.5,
                fee_currency="USDT",
                executed_at=datetime.datetime.utcnow() - datetime.timedelta(days=2),
                is_paper=True
            )
            
            trade2 = Trade(
                strategy_id=strategy_id,
                binance_order_id="mock_order_002",
                symbol=symbol,
                side="sell",
                price=52000.0,
                amount=0.01,
                cost=520.0,
                fee=0.52,
                fee_currency="USDT",
                executed_at=datetime.datetime.utcnow() - datetime.timedelta(days=1),
                is_paper=True
            )
            
            session.add(trade1)
            session.add(trade2)
            session.commit()
            logger.info("[Mock] Injected 2 simulated trades into database.")
            return 2
        except Exception as e:
            session.rollback()
            logger.error(f"[Mock] Failed to inject mock trades: {e}")
            raise
        finally:
            self.repository.remove_session()
