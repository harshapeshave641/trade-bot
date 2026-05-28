import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

class Config:
    """Configuration loader for the Binance AI Trading Bot."""
    
    # Binance settings
    BINANCE_API_KEY = os.getenv("BINANCE_API_KEY")
    BINANCE_API_SECRET = os.getenv("BINANCE_API_SECRET")
    # CCXT has testnet toggle
    BINANCE_USE_TESTNET = os.getenv("BINANCE_USE_TESTNET", "true").lower() in ("true", "1", "yes")
    
    # Database settings
    DATABASE_URL = os.getenv("DATABASE_URL")
    if not DATABASE_URL:
        # Default fallback to localhost docker postgres url
        DATABASE_URL = "postgresql://postgres:postgres@localhost:5432/trade_bot"
        
    # Environment mode (paper vs live)
    # Default is paper trading as per Phase 0 / Core Principles (paper trading only until Phase 4)
    ENVIRONMENT = os.getenv("ENVIRONMENT", "paper").lower()
    
    # Logging
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

    @classmethod
    def validate(cls):
        """Validate crucial settings for runner execution."""
        # For paper-trading with CCXT testnet, we still need API credentials to fetch balances or create orders.
        if not cls.BINANCE_API_KEY or not cls.BINANCE_API_SECRET:
            raise ValueError(
                "BINANCE_API_KEY and BINANCE_API_SECRET must be configured in .env. "
                "Please set up a Binance Testnet account and provide them."
            )
        
        # Verify db url schema
        if not cls.DATABASE_URL.startswith("postgresql://") and not cls.DATABASE_URL.startswith("postgresql+psycopg2://"):
            raise ValueError(
                "DATABASE_URL must be a valid PostgreSQL connection string starting with 'postgresql://' or 'postgresql+psycopg2://'"
            )
