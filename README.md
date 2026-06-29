---
title: skyAlpha
emoji: 🌤️
colorFrom: blue
colorTo: indigo
sdk: gradio
sdk_version: 6.19.0
app_file: app.py
pinned: false
---

# skyAlpha — Multi-Agent Weather Prediction & Polymarket Trading System

An AI agent that analyzes weather forecasts and Polymarket prediction markets to make paper trades across 5 cities using:
- **LLM** (Mistral via OpenRouter) for market analysis
- **Open-Meteo** for live weather forecasts
- **Kelly Criterion** for position sizing + hedging
- **Gradio** dashboard for monitoring

---

## 🚀 Quick Setup (15 minutes)

### 1. Clone & create environment
```bash
git clone <your-repo-url>
cd weather_agent

python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Get API keys

| Service | URL | Free? |
|---|---|---|
| OpenRouter | https://openrouter.ai/keys | ✅ Free credits on signup |
| Apify | https://console.apify.com/account/integrations | ✅ Free tier |

### 4. Set up .env
```bash
cp .env.example .env
# Edit .env and paste your API keys
```

### 5. Initialize paper trading account
```bash
python main.py --init
```

---

## 🎯 Running the Agent

### Single run (test it works)
```bash
python main.py
```

### Launch Gradio dashboard
```bash
python main.py --ui
# Open http://localhost:7860 in your browser
```

### Continuous loop (every 30 min)
```bash
python main.py --loop
```

### Use Apify for weather data (instead of Open-Meteo)
```bash
python main.py --apify        # single run with Apify
python main.py --loop --apify # loop with Apify
```

---

## 📁 Project Structure

```
weather_agent/
├── agent/
│   └── hermes_agent.py     # LLM brain (OpenRouter/Mistral via Hermes-style prompting)
├── data/
│   ├── weather.py          # Apify + Open-Meteo weather fetchers
│   └── polymarket.py       # Polymarket market data via paper-trader CLI
├── trading/
│   ├── kelly.py            # Kelly Criterion sizing + hedging
│   └── paper_trader.py     # Order execution wrapper
├── ui/
│   └── dashboard.py        # Gradio UI (4 tabs)
├── results/                # Cycle results saved as JSON + agent.log
├── main.py                 # Orchestration loop
├── requirements.txt
├── .env.example
└── README.md
```

---

## 🧠 How It Works

```
Every cycle:

1. Fetch weather forecasts (Open-Meteo or Apify) for 5 cities
   New York, London, Miami, Tokyo, Los Angeles

2. Search Polymarket for active weather/temperature markets

3. LLM Agent (Mistral via OpenRouter) analyzes:
   - What does the forecast say about today's high?
   - What probability does the market imply?
   - Is there edge (difference > 3%)?

4. Kelly Criterion calculates:
   f* = (bp - q) / b   where p = model prob, b = payout odds
   We use 25% fractional Kelly, max 10% of bankroll per trade

5. Paper trade is placed via polymarket-paper-trader
   + automatic hedge (20% of position on opposite side)

6. Results saved to results/cycle_YYYYMMDD_HHMMSS.json
```

---

## 📊 Target Cities & Why

| City | Rationale |
|---|---|
| New York | Most liquid weather market on Polymarket |
| London | High activity, predictable maritime climate |
| Miami | Volatile in summer, high trading activity |
| Tokyo | Good local data (JMA), active market |
| Los Angeles | Low rainfall variance = predictable |

---

## 🔑 Key Files to Understand

- **`agent/hermes_agent.py`** — Where the LLM decision happens. Swap the model here.
- **`trading/kelly.py`** — All the math. `estimate_weather_probability()` is where forecasts → probabilities.
- **`data/weather.py`** — `TARGET_CITIES` dict controls which cities to monitor.
- **`ui/dashboard.py`** — Gradio UI with 4 tabs.

---

## 💡 Extending This

### Add more cities
Edit `TARGET_CITIES` in `data/weather.py` — just add lat/lon/apify name.

### Better probability model
Replace `estimate_weather_probability()` in `trading/kelly.py` with:
- Historical ensemble model (like PolyWeather's DEB approach)
- EMOS/CRPS calibration
- Numerical weather prediction model output

### Add Telegram alerts
See PolyWeather repo's `bot_listener.py` for a complete example.

### Add real trading (not paper)
Replace `pm-trader` calls in `trading/paper_trader.py` with Polymarket's CLOB API.
Requires a wallet and USDC.

---

## 📈 Statistical Results

After running, find results in:
- `results/agent.log` — full debug log
- `results/cycle_*.json` — per-cycle trade details
- Gradio dashboard → Trade History tab

Run `pm-trader stats` in terminal for live P&L metrics.
