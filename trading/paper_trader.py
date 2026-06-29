import subprocess
import json
import os
from datetime import datetime, timezone
from loguru import logger
from trading.kelly import TradeDecision, hedge_position


def _run(args: list[str]) -> dict | list | None:
    account  = os.getenv("PM_TRADER_ACCOUNT", "weather_agent")
    data_dir = os.getenv("PM_TRADER_DATA_DIR", "./results/paper_trades")
    cmd = ["pm-trader", "--account", account, "--data-dir", data_dir, *args]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            logger.warning(f"pm-trader stderr: {r.stderr.strip()}")
        if r.stdout.strip():
            try:
                return json.loads(r.stdout)
            except json.JSONDecodeError:
                return {"raw": r.stdout.strip()}
        return None
    except FileNotFoundError:
        logger.warning("pm-trader not found (expected in HF Spaces / demo mode)")
        return None
    except Exception as e:
        logger.error(f"pm-trader execution failed: {e}")
        return None


def place_order(
    market_slug: str,
    decision: TradeDecision,
    apply_hedge: bool = True,
) -> dict:
    """
    Execute a paper trade based on a TradeDecision.
    Optionally places a hedge order on the opposite side.
    Returns result dict with order details.
    """
    if not decision.should_trade:
        logger.info(f"Skipping {market_slug}: {decision.reasoning}")
        return {"status": "skipped", "reason": decision.reasoning}

    logger.info(
        f"Placing {decision.side.upper()} order on [{market_slug}] "
        f"for ${decision.amount_usd:.2f} | {decision.reasoning}"
    )

    # Main order
    result = _run([
        "buy",
        market_slug,
        decision.side,
        str(decision.amount_usd),
    ])

    trade_record = {
        "timestamp":    datetime.now(timezone.utc).isoformat(),
        "market_slug":  market_slug,
        "side":         decision.side,
        "amount_usd":   decision.amount_usd,
        "edge_pct":     decision.edge_pct,
        "model_prob":   decision.model_prob,
        "market_prob":  decision.market_prob,
        "kelly_frac":   decision.kelly_fraction,
        "reasoning":    decision.reasoning,
        "pm_result":    result,
        "hedge":        None,
    }

    # Hedge order
    if apply_hedge and result:
        hedge = hedge_position(decision.side, decision.amount_usd)
        logger.info(f"  ↳ Hedge: {hedge['reason']} — ${hedge['amount']}")
        hedge_result = _run([
            "buy",
            market_slug,
            hedge["side"],
            str(hedge["amount"]),
        ])
        trade_record["hedge"] = {**hedge, "pm_result": hedge_result}

    return trade_record


def get_balance() -> float:
    """Return current paper cash balance."""
    result = _run(["balance"])
    if result and isinstance(result, dict) and result.get("ok"):
        data = result.get("data", {})
        return float(data.get("cash", data.get("balance", 0)))
    return 0.0


def get_portfolio_summary() -> dict:
    """Return portfolio as a dict with 'positions' key."""
    result = _run(["portfolio"])
    if result and isinstance(result, dict) and result.get("ok"):
        data = result.get("data", [])
        return {"positions": data} if isinstance(data, list) else data
    return {"positions": []}


def get_stats_summary() -> dict:
    """Return P&L stats."""
    result = _run(["stats"])
    if result and isinstance(result, dict) and result.get("ok"):
        return result.get("data", {})
    return {}


def export_trades(fmt: str = "json") -> str | None:
    """Export trade history as JSON or CSV string."""
    result = _run(["export", "trades", "--format", fmt])
    if result:
        return json.dumps(result, indent=2) if isinstance(result, (dict, list)) else str(result)
    return None
