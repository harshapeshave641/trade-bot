import logging
import ccxt
from typing import Dict, Any

logger = logging.getLogger(__name__)

class TradingTool:
    """Execution Layer: wraps CCXT order placement actions with safety validations."""
    
    def __init__(self, exchange: ccxt.binance):
        self.exchange = exchange

    def execute_order(self, symbol: str, side: str, amount: float, price: float = None) -> Dict[str, Any]:
        """
        Places a limit or market order on the exchange and returns the normalized transaction details.
        
        Args:
            symbol: Trading pair e.g., "BTC/USDT".
            side: "buy" or "sell".
            amount: Position amount to buy/sell.
            price: Order price. If None, places a market order.
            
        Returns:
            Dict[str, Any]: Normalized trade dictionary details.
        """
        order_type = "limit" if price is not None else "market"
        side = side.lower()
        
        logger.info(f"Placing {order_type.upper()} {side.upper()} order for {amount} {symbol}...")
        
        try:
            # Place order on exchange
            order = self.exchange.create_order(
                symbol=symbol,
                type=order_type,
                side=side,
                amount=amount,
                price=price
            )
            
            logger.info(f"Successfully placed order. Binance ID: {order.get('id')}")
            
            # Normalize response fields
            fee_cost = 0.0
            fee_currency = "USDT"
            fee_info = order.get("fee")
            if fee_info and isinstance(fee_info, dict):
                fee_cost = fee_info.get("cost", 0.0) or 0.0
                fee_currency = fee_info.get("currency", "USDT")
                
            cost_val = order.get("cost")
            if cost_val is None or cost_val == 0.0:
                trade_price = order.get("price") or price or 0.0
                trade_amount = order.get("amount") or amount
                cost_val = trade_price * trade_amount

            return {
                "binance_order_id": str(order.get("id")),
                "symbol": order.get("symbol", symbol),
                "side": order.get("side", side),
                "price": float(order.get("price", price or 0.0)),
                "amount": float(order.get("amount", amount)),
                "cost": float(cost_val),
                "fee": float(fee_cost),
                "fee_currency": fee_currency,
                "is_paper": "testnet" in str(self.exchange.urls.get("api", ""))
            }
            
        except ccxt.InvalidNonce as nonce_err:
            logger.warning("Timestamp out of sync (WSL time drift). Syncing exchange time difference and retrying...")
            try:
                self.exchange.load_markets(True)
                order = self.exchange.create_order(
                    symbol=symbol,
                    type=order_type,
                    side=side,
                    amount=amount,
                    price=price
                )
                logger.info(f"Successfully placed order after time-sync. Binance ID: {order.get('id')}")
                
                fee_cost = 0.0
                fee_currency = "USDT"
                fee_info = order.get("fee")
                if fee_info and isinstance(fee_info, dict):
                    fee_cost = fee_info.get("cost", 0.0) or 0.0
                    fee_currency = fee_info.get("currency", "USDT")
                    
                cost_val = order.get("cost")
                if cost_val is None or cost_val == 0.0:
                    trade_price = order.get("price") or price or 0.0
                    trade_amount = order.get("amount") or amount
                    cost_val = trade_price * trade_amount

                return {
                    "binance_order_id": str(order.get("id")),
                    "symbol": order.get("symbol", symbol),
                    "side": order.get("side", side),
                    "price": float(order.get("price", price or 0.0)),
                    "amount": float(order.get("amount", amount)),
                    "cost": float(cost_val),
                    "fee": float(fee_cost),
                    "fee_currency": fee_currency,
                    "is_paper": "testnet" in str(self.exchange.urls.get("api", ""))
                }
            except Exception as retry_err:
                logger.error(f"Failed trade placement retry after time sync: {retry_err}", exc_info=True)
                raise
        except Exception as e:
            logger.error(f"Failed to execute order on exchange: {e}", exc_info=True)
            raise
