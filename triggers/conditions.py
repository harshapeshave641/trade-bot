import logging
from typing import List, Tuple

logger = logging.getLogger(__name__)

def check_price_cross_below(current_price: float, threshold: float) -> bool:
    """Returns True if the current price is strictly below the threshold."""
    return current_price < threshold

def check_price_cross_above(current_price: float, threshold: float) -> bool:
    """Returns True if the current price is strictly above the threshold."""
    return current_price > threshold

def calculate_rsi(prices: List[float], period: int = 14) -> float:
    """
    Calculates the Relative Strength Index (RSI) for a list of close prices.
    Uses Wilder's smoothing method.
    """
    if len(prices) < period + 1:
        logger.warning(f"Insufficient price history for RSI calculation. Need at least {period + 1} points, got {len(prices)}.")
        return 50.0  # Return neutral RSI if not enough data
        
    gains = []
    losses = []
    
    for i in range(1, len(prices)):
        change = prices[i] - prices[i - 1]
        if change > 0:
            gains.append(change)
            losses.append(0.0)
        else:
            gains.append(0.0)
            losses.append(abs(change))
            
    # Calculate first average gain and loss
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    
    # Wilder's smoothing technique
    for i in range(period, len(gains)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
        
    rs = avg_gain / avg_loss
    rsi = 100.0 - (100.0 / (1 + rs))
    return rsi

def check_rsi_below(prices: List[float], threshold: float, period: int = 14) -> bool:
    """Returns True if the calculated RSI is strictly below the threshold."""
    rsi = calculate_rsi(prices, period)
    logger.debug(f"Calculated RSI: {rsi:.2f} (Threshold: {threshold})")
    return rsi < threshold

def calculate_ema(prices: List[float], period: int) -> List[float]:
    """Calculates Exponential Moving Average (EMA) list for close prices."""
    if len(prices) < period:
        logger.warning(f"Insufficient history for EMA. Need {period}, got {len(prices)}.")
        return prices.copy()
        
    multiplier = 2.0 / (period + 1.0)
    ema_list = []
    
    # First point is SMA
    sma = sum(prices[:period]) / period
    ema_list.append(sma)
    
    for price in prices[period:]:
        next_ema = (price - ema_list[-1]) * multiplier + ema_list[-1]
        ema_list.append(next_ema)
        
    # Pre-pad with SMA values to align indices with prices
    return [sma] * (period - 1) + ema_list

def check_ema_crossover(prices: List[float], fast_period: int = 9, slow_period: int = 21) -> bool:
    """Returns True if fast EMA crosses above slow EMA on the latest candle."""
    if len(prices) < slow_period + 2:
        return False
        
    fast_ema = calculate_ema(prices, fast_period)
    slow_ema = calculate_ema(prices, slow_period)
    
    # Check crossover condition on last two values
    # Crossed above: fast > slow now, and fast <= slow in previous period
    crossed_above = (fast_ema[-1] > slow_ema[-1]) and (fast_ema[-2] <= slow_ema[-2])
    return crossed_above

def calculate_macd(prices: List[float], fast_period: int = 12, slow_period: int = 26, signal_period: int = 9) -> Tuple[List[float], List[float]]:
    """Calculates MACD Line and Signal Line lists."""
    if len(prices) < slow_period + signal_period:
        logger.warning(f"Insufficient price history for MACD. Need {slow_period + signal_period}, got {len(prices)}.")
        # Return empty/dummy lists
        return [0.0] * len(prices), [0.0] * len(prices)
        
    fast_ema = calculate_ema(prices, fast_period)
    slow_ema = calculate_ema(prices, slow_period)
    
    macd_line = [f - s for f, s in zip(fast_ema, slow_ema)]
    signal_line = calculate_ema(macd_line, signal_period)
    
    return macd_line, signal_line

def check_macd_crossover(prices: List[float]) -> bool:
    """Returns True if MACD Line crosses above Signal Line on the latest candle."""
    macd_line, signal_line = calculate_macd(prices)
    if len(macd_line) < 2:
        return False
        
    crossed_above = (macd_line[-1] > signal_line[-1]) and (macd_line[-2] <= signal_line[-2])
    return crossed_above
