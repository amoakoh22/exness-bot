# 🏛️ SAXON AI (Gold Analytics)

An autonomous trading system powered by **Anna Coulling's Volume Price Analysis (VPA)** and a **multi-provider AI router** (Gemini Vision · OpenRouter · AWS Bedrock) with automatic failover.

> [!TIP]
> **View the [Full Documentation](file:///c:/Users/KOJO/Desktop/VPA_Agent/DOCUMENTATION.md)** for architecture diagrams and methodology details.

This agent specializes in the Gold market (XAUUSD), utilizing a sophisticated multi-agent architecture to analyze charts, correlate market sentiment with the US Dollar Index (DXY), and execute trades with structural precision.

## 🧠 Core Methodology: The Anna Coulling VPA

The system is built upon the 72KB knowledge base in `VPASkills.md`, which replicates the professional market maker analysis:

- **Wyckoff's Three Laws**: Supply/Demand, Cause/Effect, and Effort/Result.
- **Three-Chart System**: Synchronized analysis across H4 (Background), H1 (Foreground), and M30 (Entry).
- **Anomaly Detection**: Identifying "Trap Up Moves" and "Shakeouts" using spread/volume disharmony.
- **Patience Doctrine**: Holding through noise unless a valid reversal (Scenario B) is confirmed on high volume.

## 🏗️ System Architecture

### 1. The VPA Brain (`vpa_brain.py`)

The decision engine that combines visual chart data with structural market knowledge.

- **Vision Intel**: Analyzes screenshots from MT5 (2-stage: chart vision extraction → trade reasoning).
- **Expert Prompting**: Full methodology injection, routed through the AI router below.
- **Correlation Logic**: Mandatory DXY validation for every trade signal.

### 1b. The AI Router (`ai_client.py`)

A parallel-split, multi-provider router that keeps the agent running for free and fails over automatically when a free tier is exhausted:

- **Vision lane** → Gemini 2.5 Flash (free, 20 req/day; resets 00:00 UTC). Fallback: AWS Bedrock (Nova Lite for OCR, Claude Haiku for chart vision).
- **Text lane** → OpenRouter free models (Nemotron) for VPA synthesis & trade evaluation. Fallback: AWS Bedrock (Sonnet / Llama).
- **Paid reserve** → AWS Bedrock, only billed when a free lane runs out. Free lanes cost $0.
- **Live transparency**: quota state (`quota_state.json`) and a rolling "brain trace" (`model_trace.json`) are shared with the dashboard's **AI ENGINE** tab, which shows the operational state and streams what each model saw and said.

### 2. News Intelligence (`news_agent.py`)

A multi-source scraper that provides the "Fundamental Context."

- **Economic Calendar**: Real-time high-impact event tracking from ForexFactory.
- **Sentiment Scraper**: Aggregates headlines from Yahoo Finance, Investing.com, and FXStreet.

### 3. Operational Daemon (`main_agent.py`)

The 24/7 supervisor that orchestrates the trading loop.

- **Dashboard**: A futuristic Rich-based UI for live monitoring.
- **SAXON AI Mode**: Runs continuously, scanning for new chart exports.

### 4. Trade Execution (`trade_executor.py`)

The interface to MetaTrader 5.

- **Structural SL/TP**: Uses AI-identified key levels for risk management.
- **Dynamic ATR**: Fallback volatility-based stops if structural levels are unavailable.

## 🚀 Getting Started

### Prerequisites

- Python 3.10+
- MetaTrader 5 (Windows only) with Gold (XAUUSD) charts open.
- **Google AI (Gemini) API Key** — vision lane (free tier).
- **OpenRouter API Key** — text lane (free; create at https://openrouter.ai/keys).
- **AWS credentials with Bedrock access** (optional but recommended) — paid failover reserve; configured via the AWS CLI (`~/.aws/credentials`), region in `AWS_BEDROCK_REGION`.

### Installation & Setup

1. Clone the repository.
2. Initialize the environment:

   ```powershell
   python -m venv venv
   .\venv\Scripts\pip install -r requirements.txt
   ```

3. Configure your API Keys:
   - Copy `.env.example` to `.env`.
   - Set `GOOGLE_API_KEY` (vision) and `OPENROUTER_API_KEY` (text). Optionally set `AWS_BEDROCK_REGION` and configure AWS CLI credentials for the paid Bedrock reserve.
   - The agent runs entirely on the free lanes until they are exhausted; Bedrock only engages (and bills) as a fallback.

### Running the Agent (Best Practice)

Use the provided PowerShell runner to automatically check your environment and start the agent.

**Interactive Mode (Visible Dashboard):**

```powershell
.\start_agent.ps1
```

**Background Mode (Hidden Daemon):**

```powershell
.\start_agent.ps1 -Background
```

*Note: This starts the agent in a hidden window and saves the process ID to `agent.pid`. Logs are written to `agent.log`.*

**Stop Background Agent:**

```powershell
.\stop_agent.ps1
```

### Manual Run

For a single scan manual run:

```bash
python main_agent.py
```

## 📂 Project Structure

- `/VPASkills.md`: The 72KB VPA knowledge base.
- `/agent.log`: Real-time analyst reports and execution logs.
- `/vpa_brain.py`: AI Decision Logic (2-stage vision → reasoning).
- `/ai_client.py`: Multi-provider AI router (Gemini / OpenRouter / Bedrock) with failover.
- `/performance_logger.py`: Per-provider token & cost accounting.
- `/news_agent.py`: RSS/XML Scraper logic.
- `/trade_executor.py`: MT5 execution layer.
- `/data_loader.py`: Image and price data handling.
- `/Web Dashboard/`: FastAPI backend + React/Vite dashboard (incl. the **AI ENGINE** tab).
- `quota_state.json`, `model_trace.json`: runtime router state (gitignored).

## ⚠️ Disclaimer

This system is an AI research project. Trading involves significant risk. Always test in **Simulation/Demo modes** before using real capital.
