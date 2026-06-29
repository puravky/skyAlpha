from dataclasses import dataclass
from loguru import logger


KELLY_FRACTION = 0.25      # 25% Kelly — conservative
MAX_POSITION_PCT = 0.10    # Never bet more than 10% of bankroll per trade
MIN_EDGE_THRESHOLD = 0.03  # Need at least 3% edge to trade
MIN_BET = 10.0             # Minimum bet size in USD


@dataclass
class TradeDecision:
    should_trade:   bool
    side:           str        # "yes" or "no"
    amount_usd:     float
    edge_pct:       float      # model prob - market prob
    model_prob:     float      # our weather-derived probability
    market_prob:    float      # market-implied probability (= yes_price)
    kelly_fraction: float
    reasoning:      str


def kelly_size(
    model_prob: float,
    yes_price: float,
    bankroll: float,
) -> TradeDecision:
    """
    Calculate Kelly position size and whether to trade.

    yes_price: market-implied probability of YES (e.g. 0.60)
    model_prob: our estimated probability of YES (e.g. 0.75)
    bankroll: current cash balance in USD
    """
    market_prob = yes_price

    # Determine which side has edge
    if model_prob > market_prob:
        side = "yes"
        p = model_prob
        q = 1 - p
        # b = net odds on YES: if YES resolves, you get $1/yes_price per share
        b = (1.0 / yes_price) - 1
        edge = model_prob - market_prob
    else:
        side = "no"
        no_price = 1 - yes_price
        p = 1 - model_prob       # prob of NO
        q = 1 - p
        b = (1.0 / no_price) - 1
        edge = market_prob - model_prob

    # Not enough edge
    if edge < MIN_EDGE_THRESHOLD:
        return TradeDecision(
            should_trade=False, side=side, amount_usd=0.0,
            edge_pct=edge, model_prob=model_prob, market_prob=market_prob,
            kelly_fraction=0.0,
            reasoning=f"Edge {edge:.1%} below threshold {MIN_EDGE_THRESHOLD:.1%} — skip"
        )

    # Kelly formula
    if b <= 0:
        return TradeDecision(
            should_trade=False, side=side, amount_usd=0.0,
            edge_pct=edge, model_prob=model_prob, market_prob=market_prob,
            kelly_fraction=0.0,
            reasoning="Invalid odds (b <= 0) — skip"
        )

    raw_kelly = (b * p - q) / b
    fractional_kelly = raw_kelly * KELLY_FRACTION

    # Cap position size
    capped_fraction = min(fractional_kelly, MAX_POSITION_PCT)
    amount = max(bankroll * capped_fraction, MIN_BET)
    amount = min(amount, bankroll * MAX_POSITION_PCT)  # hard cap

    reasoning = (
        f"Model={model_prob:.1%} vs Market={market_prob:.1%} | "
        f"Edge={edge:.1%} | Kelly={raw_kelly:.3f} → "
        f"Fractional({KELLY_FRACTION}x)={fractional_kelly:.3f} → "
        f"Bet ${amount:.2f} on {side.upper()}"
    )

    return TradeDecision(
        should_trade=True,
        side=side,
        amount_usd=round(amount, 2),
        edge_pct=round(edge, 4),
        model_prob=model_prob,
        market_prob=market_prob,
        kelly_fraction=round(capped_fraction, 4),
        reasoning=reasoning,
    )


def hedge_position(
    current_side: str,
    current_amount: float,
    hedge_fraction: float = 0.20,
) -> dict:
    """
    Calculate a hedge: bet a fraction on the opposite side to limit downside.
    Returns hedge order dict.
    """
    opposite = "no" if current_side == "yes" else "yes"
    hedge_amount = round(current_amount * hedge_fraction, 2)
    return {
        "side":   opposite,
        "amount": hedge_amount,
        "reason": f"Hedge {hedge_fraction:.0%} of {current_side} position",
    }
