import json
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import gradio as gr
import pandas as pd
from datetime import datetime, timezone
from pathlib import Path
from loguru import logger

from data.weather import fetch_weather_openmeteo, summarize_weather
from data.polymarket import search_weather_markets, summarize_markets, is_demo_mode
from trading.paper_trader import get_balance, get_portfolio_summary, get_stats_summary


RESULTS_DIR = Path("./results")

SKYALPHA_BLUE = "#1a73e8"


def load_latest_cycle() -> dict:
    files = sorted(RESULTS_DIR.glob("cycle_*.json"), reverse=True)
    if not files:
        return {}
    with open(files[0]) as f:
        return json.load(f)


def color_pnl(val):
    if isinstance(val, str) and val.startswith("$"):
        try:
            num = float(val.replace("$", "").replace(",", ""))
            if num > 0:
                return "color: #1b8c3a; font-weight: bold;"
            elif num < 0:
                return "color: #d32f2f; font-weight: bold;"
        except ValueError:
            pass
    return ""


CARD_STYLE = {
    "border": "1px solid #e0e0e0",
    "border-radius": "10px",
    "padding": "14px 20px",
    "background": "#ffffff",
    "box-shadow": "0 1px 3px rgba(0,0,0,0.08)",
}


def metric_card(label: str, value: str, color: str = "#ffffff") -> str:
    return (
        f"<div style='{'; '.join(f'{k}:{v}' for k,v in CARD_STYLE.items())} "
        f"border-left: 4px solid {color}; flex:1; min-width:120px; text-align:center;'>"
        f"<div style='font-size:11px; color:#666; text-transform:uppercase; letter-spacing:0.5px;'>{label}</div>"
        f"<div style='font-size:22px; font-weight:700; color:#1a1a1a; margin-top:4px;'>{value}</div>"
        f"</div>"
    )


def ensure_account():
    from data.polymarket import init_account
    bal = float(os.getenv("STARTING_BALANCE", "10000"))
    init_account(balance=bal)


def refresh_dashboard():
    weather_df = pd.DataFrame(columns=["City", "High", "Low", "Conditions"])
    markets_df = pd.DataFrame(columns=["Market", "YES Price", "Volume"])
    market_count = 0

    try:
        weather = fetch_weather_openmeteo()
        rows = []
        for city, records in weather.items():
            if not records:
                continue
            today = records[0]
            high = today.get("high_f", "?")
            low = today.get("low_f", "?")
            cond = today.get("weathercode", today.get("forecast", "N/A"))
            rows.append({
                "City": city,
                "High": f"{high}°F" if high != "?" else "—",
                "Low": f"{low}°F" if low != "?" else "—",
                "Conditions": cond,
            })
        weather_df = pd.DataFrame(rows)
    except Exception as e:
        weather_df = pd.DataFrame({"Error": [str(e)]})

    try:
        markets = search_weather_markets()
        market_count = len(markets)
        mrows = []
        for m in markets:
            title = m.get("title") or m.get("question") or m.get("slug", "?")
            yes = m.get("yes_price")
            yes_str = f"{float(yes):.3f}" if yes is not None else "?"
            vol = m.get("volume") or m.get("volume24hr") or 0
            mrows.append({"Market": title[:60], "YES Price": yes_str, "Volume": f"${float(vol):,.0f}"})
        markets_df = pd.DataFrame(mrows)
    except Exception as e:
        markets_df = pd.DataFrame({"Error": [str(e)]})

    demo_banner = ""
    if is_demo_mode():
        demo_banner = (
            "<div style='background:#fff3cd; border:1px solid #ffc107; border-radius:8px; padding:10px 16px; "
            "margin-bottom:12px; color:#856404; font-size:13px;'>"
            "⚠️ - Polymarket API unreachable. Using simulated market data. "
            "No real trades will be executed.</div>"
        )

    balance = get_balance()
    if balance == 0.0 and is_demo_mode():
        balance = float(os.getenv("STARTING_BALANCE", "10000"))
    stats = get_stats_summary() or {}
    latest = load_latest_cycle()

    win_rate = stats.get("win_rate", "N/A")
    if isinstance(win_rate, (int, float)):
        win_rate = f"{win_rate:.1%}"
    roi = stats.get("roi_pct", stats.get("roi", "N/A"))
    if isinstance(roi, (int, float)):
        roi = f"{roi:.1%}"

    metrics = (
        demo_banner
        + "<div style='display:flex; gap:12px; flex-wrap:wrap; margin:4px 0 16px 0;'>"
        + metric_card("Balance", f"${balance:,.0f}", "#1b8c3a")
        + metric_card("Markets", str(market_count), SKYALPHA_BLUE)
        + metric_card("Win Rate", win_rate, "#e67e22")
        + metric_card("ROI", roi, "#8e44ad")
        + metric_card("Trades", str(stats.get('total_trades', 0)), "#c0392b")
        + "</div>"
        + f"<div style='font-size:11px; color:#999; text-align:right; margin-bottom:8px;'>"
        f"Updated {datetime.now(timezone.utc).strftime('%H:%M:%S UTC')}</div>"
    )

    last_text = "No cycles run yet"
    if latest:
        ts = latest.get("timestamp", "")[:19] if latest.get("timestamp") else "—"
        anal = latest.get("agent_analysis", "—")
        risk = latest.get("risk_summary", "—")
        execd = latest.get("trades_executed", 0)
        last_text = f"**{ts}** — {execd} trades executed\n\n**Analysis:** {anal}\n\n**Risk:** {risk}"

    return metrics, weather_df, markets_df, last_text


def run_agent_cycle_ui(demo_mode: bool = False):
    try:
        ensure_account()
        from main import run_cycle
        result = run_cycle(use_apify=False, demo_mode=demo_mode)

        trades = result.get("trade_results", [])
        trades_df = pd.DataFrame(columns=["Market", "Side", "Amount", "Edge", "Reasoning"])
        trows = []
        for t in trades:
            signal = t.get("signal", {})
            decision = t.get("decision", {})
            if decision.get("should_trade"):
                trows.append({
                    "Market": signal.get("market_slug", "?"),
                    "Side": decision.get("side", "?").upper(),
                    "Amount": f"${decision.get('amount_usd', 0):.2f}",
                    "Edge": f"{decision.get('edge_pct', 0):.1%}",
                    "Reasoning": (decision.get("reasoning") or "—")[:80],
                })
        if trows:
            trades_df = pd.DataFrame(trows)

        execd = result.get("trades_executed", 0)
        signals = result.get("trades_signals", 0)
        bal_before = result.get("balance_before", 0)
        bal_after = result.get("balance_after", 0)
        pnl = bal_after - bal_before
        pnl_color = "#1b8c3a" if pnl >= 0 else "#d32f2f"
        pnl_str = f"+${pnl:,.2f}" if pnl >= 0 else f"-${abs(pnl):,.2f}"

        summary = (
            "<div style='display:flex; gap:12px; flex-wrap:wrap;'>"
            + metric_card("Executed", str(execd), SKYALPHA_BLUE)
            + metric_card("Signals", str(signals), "#e67e22")
            + metric_card("Balance", f"${bal_after:,.0f}", "#1b8c3a")
            + f"<div style='{' '.join(f'{k}:{v}' for k,v in CARD_STYLE.items())} border-left: 4px solid {pnl_color}; flex:1; min-width:120px; text-align:center;'>"
              f"<div style='font-size:11px; color:#666; text-transform:uppercase; letter-spacing:0.5px;'>P&L</div>"
              f"<div style='font-size:22px; font-weight:700; color:{pnl_color}; margin-top:4px;'>{pnl_str}</div></div>"
            + "</div>"
            + f"<div style='margin-top:12px; color:#444;'><b>Analysis:</b> {result.get('agent_analysis', 'N/A')}</div>"
            + f"<div style='margin-top:4px; color:#444;'><b>Risk:</b> {result.get('risk_summary', 'N/A')}</div>"
        )
        return summary, trades_df
    except Exception as e:
        logger.error(f"UI cycle error: {e}")
        return f"<div style='color:#d32f2f;'>Error: {e}</div>", pd.DataFrame()


def refresh_portfolio():
    portfolio = get_portfolio_summary()
    stats = get_stats_summary() or {}
    balance = get_balance()
    if balance == 0.0 and is_demo_mode():
        balance = float(os.getenv("STARTING_BALANCE", "10000"))

    win_rate = stats.get("win_rate", "N/A")
    if isinstance(win_rate, (int, float)):
        win_rate = f"{win_rate:.1%}"
    roi = stats.get("roi_pct", stats.get("roi", "N/A"))
    if isinstance(roi, (int, float)):
        roi = f"{roi:.1%}"
    profit = stats.get("total_profit", stats.get("pnl", "N/A"))
    if isinstance(profit, (int, float)):
        profit = f"${profit:,.2f}"

    stats_html = (
        "<div style='display:flex; gap:12px; flex-wrap:wrap; margin-bottom:16px;'>"
        + metric_card("Cash", f"${balance:,.0f}", "#1b8c3a")
        + metric_card("ROI", roi, "#8e44ad")
        + metric_card("Win Rate", win_rate, "#e67e22")
        + metric_card("Total P&L", profit, "#c0392b")
        + metric_card("Drawdown", str(stats.get('max_drawdown', 'N/A')), "#e74c3c")
        + "</div>"
    )

    positions = portfolio.get("positions", []) if isinstance(portfolio, dict) else []
    if not positions:
        return stats_html, pd.DataFrame(columns=["Market", "Side", "Shares", "Avg Price", "Value", "P&L"])

    rows = []
    for p in positions:
        pnl_val = p.get("pnl", 0)
        rows.append({
            "Market": p.get("market_slug", "?"),
            "Side": p.get("outcome", "?").upper(),
            "Shares": p.get("shares", 0),
            "Avg Price": f"${p.get('avg_price', 0):.3f}",
            "Value": f"${p.get('current_value', 0):.2f}",
            "P&L": f"${pnl_val:+.2f}" if isinstance(pnl_val, (int, float)) else "—",
        })

    df = pd.DataFrame(rows)
    styled = df.style.map(color_pnl, subset=["P&L"])
    return stats_html, styled


def refresh_history():
    files = sorted(RESULTS_DIR.glob("cycle_*.json"), reverse=True)[:20]
    rows = []

    for f in files:
        with open(f) as fh:
            cycle = json.load(fh)
        for t in cycle.get("trade_results", []):
            signal = t.get("signal", {})
            decision = t.get("decision", {})
            if decision.get("should_trade"):
                pnl = decision.get("pnl", 0)
                rows.append({
                    "Time": cycle.get("timestamp", "")[:19],
                    "Market": signal.get("market_slug", "?"),
                    "Side": decision.get("side", "?").upper(),
                    "Amount": f"${decision.get('amount_usd', 0):.2f}",
                    "Edge": f"{decision.get('edge_pct', 0):.1%}",
                    "Model P": f"{signal.get('model_prob', 0):.2f}",
                    "Market P": f"{signal.get('market_prob', 0):.2f}",
                    "P&L": f"${pnl:+.2f}" if isinstance(pnl, (int, float)) else "—",
                })

    if not rows:
        return pd.DataFrame(columns=["Time", "Market", "Side", "Amount", "Edge", "Model P", "Market P", "P&L"])

    df = pd.DataFrame(rows)
    styled = df.style.map(color_pnl, subset=["P&L"])
    return styled


def launch_ui():
    with gr.Blocks(title="skyAlpha") as demo:

        with gr.Row(equal_height=False):

            with gr.Column(scale=1):
                gr.HTML(
                    f"""
                    <div style='margin:0; padding:0;'>
                        <span style='font-size:26px; font-weight:700; color:{SKYALPHA_BLUE};'>skyAlpha</span>
                        <span style='font-size:13px; color:#777; margin-left:12px;'>Multi-Agent Weather Prediction & Polymarket Trading System</span>
                    </div>
                    """
                )

        with gr.Tabs():
            with gr.Tab("📊 Dashboard"):
                metrics_display = gr.HTML(label="Account Metrics")

                with gr.Row(equal_height=True):
                    weather_table = gr.DataFrame(
                        label="🌡️ Weather Forecasts",
                        headers=["City", "High", "Low", "Conditions"],
                        wrap=True,
                    )
                    markets_table = gr.DataFrame(
                        label="🏪 Weather Markets",
                        headers=["Market", "YES Price", "Volume"],
                        wrap=True,
                    )

                with gr.Accordion("📋 Last Agent Run", open=True):
                    last_run_box = gr.Markdown("No cycles run yet")

                with gr.Row():
                    refresh_btn = gr.Button("🔄 Refresh", variant="secondary", scale=1, elem_classes="gr-button-secondary")
                    run_btn = gr.Button("▶ Run Agent Cycle", variant="primary", scale=2)
                demo_checkbox = gr.Checkbox(label="🧪 Demo Mode (inject fake market if none exist)", value=False)

                with gr.Accordion("📈 Cycle Results", open=False):
                    cycle_metrics = gr.HTML("Run a cycle to see results")
                    cycle_trades = gr.DataFrame(label="Trades Executed", headers=["Market", "Side", "Amount", "Edge", "Reasoning"])

                refresh_btn.click(
                    fn=refresh_dashboard,
                    outputs=[metrics_display, weather_table, markets_table, last_run_box],
                )
                run_btn.click(
                    fn=run_agent_cycle_ui,
                    inputs=[demo_checkbox],
                    outputs=[cycle_metrics, cycle_trades],
                )
                demo.load(
                    fn=refresh_dashboard,
                    outputs=[metrics_display, weather_table, markets_table, last_run_box],
                )

            with gr.Tab("💼 Portfolio"):
                portfolio_stats = gr.HTML(label="Account Stats")
                with gr.Row():
                    portfolio_refresh_btn = gr.Button("🔄 Refresh Portfolio", variant="secondary", elem_classes="gr-button-secondary")
                portfolio_table = gr.DataFrame(label="Open Positions")

                portfolio_refresh_btn.click(
                    fn=refresh_portfolio,
                    outputs=[portfolio_stats, portfolio_table],
                )
                demo.load(
                    fn=refresh_portfolio,
                    outputs=[portfolio_stats, portfolio_table],
                )

            with gr.Tab("📜 Trade History"):
                with gr.Row():
                    history_refresh_btn = gr.Button("🔄 Refresh History", variant="secondary", elem_classes="gr-button-secondary")
                history_table = gr.DataFrame(label="Past Trades")

                history_refresh_btn.click(
                    fn=refresh_history,
                    outputs=[history_table],
                )
                demo.load(fn=refresh_history, outputs=[history_table])

    import socket
    def find_free_port(start=7860, max_tries=10):
        for port in range(start, start + max_tries):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                if s.connect_ex(("127.0.0.1", port)) != 0:
                    return port
        return start + max_tries - 1

    free_port = find_free_port()
    from gradio import themes
    custom_theme = themes.Soft(
        primary_hue="blue",
        neutral_hue="slate",
        font=themes.GoogleFont("Inter"),
    )

    demo.queue(default_concurrency_limit=5)
    demo.launch(
        server_name="0.0.0.0",
        server_port=free_port,
        share=False,
        theme=custom_theme,
    )


if __name__ == "__main__":
    launch_ui()
