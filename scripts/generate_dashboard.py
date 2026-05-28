import os
import sys
import html
import datetime
from typing import List

# Ensure root directory is in python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.config import Config
from history.repository import Repository
from history.models import PortfolioSnapshot, Decision, Trade, Lesson, Trigger

def generate_dashboard():
    """Queries PostgreSQL database and generates a gorgeous static HTML dark-mode dashboard."""
    repo = Repository(Config.DATABASE_URL)
    session = repo.get_session()
    
    try:
        # Fetch snapshots, decisions, trades, lessons, triggers
        snapshots = session.query(PortfolioSnapshot).order_by(PortfolioSnapshot.timestamp.desc()).limit(20).all()
        decisions = session.query(Decision).order_by(Decision.timestamp.desc()).limit(15).all()
        trades = session.query(Trade).order_by(Trade.executed_at.desc()).limit(15).all()
        lessons = session.query(Lesson).order_by(Lesson.timestamp.desc()).limit(10).all()
        triggers = session.query(Trigger).order_by(Trigger.is_active.desc(), Trigger.name).all()
        
        # Calculate Realized and Unrealized PnL from all trades
        all_trades = session.query(Trade).order_by(Trade.executed_at.asc()).all()
        realized_pnl = 0.0
        positions = {}
        for t in all_trades:
            sym = t.symbol
            qty = t.amount
            px = t.price
            side = t.side.lower()
            
            if side == "buy":
                if sym not in positions:
                    positions[sym] = []
                positions[sym].append({"qty": qty, "price": px})
            elif side == "sell":
                sell_qty = qty
                while sell_qty > 0 and sym in positions and positions[sym]:
                    oldest_buy = positions[sym][0]
                    buy_qty = oldest_buy["qty"]
                    buy_px = oldest_buy["price"]
                    
                    if buy_qty <= sell_qty:
                        realized_pnl += buy_qty * (px - buy_px)
                        sell_qty -= buy_qty
                        positions[sym].pop(0)
                    else:
                        realized_pnl += sell_qty * (px - buy_px)
                        oldest_buy["qty"] -= sell_qty
                        sell_qty = 0
                        
        unrealized_pnl = 0.0
        latest_snapshot = snapshots[0] if snapshots else None
        if latest_snapshot and latest_snapshot.balances:
            for sym, holdings_list in positions.items():
                asset = sym.split("/")[0]
                if asset in latest_snapshot.balances:
                    balance_info = latest_snapshot.balances[asset]
                    total_amount = balance_info.get("amount", 0.0)
                    usdt_val = balance_info.get("usdt_value", 0.0)
                    if total_amount > 0:
                        current_price = usdt_val / total_amount
                        open_qty = sum(b["qty"] for b in holdings_list)
                        cost_basis = sum(b["qty"] * b["price"] for b in holdings_list)
                        unrealized_pnl += (open_qty * current_price) - cost_basis
                    
        total_pnl = realized_pnl + unrealized_pnl
        
        realized_pnl_class = "val-positive" if realized_pnl > 0 else ("val-negative" if realized_pnl < 0 else "val-neutral")
        unrealized_pnl_class = "val-positive" if unrealized_pnl > 0 else ("val-negative" if unrealized_pnl < 0 else "val-neutral")
        total_pnl_class = "val-positive" if total_pnl > 0 else ("val-negative" if total_pnl < 0 else "val-neutral")
        
        # Latest portfolio summary
        latest_val = 0.0
        latest_time = "Never"
        holdings_html = ""
        
        if snapshots:
            latest = snapshots[0]
            latest_val = latest.total_usdt_value
            latest_time = latest.timestamp.strftime('%Y-%m-%d %H:%M:%S') + " UTC"
            
            for asset, info in latest.balances.items():
                amount = info.get("amount", 0.0)
                usdt_val = info.get("usdt_value", 0.0)
                pct = (usdt_val / latest_val * 100.0) if latest_val > 0 else 0.0
                
                holdings_html += f"""
                <div class="holding-card">
                    <span class="holding-name">{html.escape(asset)}</span>
                    <span class="holding-amount">{amount:.6f}</span>
                    <span class="holding-val">${usdt_val:.2f} ({pct:.1f}%)</span>
                </div>
                """
        else:
            holdings_html = "<p class='no-data'>No portfolio snapshot recorded yet.</p>"
            
        # Compile Trade history rows
        trades_rows = ""
        for t in trades:
            side_class = "side-buy" if t.side.lower() == "buy" else "side-sell"
            mode_str = "Paper" if t.is_paper else "Live"
            trades_rows += f"""
            <tr id="trade-row-{t.id}">
                <td>{t.executed_at.strftime('%Y-%m-%d %H:%M:%S')}</td>
                <td>{html.escape(t.symbol)}</td>
                <td><span class="badge {side_class}">{html.escape(t.side.upper())}</span></td>
                <td>{t.amount:.6f}</td>
                <td>${t.price:.2f}</td>
                <td>${t.cost:.2f}</td>
                <td>{t.fee:.4f} {html.escape(t.fee_currency or 'USDT')}</td>
                <td><span class="badge badge-mode">{mode_str}</span></td>
            </tr>
            """
            
        if not trades:
            trades_rows = "<tr><td colspan='8' class='text-center no-data'>No trades executed yet.</td></tr>"
            
        # Compile Decisions rows
        decisions_rows = ""
        for d in decisions:
            status_class = "status-approved" if d.is_approved_by_guard else "status-rejected"
            status_text = "APPROVED" if d.is_approved_by_guard else "REJECTED"
            rejection_desc = d.guard_rejection_reason or ""
            
            decisions_rows += f"""
            <div class="decision-card" id="decision-card-{d.id}">
                <div class="decision-header">
                    <span class="decision-time">{d.timestamp.strftime('%Y-%m-%d %H:%M:%S')} UTC</span>
                    <span class="badge {status_class}">{status_text}</span>
                </div>
                <div class="decision-body">
                    <div class="decision-prop"><strong>Proposed Action:</strong> {html.escape(d.proposed_action)}</div>
                    {f'<div class="decision-reject"><strong>Reason:</strong> {html.escape(rejection_desc)}</div>' if rejection_desc else ''}
                    <details class="decision-cot">
                        <summary>View Agent Chain-of-Thought</summary>
                        <pre>{html.escape(d.reasoning_cot)}</pre>
                    </details>
                </div>
            </div>
            """
            
        if not decisions:
            decisions_rows = "<p class='no-data'>No bot decisions recorded yet.</p>"

        # Compile Lessons HTML
        lessons_html = ""
        for l in lessons:
            lessons_html += f"""
            <div class="lesson-card" id="lesson-card-{l.id}">
                <span class="lesson-time">{l.timestamp.strftime('%Y-%m-%d %H:%M:%S')} UTC</span>
                <p class="lesson-content">{html.escape(l.content)}</p>
            </div>
            """
        if not lessons:
            lessons_html = "<p class='no-data'>No insights reflected yet. Run trades to build lesson outcomes.</p>"

        # Compile Triggers HTML
        triggers_html = ""
        for tr in triggers:
            status_badge = "ACTIVE" if tr.is_active else "PENDING APPROVAL"
            status_class = "status-approved" if tr.is_active else "status-rejected"
            triggers_html += f"""
            <div class="trigger-row" id="trigger-row-{tr.id}">
                <div class="trigger-meta">
                    <span class="trigger-name"><strong>{html.escape(tr.name)}</strong></span>
                    <span class="trigger-cond">{html.escape(tr.condition_type)}</span>
                </div>
                <span class="badge {status_class}">{status_badge}</span>
            </div>
            """
        if not triggers:
            triggers_html = "<p class='no-data'>No active or proposed triggers found.</p>"

        # Beautiful responsive Chart data prep
        chart_labels = []
        chart_values = []
        for s in reversed(snapshots):
            chart_labels.append(s.timestamp.strftime('%H:%M:%S'))
            chart_values.append(s.total_usdt_value)

        # Main HTML Template with gradients, panels and Outfit typography
        html_template = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta name="description" content="Binance AI Trading Bot Operations and Safety Monitoring Dashboard.">
    <title>Binance AI Bot - Operations Dashboard</title>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;600;700&display=swap" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        :root {{
            --bg-primary: #0b0f19;
            --bg-secondary: #161c2d;
            --bg-tertiary: #20293d;
            --accent-glow: linear-gradient(135deg, #00f2fe 0%, #4facfe 100%);
            --accent-green: #00e676;
            --accent-red: #ff1744;
            --text-main: #f5f6f9;
            --text-muted: #8a99ad;
            --border-color: rgba(255, 255, 255, 0.08);
        }}

        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}

        body {{
            background-color: var(--bg-primary);
            color: var(--text-main);
            font-family: 'Outfit', sans-serif;
            padding: 2rem;
            min-height: 100vh;
        }}

        /* Tabs System styles */
        .tabs-header {{
            display: flex;
            gap: 0.5rem;
            margin-bottom: 1.25rem;
            border-bottom: 1px solid var(--border-color);
            padding-bottom: 0.5rem;
        }}

        .tab-btn {{
            background: none;
            border: none;
            color: var(--text-muted);
            font-family: inherit;
            font-size: 0.95rem;
            font-weight: 600;
            cursor: pointer;
            padding: 0.6rem 1.2rem;
            border-radius: 8px;
            transition: all 0.2s ease;
        }}

        .tab-btn:hover {{
            color: var(--text-main);
            background-color: rgba(255,255,255,0.05);
        }}

        .tab-btn.active {{
            color: #00f2fe;
            background: rgba(0, 242, 254, 0.1);
            border-bottom: 2px solid #00f2fe;
            border-bottom-left-radius: 0;
            border-bottom-right-radius: 0;
        }}

        .tab-content {{
            display: none;
        }}

        .tab-content.active {{
            display: block;
        }}

        /* PnL metrics layout */
        .pnl-metrics-grid {{
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 1.25rem;
            margin-top: 0.5rem;
        }}

        .pnl-metric-card {{
            background-color: var(--bg-tertiary);
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 1.25rem;
            text-align: center;
            display: flex;
            flex-direction: column;
            gap: 0.5rem;
        }}

        .pnl-metric-label {{
            font-size: 0.85rem;
            color: var(--text-muted);
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }}

        .pnl-metric-value {{
            font-size: 1.5rem;
            font-weight: 700;
        }}

        .val-positive {{
            color: var(--accent-green);
        }}

        .val-negative {{
            color: var(--accent-red);
        }}

        .val-neutral {{
            color: var(--text-main);
        }}

        header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 2rem;
            border-bottom: 1px solid var(--border-color);
            padding-bottom: 1.5rem;
        }}

        h1 {{
            font-size: 2rem;
            font-weight: 700;
            background: var(--accent-glow);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }}

        .last-updated {{
            color: var(--text-muted);
            font-size: 0.9rem;
        }}

        .grid-container {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 2rem;
            margin-bottom: 2rem;
        }}

        @media (max-width: 1024px) {{
            .grid-container {{
                grid-template-columns: 1fr;
            }}
        }}

        .dashboard-panel {{
            background-color: var(--bg-secondary);
            border: 1px solid var(--border-color);
            border-radius: 16px;
            padding: 1.5rem;
            box-shadow: 0 8px 32px 0 rgba(0, 0, 0, 0.2);
            backdrop-filter: blur(8px);
            transition: transform 0.2s ease;
        }}

        .dashboard-panel:hover {{
            transform: translateY(-2px);
        }}

        h2 {{
            font-size: 1.25rem;
            margin-bottom: 1.25rem;
            font-weight: 600;
            border-left: 4px solid #4facfe;
            padding-left: 0.75rem;
        }}

        /* Portfolio overview styles */
        .portfolio-summary {{
            display: flex;
            flex-direction: column;
            gap: 1rem;
        }}

        .portfolio-value-large {{
            font-size: 2.5rem;
            font-weight: 700;
            margin-top: 0.5rem;
        }}

        .holdings-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
            gap: 1rem;
            margin-top: 1rem;
        }}

        .holding-card {{
            background-color: var(--bg-tertiary);
            padding: 1rem;
            border-radius: 12px;
            border: 1px solid var(--border-color);
            display: flex;
            flex-direction: column;
            gap: 0.25rem;
        }}

        .holding-name {{
            font-weight: 600;
            font-size: 1rem;
            color: var(--text-muted);
        }}

        .holding-amount {{
            font-size: 1.5rem;
            font-weight: 700;
        }}

        .holding-val {{
            font-size: 0.9rem;
            color: var(--accent-green);
        }}

        /* Decisions panel styles */
        .decisions-list {{
            max-height: 400px;
            overflow-y: auto;
            display: flex;
            flex-direction: column;
            gap: 1rem;
        }}

        .decision-card {{
            background-color: var(--bg-tertiary);
            border-radius: 12px;
            border: 1px solid var(--border-color);
            padding: 1rem;
        }}

        .decision-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 0.5rem;
        }}

        .decision-time {{
            color: var(--text-muted);
            font-size: 0.85rem;
        }}

        /* Lessons & Triggers panel styles */
        .lesson-card {{
            background-color: var(--bg-tertiary);
            border-radius: 12px;
            border: 1px solid var(--border-color);
            padding: 1rem;
            margin-bottom: 0.75rem;
        }}

        .lesson-time {{
            color: var(--text-muted);
            font-size: 0.8rem;
            display: block;
            margin-bottom: 0.25rem;
        }}

        .lesson-content {{
            font-size: 0.95rem;
        }}

        .trigger-row {{
            background-color: var(--bg-tertiary);
            border-radius: 12px;
            border: 1px solid var(--border-color);
            padding: 1rem;
            margin-bottom: 0.75rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }}

        .trigger-meta {{
            display: flex;
            flex-direction: column;
            gap: 0.25rem;
        }}

        .trigger-cond {{
            color: var(--text-muted);
            font-size: 0.85rem;
        }}

        .badge {{
            padding: 0.25rem 0.6rem;
            border-radius: 6px;
            font-size: 0.75rem;
            font-weight: 700;
        }}

        .status-approved {{
            background-color: rgba(0, 230, 118, 0.15);
            color: var(--accent-green);
        }}

        .status-rejected {{
            background-color: rgba(255, 23, 68, 0.15);
            color: var(--accent-red);
        }}

        .side-buy {{
            background-color: rgba(0, 230, 118, 0.15);
            color: var(--accent-green);
        }}

        .side-sell {{
            background-color: rgba(255, 23, 68, 0.15);
            color: var(--accent-red);
        }}

        .badge-mode {{
            background-color: rgba(255, 255, 255, 0.08);
            color: var(--text-main);
        }}

        .decision-reject {{
            margin-top: 0.25rem;
            color: var(--accent-red);
            font-size: 0.9rem;
        }}

        .decision-cot {{
            margin-top: 0.75rem;
            font-size: 0.85rem;
            border-top: 1px solid var(--border-color);
            padding-top: 0.5rem;
        }}

        .decision-cot summary {{
            cursor: pointer;
            color: var(--text-muted);
        }}

        .decision-cot pre {{
            background-color: var(--bg-primary);
            padding: 0.75rem;
            border-radius: 8px;
            margin-top: 0.5rem;
            white-space: pre-wrap;
            overflow-x: auto;
            color: #d1d8e0;
        }}

        /* Table styles */
        .table-wrapper {{
            overflow-x: auto;
            margin-top: 1rem;
        }}

        table {{
            width: 100%;
            border-collapse: collapse;
            text-align: left;
        }}

        th, td {{
            padding: 1rem;
            border-bottom: 1px solid var(--border-color);
        }}

        th {{
            color: var(--text-muted);
            font-weight: 600;
            font-size: 0.9rem;
        }}

        td {{
            font-size: 0.95rem;
        }}

        .no-data {{
            color: var(--text-muted);
            text-align: center;
            font-style: italic;
            padding: 2rem 0;
        }}
    </style>
</head>
<body>
    <header>
        <h1 id="dashboard-title">Binance AI Bot Dashboard</h1>
        <span class="last-updated" id="dashboard-update-time">Last updated: {latest_time}</span>
    </header>

    <div class="grid-container">
        <!-- Portfolio Snapshots Panel -->
        <div class="dashboard-panel" id="panel-portfolio">
            <h2>Portfolio Overview</h2>
            <div class="portfolio-summary">
                <div class="tabs-header">
                    <button class="tab-btn active" onclick="switchTab(event, 'balance')">Balance Graph</button>
                    <button class="tab-btn" onclick="switchTab(event, 'pnl')">Profit & Loss Metrics</button>
                </div>
                
                <!-- Tab 1: Balance Graph -->
                <div id="tab-balance" class="tab-content active">
                    <div>
                        <span style="color: var(--text-muted);">Estimated Balance</span>
                        <div class="portfolio-value-large" id="total-portfolio-val">${latest_val:.2f} USDT</div>
                    </div>
                    <div class="holdings-grid">
                        {holdings_html}
                    </div>
                    <div style="margin-top: 1.5rem; height: 200px;">
                        <canvas id="portfolioChart"></canvas>
                    </div>
                </div>

                <!-- Tab 2: Profit & Loss Metrics -->
                <div id="tab-pnl" class="tab-content">
                    <div class="pnl-metrics-grid">
                        <div class="pnl-metric-card">
                            <span class="pnl-metric-label">Realized P&L</span>
                            <span class="pnl-metric-value {realized_pnl_class}">{realized_pnl:+.2f} USDT</span>
                        </div>
                        <div class="pnl-metric-card">
                            <span class="pnl-metric-label">Unrealized P&L</span>
                            <span class="pnl-metric-value {unrealized_pnl_class}">{unrealized_pnl:+.2f} USDT</span>
                        </div>
                        <div class="pnl-metric-card">
                            <span class="pnl-metric-label">Total Net Profit</span>
                            <span class="pnl-metric-value {total_pnl_class}">{total_pnl:+.2f} USDT</span>
                        </div>
                    </div>
                    <div style="margin-top: 1.5rem; padding: 1.25rem; background-color: var(--bg-tertiary); border-radius: 12px; border: 1px solid var(--border-color);">
                        <h3 style="font-size: 0.95rem; margin-bottom: 0.5rem; font-weight: 600; text-transform: uppercase; color: var(--text-muted);">Performance Summary</h3>
                        <p style="font-size: 0.95rem; color: var(--text-main); line-height: 1.6;">
                            The bot currently operates in paper trading mode. It has realized a net profit/loss of 
                            <strong class="{realized_pnl_class}">{realized_pnl:+.2f} USDT</strong> on closed positions, with open positions showing an unrealized float of 
                            <strong class="{unrealized_pnl_class}">{unrealized_pnl:+.2f} USDT</strong>. Total overall return stands at 
                            <strong class="{total_pnl_class}">{total_pnl:+.2f} USDT</strong>.
                        </p>
                    </div>
                </div>
            </div>
        </div>

        <!-- Decisions History Panel -->
        <div class="dashboard-panel" id="panel-decisions">
            <h2>Reasoning & Decisions Logs</h2>
            <div class="decisions-list">
                {decisions_rows}
            </div>
        </div>
    </div>

    <div class="grid-container">
        <!-- Lessons Panel -->
        <div class="dashboard-panel" id="panel-lessons">
            <h2>Lessons & Trade Outcomes (Self-Improvement)</h2>
            <div class="decisions-list" id="lessons-list-body">
                {lessons_html}
            </div>
        </div>

        <!-- Active & Proposed Triggers Panel -->
        <div class="dashboard-panel" id="panel-triggers">
            <h2>Sensing Triggers (Pending & Active)</h2>
            <div class="decisions-list" id="triggers-list-body">
                {triggers_html}
            </div>
        </div>
    </div>

    <!-- Trades Panel -->
    <div class="dashboard-panel" id="panel-trades" style="margin-bottom: 0;">
        <h2>Executed Trade History</h2>
        <div class="table-wrapper">
            <table>
                <thead>
                    <tr>
                        <th>Date (UTC)</th>
                        <th>Symbol</th>
                        <th>Side</th>
                        <th>Amount</th>
                        <th>Price</th>
                        <th>Total Cost</th>
                        <th>Exchange Fee</th>
                        <th>Mode</th>
                    </tr>
                </thead>
                <tbody id="trades-table-body">
                    {trades_rows}
                </tbody>
            </table>
        </div>
    </div>

    <script>
        const ctx = document.getElementById('portfolioChart').getContext('2d');
        const labels = {chart_labels};
        const data = {chart_values};
        
        new Chart(ctx, {{
            type: 'line',
            data: {{
                labels: labels,
                datasets: [{{
                    label: 'Portfolio Valuation (USDT)',
                    data: data,
                    borderColor: '#4facfe',
                    backgroundColor: 'rgba(79, 172, 254, 0.1)',
                    borderWidth: 2,
                    tension: 0.3,
                    fill: true
                }}]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                    legend: {{ display: false }}
                }},
                scales: {{
                    x: {{
                        grid: {{ display: false }},
                        ticks: {{ color: '#8a99ad' }}
                    }},
                    y: {{
                        grid: {{ color: 'rgba(255,255,255,0.05)' }},
                        ticks: {{ color: '#8a99ad' }}
                    }}
                }}
            }}
        }});

        function switchTab(event, tabId) {{
            const panel = event.currentTarget.closest('.portfolio-summary');
            panel.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
            panel.querySelectorAll('.tab-content').forEach(content => content.classList.remove('active'));
            
            event.currentTarget.classList.add('active');
            panel.querySelector('#tab-' + tabId).classList.add('active');
        }}
    </script>
</body>
</html>
"""
        dashboard_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dashboard.html")
        with open(dashboard_path, "w") as f:
            f.write(html_template)
            
        print(f"Successfully generated dynamic premium dashboard at: {dashboard_path}")
        
    finally:
        session.close()

if __name__ == "__main__":
    generate_dashboard()
