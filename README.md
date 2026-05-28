# Binance AI Trading Bot

A production-grade, self-improving, LLM-driven trading bot designed for reactive, safe, and interpretable automated paper trading on the Binance Testnet.

## Architecture

The system splits decision and evolution processes into separate hot paths (decision-making) and async paths (reflection and learning).

![Architecture Diagram](architecture.png)

### Key Architectural Layers

1. **Data Stores**:
   - **PostgreSQL**: Records trades, strategy rules, triggers, and decision audits.
   - **Vector Database/Lessons Store**: Acts as the long-term memory of the bot, matching past insights against active trigger conditions.
   - **Binance API**: Relies on CCXT to fetch ticker prices, order logs, and balances.

2. **Hot Path (Decision Loop)**:
   - **Binance Poll**: Fetches ticker prices and candle metrics for all active pairs.
   - **Trigger Evaluator**: A rule-based sensing layer calculating technical indicators (EMA, MACD, RSI) in pure Python.
   - **Context Assembly**: Compresses portfolio exposure, balances, closed trade KPIs (win rate, profit factor, net P&L), and matches the top 3 relevant historical lessons into a token-efficient markdown context.
   - **LLM Decision Agent**: Reads the narrative context and processes a structured Chain-of-Thought reasoning path to output holding, buying, selling, or trigger creation proposals.
   - **Hard Guard (RiskGuard)**: A code-only safety layer verifying maximum exposure limits, stop-loss targets, daily loss limits, and trade sizes.
   - **Execution**: Dispatches orders to the Binance Testnet exchange.
   - **Structured Log Write**: Records the full decision flow (context, reasoning, and status) into the database.

3. **Async Path (Reflection & Learning)**:
   - **Hourly Cron**: Periodically triggers the reflection batch.
   - **LLM Reflection Agent**: Re-evaluates closed positions to extract insights.
   - **Lesson Writer**: Commits positive or negative lessons mapped to specific asset/trigger/outcome labels.
   - **Strategy Evolver**: Proposes trigger parameter updates to optimize future performance.
   - **Human Review Gate**: Requires explicit operator approval before updates are committed to the live strategy profile.

---

## Directory Structure

```
trade-bot/
├── actions/             # Action tools (portfolio, trading, history)
├── config/              # Configuration validation and environment variables
├── core/                # Core execution loop, context assembly, and risk guards
├── history/             # Database ORM models and history extraction sync
├── llm/                 # LLM generation and reflection agents
├── monitoring/          # Alerting mechanisms
├── scripts/             # Setup, dashboard generation, and verification scripts
├── triggers/            # Sensing triggers and crossover calculations
├── tests/               # Test suites
├── dashboard.html       # Real-time performance monitoring dashboard
└── README.md            # Project documentation
```

---

## Getting Started

### Prerequisites

- Python 3.10 or higher
- PostgreSQL Database
- Binance Testnet API credentials

### Installation

1. Clone the repository:
   ```bash
   git clone <repository-url>
   cd trade-bot
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Configure environment variables in `.env`:
   ```ini
   DATABASE_URL=postgresql://user:password@localhost:5432/trade_bot
   BINANCE_API_KEY=your_binance_testnet_api_key
   BINANCE_API_SECRET=your_binance_testnet_api_secret
   BINANCE_USE_TESTNET=true
   GEMINI_API_KEY=your_gemini_api_key
   ```

### Running the Bot

To start the paper trading bot loop:
```bash
python3 scripts/run_paper_trading.py
```
