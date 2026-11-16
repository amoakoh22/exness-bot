# 🚀 Quick Start Guide: SAXON AI Dashboard

## Step 1: Start the Trading Agent

Open PowerShell in `c:\Users\nexus\Downloads\VPA\VPA_Agent` and run:

```powershell
.\start_agent.ps1
```

Keep this terminal open.

## Step 2: Start the Backend Server

Open a **second** PowerShell terminal in `c:\Users\nexus\Downloads\VPA\VPA_Agent` and run:

```powershell
cd "Web Dashboard"
..\venv\Scripts\python.exe -m uvicorn server:app --host 127.0.0.1 --port 8000 --reload
```

> [!WARNING]
> Bind to `127.0.0.1`, **not** `0.0.0.0`. This API serves your account balance, open positions, trade history, agent logs, and model prompt/output snippets, and it has no login. The server refuses non-loopback clients unless `DASHBOARD_TOKEN` is set in `.env`. To view the dashboard from another machine, use an SSH tunnel rather than opening port 8000.

**Note**: The `..` goes up one folder to find `venv` in the parent directory.
Keep this terminal open. You should see: `Uvicorn running on http://0.0.0.0:8000`

## Step 3: Start the Frontend

Open a **third** PowerShell terminal and run:

```powershell
cd "Web Dashboard\frontend"
npm run dev
```

You should see: `Local: http://localhost:5173/`

## Step 4: Open Dashboard

Open your browser to: **<http://localhost:5173>**

---

## What You'll See

Four tabs across the top:

- **LIVE MONITOR** — HUNTER/MANAGER signal, confidence, VPA Deep Analysis, live MT5 charts, News Wire, System Telemetry, and Lessons Learned.
- **STREAM AUDIT** — Bloomberg TV OCR/audio intelligence feed.
- **AI ENGINE** — the multi-provider router view: operational state (Full-Free / Hybrid / Full-Paid), the Gemini / OpenRouter / Bedrock provider lanes with live status, the floating **Model Brain Stream** (hover a card to pause and read what each model saw/said), and token & cost analytics.
- **PERFORMANCE** — equity curve, trade ledger, and ROI metrics.

The dashboard updates every 10 seconds automatically!
