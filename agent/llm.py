import os
import re
import json
from openai import OpenAI
from loguru import logger
from dotenv import load_dotenv

load_dotenv()

MODEL = os.getenv("MODEL", "meta-llama/llama-3.3-70b-instruct:free")

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=os.getenv("OPENROUTER_API_KEY"),
    default_headers={
        "HTTP-Referer": "https://github.com/weather-agent",
        "X-Title":      "Weather Prediction Agent",
    },
)

SYSTEM_PROMPT = """You are a quantitative weather trading agent operating on Polymarket.
Your job is to analyze weather forecast data and Polymarket prediction market odds, then
decide whether to trade — and on which side — using the Kelly Criterion for position sizing.

You will receive:
1. Current weather forecasts (temperature highs/lows, conditions) for 5 cities
2. Active Polymarket weather markets with YES/NO prices
3. Current portfolio balance and open positions

Your task:
- For each relevant weather market, compare the forecast-implied probability to the market price
- If there is meaningful edge (>3%), recommend a trade
- Provide clear reasoning based on meteorological data vs. market pricing
- Keep risk management in mind — never overbet

Respond ONLY in JSON with this structure:
{
  "analysis": "brief market analysis string",
  "trades": [
    {
      "market_slug": "slug-here",
      "market_title": "full title",
      "action": "buy_yes" | "buy_no" | "skip",
      "city": "city name",
      "model_prob": 0.XX,
      "market_prob": 0.XX,
      "edge": 0.XX,
      "reasoning": "why you're making this call"
    }
  ],
  "risk_summary": "overall risk comment"
}
"""


def _extract_json(raw: str) -> dict | None:
    """Robust JSON extraction from LLM output with multiple fallbacks."""
    if not raw or not raw.strip():
        return None

    # Stripped of markdown fences if present
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    # Strategy 1: direct parse
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Strategy 2: find outermost { ... } and try that
    brace_start = cleaned.find("{")
    brace_end = cleaned.rfind("}")
    if brace_start != -1 and brace_end != -1 and brace_end > brace_start:
        candidate = cleaned[brace_start:brace_end + 1]
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass

        # Strategy 3: try to fix truncated JSON
        try:
            fixed = candidate.rstrip(",")
            fixed = fixed.rstrip(" \t\n\r")
            # Add missing closing braces
            open_braces = fixed.count("{")
            close_braces = fixed.count("}")
            if open_braces > close_braces:
                fixed += "}" * (open_braces - close_braces)
            # Add missing closing brackets
            open_brackets = fixed.count("[")
            close_brackets = fixed.count("]")
            if open_brackets > close_brackets:
                fixed += "]" * (open_brackets - close_brackets)
            # Ensure proper termination of string values
            fixed = re.sub(r',\s*("?\w+"?\s*:\s*"[^"]*)$', r'\1"', fixed)
            return json.loads(fixed)
        except (json.JSONDecodeError, ValueError):
            pass

    return None


def run_agent_analysis(
    weather_summary: str,
    markets_summary: str,
    portfolio_summary: str,
    balance: float,
) -> dict:
    """
    Ask the LLM agent to analyze current data and output trade decisions.
    Returns parsed JSON dict with trade recommendations.
    """
    user_message = f"""
=== CURRENT BALANCE: ${balance:,.2f} ===

{weather_summary}

{markets_summary}

{portfolio_summary}

Based on this data, analyze each weather market and provide trade recommendations.
Remember: you need at least 3% edge to place a trade.
Respond ONLY with valid JSON matching the specified schema.
"""

    logger.info(f"Calling {MODEL} for market analysis...")

    response = None
    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user",   "content": user_message},
            ],
            temperature=0.1,
            max_tokens=4000,
            response_format={"type": "json_object"},
        )

        raw = response.choices[0].message.content
        logger.debug(f"Agent raw response length: {len(raw)} chars")

        result = _extract_json(raw)
        if result:
            logger.success(
                f"Agent analysis complete: {len(result.get('trades', []))} trade signals"
            )
            return result

        logger.error(f"Failed to extract JSON from agent response ({len(raw)} chars)")
        logger.debug(f"Raw response preview:\n{raw[:1000]}")
        logger.debug(f"Raw response tail:\n{raw[-500:]}")
        return {"analysis": "Parse error", "trades": [], "risk_summary": "Error"}

    except (AttributeError, IndexError, TypeError) as e:
        logger.error(f"Agent response malformed: {e}")
        if response:
            logger.debug(f"Partial response: {response}")
        return {"analysis": "LLM response error", "trades": [], "risk_summary": "Error"}
    except Exception as e:
        logger.error(f"Agent call failed: {e}")
        return {"analysis": f"Error: {e}", "trades": [], "risk_summary": "Error"}


def run_agent_chat(user_message: str, history: list[dict] | None = None) -> str:
    """
    Interactive chat mode for the Gradio UI.
    Allows user to ask questions about the agent's reasoning.
    """
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    if history:
        for h in history:
            messages.append({"role": "user",      "content": h["user"]})
            messages.append({"role": "assistant",  "content": h["bot"]})

    messages.append({"role": "user", "content": user_message})

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            temperature=0.3,
            max_tokens=800,
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"Agent error: {e}"
