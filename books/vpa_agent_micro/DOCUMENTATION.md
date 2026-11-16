# 🏛️ SAXON AI - Full Documentation

Welcome to the full technical documentation for **SAXON AI**. This document provides an in-depth look at how the agent thinks, analyzes, and executes trades using Anna Coulling's Volume Price Analysis.

---

## 🏗️ System Architecture

The agent is designed as a multi-module system that separates **Intelligence**, **Execution**, and **Monitoring**.

### 🔄 Data Flow Diagram

```mermaid
graph TD
    A[MT5 Charts] -->|Screenshot| B(Data Loader)
    B -->|Base64 Images| C{VPA Brain}
    D[RSS Feed/ForexFactory] -->|Context| C
    E[Market Data] -->|Last 15 Candles| C
    C -->|routed call| R{AI Router}
    R -->|vision| V[Gemini &rarr; Bedrock]
    R -->|text| T[OpenRouter &rarr; Bedrock]
    R -->|AI Analysis| F[Analyst Report]
    F -->|EXIT/BUY/SELL| G(Trade Executor)
    G -->|MT5 Orders| H[MetaTrader 5]
    I[Agent Daemon] -->|Rich UI + Web| J((Dashboard / AI ENGINE tab))
```

### Module Breakdown

- **`main_agent.py`**: The orchestrator. It manages the loop, dashboard, and mode switching.
- **`vpa_brain.py`**: The "Thinking" core. Runs a 2-stage pipeline (chart vision extraction → trade reasoning) via the AI router.
- **`ai_client.py`**: The multi-provider AI router — routes each call to Gemini / OpenRouter / AWS Bedrock and fails over automatically.
- **`performance_logger.py`**: Per-provider token & USD cost accounting (free lanes = $0).
- **`news_agent.py`**: The financial intelligence scraper. It finds the "Why" behind the "What."
- **`trade_executor.py`**: The bridge to MT5. It handles order placement and trade closure.
- **`data_loader.py`**: Automates chart acquisition and numeric data fetching.

### 🧠 The AI Router (`ai_client.py`)

Every model call goes through a **parallel-split, multi-provider router** with independent per-lane daily quotas and automatic failover:

| Lane | Primary (free) | Paid fallback (AWS Bedrock) | Used for |
| :--- | :--- | :--- | :--- |
| **Vision** | Gemini 2.5 Flash (20 req/day, resets 00:00 UTC) | Nova Lite (OCR), Claude Haiku (chart vision) | Bloomberg OCR, chart extraction |
| **Text** | OpenRouter Nemotron (free) | Claude Sonnet / Llama Maverick | VPA synthesis, trade evaluation |

- **Failover is per-lane**: exhausting Gemini does not affect OpenRouter, and vice versa. Three operational states — Full-Free → Hybrid → Full-Paid — are shown live on the dashboard's **AI ENGINE** tab.
- **Cost**: free lanes bill **$0**; only AWS Bedrock draws real credits, and only when a free lane is exhausted. Per-provider token/USD accounting lives in `performance_logger.py`.
- **Shared runtime state**: `quota_state.json` (lane exhaustion, visible cross-process to the dashboard) and `model_trace.json` (rolling snippets of what each model saw/said, powering the "Model Brain Stream"). Both are gitignored.

---

## 🧠 Core Methodology

### 1. Volume Price Analysis (VPA)

The agent operates based on **Wyckoff's Three Laws**:

1. **Supply & Demand**: Looking for climax patterns where one side exhausts.
2. **Cause & Effect**: A long consolidation (cause) leads to a proportional breakout (effect).
3. **Effort vs Result**: Volume (Effort) must match the Price Spread (Result).
   - *Anomaly*: Wide Spread + Low Volume = Trap Move.
   - *Anomaly*: Narrow Spread + High Volume = Churning/Weakness.

### 2. Multi-Timeframe System

The agent analyzes Gold (XAUUSD) across three timeframes simultaneously:

- **H4 (Background)**: Determines the broad structural phase.
- **H1 (Foreground)**: Identifies intermediate trends and roadblocks.
- **M30 (Entry)**: Pinpoints the exact candle pattern for execution.

### 3. DXY Correlation

Gold is inversely correlated with the US Dollar. The agent monitors the **DXY M30** chart to confirm every move.

---

## 🏹 Operation Modes

### Hunter Mode (Searching)

Triggered when no trades are open. Scans for high-probability setups with **AXON Pro Context** (Methodology Section 17 Protocol).

### Manager Mode (Active)

Triggered once a trade is live. Uses the **Patience Doctrine** to differentiate between a **Shakeout** (Low volume noise) and a **Reversal** (High volume danger).

---

## ⚙️ Configuration & Security

### Environment Variables (`.env`)

- `GOOGLE_API_KEY`: Gemini API key (vision lane, free tier).
- `OPENROUTER_API_KEY`: OpenRouter key (text lane, free models).
- `AWS_BEDROCK_REGION`: Region for the paid Bedrock reserve (e.g. `us-east-1`); AWS credentials come from the AWS CLI (`~/.aws/credentials`).
- `TRADE_SYMBOL`: The symbol used by your broker (e.g., XAUUSDm).
- `TRADE_LOT`: Position size (defaults to 0.01).

### Running the System

Use the **PowerShell Runners** for process management:

| Command | Description |
| :--- | :--- |
| `.\start_agent.ps1` | Starts the agent with a visible dashboard. |
| `.\start_agent.ps1 -Background` | Launches the agent in a hidden window (daemon). |
| `.\stop_agent.ps1` | Safely kills the background process using `agent.pid`. |

---

## 📜 Logging & Troubleshooting

### `agent.log`

Every decision includes a full **Analyst Report** explaining the logic behind the "HOLD" or "EXIT" decision.

### Diagnostics

If the system fails to start, run:

```powershell
python diagnostic.py
```

---

## ⚠️ Safety Information

- **Always run in DEMO** first.
- The AI can make mistakes based on chart visual artifacts; verify the **Analyst Report** in the logs.
- Market Makers often create fake volume spikes; the agent is designed to detect these but no system is 100% accurate.

---
*Developed for professional Volume Price Analysis by SAXON AI.*
