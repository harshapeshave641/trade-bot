plan.mdmarkdown

# Binance AI Trading Bot - Project Plan

**Project Goal**: Build a robust, self-improving, LLM-driven trading bot that is reactive (trigger-based), safe, interpretable, and evolves through structured history and reflection. Start strictly with paper trading.

**Core Principles** (Non-negotiable)
- Context Assembly > Raw LLM power
- Enforced Chain-of-Thought in every LLM decision
- Tools return human-readable prose summaries (not raw JSON dumps)
- Risk Guard logs rejections into history
- Reflector runs asynchronously
- Clear separation of concerns with strong abstractions
- Everything fails safely and logs visibly
- Paper trading only until Phase 4

---

## High-Level Architecture

### Layers
1. **Strategy Layer** – StrategyProfile (risk appetite, goals, rules, active triggers)
2. **Sensing Layer** – Continuous data polling + Trigger Evaluator
3. **Context Assembly Layer** – Builds rich, narrative context for LLM
4. **Reasoning Layer** – LLM Agent (with enforced CoT)
5. **Safety Layer** – Risk Guard
6. **Execution Layer** – Bot Action Tools (thin, validated)
7. **Memory Layer** – Structured History (Trades, Snapshots, Decisions, Lessons)
8. **Evolution Layer** – Async Reflector

**Main Runner** orchestrates the continuous loop.

---

## Module Structure (Clean & Maintainable)

binance-ai-bot/
├── core/                    # Core abstractions
│   ├── strategy.py          # StrategyProfile, Trigger models
│   ├── runner.py            # MainRunner
│   ├── context.py           # ContextAssembler
│   └── guard.py             # RiskGuard
├── actions/                 # Bot Action Layer (Tools)
│   ├── portfolio.py
│   ├── trading.py
│   ├── history.py
│   └── strategy_manager.py
├── llm/                     # LLM related
│   ├── agent.py
│   ├── prompts.py           # System prompts + CoT templates
│   └── reflector.py
├── triggers/                # Trigger system
│   ├── evaluator.py
│   └── conditions.py
├── history/                 # Structured History
│   ├── models.py            # DB models (SQLAlchemy)
│   ├── extractor.py
│   └── repository.py
├── monitoring/              # Logging, alerts, metrics
├── config/
├── tests/
└── scripts/                 # Migration, setup scripts

All modules must have clear interfaces, type hints, and comprehensive logging.

---

## Phased Development Plan

### Phase 0: Foundation & Setup (1-2 days)
**Goal**: Project skeleton + paper trading ready

**Deliverables**:
- Project structure created
- Environment setup (`.env` for Binance testnet keys)
- Basic DB setup (PostgreSQL) with initial models (StrategyProfile, Triggers, PortfolioSnapshot, Trade, Decision)
- CCXT connection to Binance testnet (paper trading)
- Simple MainRunner that can start/stop
- Basic logging + error handling framework

**Success Criteria**:
- Bot starts and connects to Binance testnet successfully
- Can fetch balance and create one portfolio snapshot
- All modules have basic tests or manual verification scripts

**Exit Condition**: Move to Phase 1 only after successful testnet connection and DB write test.

---

### Phase 1: History & Context Assembly (2-3 days)
**Goal**: Strong memory foundation

**Deliverables**:
- Complete HistoryExtractor (normalizes Binance trades → structured records)
- Portfolio snapshot creation (periodic)
- ContextAssembler that turns raw data into rich prose narratives
- Tools that return readable summaries (`get_recent_history()` returns narrative, not JSON array)
- Basic StrategyProfile CRUD

**Key Focus**:
- Context must be readable out loud
- Include trigger explanation, exposure %, narrative insights

**Success Criteria**:
- Can sync last 30 days of (paper) trades
- ContextAssembler produces coherent 300-600 word summaries
- All history is queryable and linked to strategies

---

### Phase 2: Triggers + Main Loop (2-3 days)
**Goal**: Reactive sensing system

**Deliverables**:
- Trigger system (condition definitions + evaluator)
- Background job that continuously polls data and evaluates triggers
- MainRunner full cycle (Data → Trigger Eval → Context → LLM stub)
- Proper failure handling (retries, circuit breakers, graceful degradation)

**Success Criteria**:
- Bot runs continuously without crashing
- Triggers fire correctly and log clearly
- System survives temporary API failures

---

### Phase 3: LLM Agent + Safety (3-4 days)
**Goal**: Intelligent, safe decision making

**Deliverables**:
- LLM Agent with strict Chain-of-Thought prompt template:

  ANALYSIS:
  HYPOTHESIS:
  CONFIDENCE:
  ACTION PLAN:
  TOOL CALLS:

- RiskGuard implementation (position sizing, exposure limits, daily loss limits, etc.)
- All tools integrated (portfolio, trade, history, strategy update)
- Guard rejections are logged as Decisions in history
- Async Reflector (separate background task)

**Success Criteria**:
- LLM produces consistent, interpretable outputs
- RiskGuard rejects unsafe proposals and logs them
- Full cycle (Trigger → Context → LLM → Guard → Execute or Reject) works end-to-end in paper mode

---

### Phase 4: Execution + Monitoring (2 days)
**Goal**: Safe paper trading with visibility

**Deliverables**:
- Real order placement on testnet (paper)
- Full monitoring dashboard or detailed logs
- Telegram/Slack alerts for major decisions/rejections
- Trade outcome tracking
- Basic backtesting capability for strategy validation

**Success Criteria**:
- Bot runs 24+ hours without manual intervention
- All actions and decisions fully traceable
- You can understand every decision from logs/history

**Exit Condition**: Minimum 1 week of stable paper trading with acceptable performance before considering real money.

---

### Phase 5: Evolution & Self-Improvement (Ongoing)
**Deliverables**:
- Reflector produces concise lessons after trades
- Strategy version management
- Ability for LLM to propose new triggers (human approval first)
- Periodic performance review reports

---

## Cross-Cutting Concerns (Apply in Every Phase)

**Failure Handling**:
- All external calls (Binance, LLM) wrapped in retries + circuit breakers
- Graceful degradation (if LLM fails → alert + fallback to conservative mode)
- Detailed structured logging for every step
- Transaction safety for history writes

**Testing Strategy**:
- Unit tests for ContextAssembler, RiskGuard, Trigger conditions
- Integration tests for full cycle (paper mode)
- Manual verification scripts per phase

**Code Quality**:
- Strong typing
- Clear abstractions and interfaces
- Comprehensive docstrings
- Separation between "what" (interface) and "how" (implementation)

**Security & Safety**:
- Secrets in environment only
- Paper trading by default (config flag for live)
- Multiple layers of risk controls

---

## Success Metrics (Overall)

- System runs reliably 24/7
- Decisions are interpretable and logged
- History grows into useful institutional knowledge
- Risk Guard is never bypassed
- You can explain every trade using the stored context + reasoning

---



