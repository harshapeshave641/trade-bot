import logging
import ccxt
from typing import Dict, Any, Tuple

logger = logging.getLogger(__name__)

class PortfolioTool:
    """Action tool for checking portfolio status and generating human-readable narrative summaries."""
    
    def __init__(self, exchange: ccxt.binance):
        self.exchange = exchange

    def fetch_portfolio_state(self) -> Tuple[Dict[str, Any], str]:
        """
        Fetches current balance from Binance, estimates total valuation in USDT using tickers,
        and generates a detailed prose narrative summary.
        
        Returns:
            Tuple[Dict[str, Any], str]: 
                - Numeric portfolio state dict: {"total_usdt": float, "balances": dict}
                - Prose narrative summary describing the portfolio state.
        """
        try:
            logger.info("Fetching balance from exchange...")
            try:
                balance = self.exchange.fetch_balance()
            except ccxt.InvalidNonce:
                logger.warning("Timestamp out of sync (WSL time drift). Syncing exchange time difference and retrying balance fetch...")
                self.exchange.load_markets(True)
                balance = self.exchange.fetch_balance()
            
            # Filter assets with positive balances (free + used > 0)
            holdings = {}
            for asset, details in balance.items():
                if isinstance(details, dict) and 'total' in details:
                    total = details['total']
                    if total and total > 0.0:
                        holdings[asset] = {
                            "free": details.get("free", 0.0),
                            "used": details.get("used", 0.0),
                            "total": total
                        }
            
            # Fetch prices for held assets to estimate USDT value
            total_usdt_value = 0.0
            asset_valuations = {}
            
            # Get tickers for all holding assets compared to USDT (except USDT itself)
            symbols_to_fetch = [
                f"{asset}/USDT" for asset in holdings 
                if asset != "USDT" and f"{asset}/USDT" in self.exchange.markets and asset.isascii() and asset.isupper()
            ]
            
            tickers = {}
            if symbols_to_fetch:
                try:
                    tickers = self.exchange.fetch_tickers(symbols_to_fetch)
                except Exception as ex:
                    logger.warning(f"Failed to fetch tickers for {symbols_to_fetch}, using fallback logic: {ex}")
            
            for asset, details in holdings.items():
                total_amount = details["total"]
                if asset == "USDT":
                    valuation = total_amount
                else:
                    symbol = f"{asset}/USDT"
                    if symbol not in self.exchange.markets:
                        price = 0.0
                    else:
                        ticker = tickers.get(symbol)
                        if ticker and 'last' in ticker and ticker['last'] is not None:
                            price = ticker['last']
                        else:
                            # Try individual fetch as fallback
                            try:
                                price_ticker = self.exchange.fetch_ticker(symbol)
                                price = price_ticker.get('last', 0.0) or 0.0
                            except Exception:
                                logger.error(f"Could not fetch price for {symbol}. Valued at 0.")
                                price = 0.0
                
                    valuation = total_amount * price
                
                asset_valuations[asset] = {
                    "amount": total_amount,
                    "free": details["free"],
                    "used": details["used"],
                    "usdt_value": valuation
                }
                total_usdt_value += valuation
            
            # Generate narrative
            prose_parts = []
            prose_parts.append(f"The portfolio currently holds a total estimated value of {total_usdt_value:.2f} USDT.")
            
            if not asset_valuations:
                prose_parts.append("The portfolio is currently empty (zero balances).")
            else:
                prose_parts.append("The holdings consist of:")
                for asset, info in asset_valuations.items():
                    pct = (info["usdt_value"] / total_usdt_value * 100.0) if total_usdt_value > 0 else 0.0
                    if asset == "USDT":
                        prose_parts.append(f"  - {info['amount']:.2f} USDT (representing {pct:.1f}% of total portfolio)")
                    else:
                        prose_parts.append(
                            f"  - {info['amount']:.6f} {asset} (valued at {info['usdt_value']:.2f} USDT, "
                            f"representing {pct:.1f}% exposure, with {info['free']:.6f} free and {info['used']:.6f} locked)"
                        )
            
            prose_narrative = "\n".join(prose_parts)
            
            state_dict = {
                "total_usdt": total_usdt_value,
                "balances": asset_valuations
            }
            
            return state_dict, prose_narrative
            
        except Exception as e:
            logger.error(f"Error fetching portfolio balance and tickers: {e}", exc_info=True)
            raise
