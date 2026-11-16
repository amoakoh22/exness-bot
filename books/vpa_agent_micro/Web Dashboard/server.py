import sys
import os
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from dotenv import load_dotenv
load_dotenv(os.path.join(BASE_DIR, ".env"), override=True)

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import re
import json
import glob
import secrets

app = FastAPI(title="SAXON AI Backend")

# ---------------------------------------------------------------------------
# SECURITY
# This API exposes account balance, open positions, trade history, agent logs,
# and model prompt/output snippets. It must NOT be world-readable.
#
#  * CORS is restricted to the local dashboard origins (override with
#    DASHBOARD_ALLOWED_ORIGINS as a comma-separated list) — a wildcard would let
#    any website you browse read this data from localhost.
#  * Requests are accepted from loopback only. A non-local client must present
#    DASHBOARD_TOKEN via the X-Dashboard-Token header (or ?token=). If no token
#    is configured, remote access is refused outright (fail closed).
#
# Prefer binding to 127.0.0.1; only expose beyond localhost behind a tunnel or
# reverse proxy with DASHBOARD_TOKEN set.
# ---------------------------------------------------------------------------
_DEFAULT_ORIGINS = (
    "http://localhost:5173,http://127.0.0.1:5173,"
    "http://localhost:4173,http://127.0.0.1:4173,"
    "http://vpa-frontend.localhost:1355,http://vpa-backend.localhost:1355,"
    "http://vpa-frontend.localhost,http://vpa-backend.localhost,"
    "http://localhost:1355,http://127.0.0.1:1355"
)
ALLOWED_ORIGINS = [
    o.strip() for o in os.getenv("DASHBOARD_ALLOWED_ORIGINS", _DEFAULT_ORIGINS).split(",") if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=r"http://.*\.localhost(:\d+)?",
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

DASHBOARD_TOKEN = os.getenv("DASHBOARD_TOKEN", "").strip()
_LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}


@app.middleware("http")
async def restrict_remote_access(request, call_next):
    """Allow loopback freely; require DASHBOARD_TOKEN for anything remote. Disable response caching for API endpoints."""
    client_host = request.client.host if request.client else ""
    if client_host not in _LOOPBACK_HOSTS:
        supplied = request.headers.get("x-dashboard-token") or request.query_params.get("token", "")
        if not DASHBOARD_TOKEN or not secrets.compare_digest(supplied, DASHBOARD_TOKEN):
            return JSONResponse(
                status_code=403,
                content={"detail": "Forbidden: remote access requires a valid DASHBOARD_TOKEN."},
            )
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

import MetaTrader5 as mt5

import sys
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(BASE_DIR)

from data_loader import CHART_FOLDERS as AGENT_CHART_FOLDERS, TRADE_SYMBOL, CORRELATION_SYMBOL

# Map backend friendly keys to the dynamically resolved data_loader folders
CHART_FOLDERS = {
    "m30": AGENT_CHART_FOLDERS["Entry_30m"],
    "h1": AGENT_CHART_FOLDERS["Foreground_1h"],
    "h4": AGENT_CHART_FOLDERS["Background_4h"],
    "dxy": AGENT_CHART_FOLDERS["DXY_1h"]
}

# Serve the chart folders dynamically as static files
for key, folder in CHART_FOLDERS.items():
    folder_path = os.path.join(BASE_DIR, folder)
    os.makedirs(folder_path, exist_ok=True)
    app.mount(f"/charts/{folder}", StaticFiles(directory=folder_path), name=folder)
    print(f"Mounted static route /charts/{folder} -> {folder_path}")

# Serve scratch folder for Bloomberg stream captures
scratch_path = os.path.join(BASE_DIR, "scratch")
os.makedirs(scratch_path, exist_ok=True)
app.mount("/scratch", StaticFiles(directory=scratch_path), name="scratch")

# Helper: Get Live MT5 Data
def get_live_mt5_data():
    if not mt5.initialize():
        print(f"⚠️ MT5 Init failed in backend: {mt5.last_error()}")
        return None
        
    acc = mt5.account_info()
    if not acc:
        return None
        
    positions = mt5.positions_get(symbol=TRADE_SYMBOL)
    pos_data = None
    if positions:
        pos = positions[0]
        tick = mt5.symbol_info_tick(TRADE_SYMBOL)
        if tick:
            is_buy = (pos.type == mt5.POSITION_TYPE_BUY or pos.type == 0)
            cur_price = tick.bid if is_buy else tick.ask
            price_diff = (cur_price - pos.price_open) if is_buy else (pos.price_open - cur_price)
            
            point = mt5.symbol_info(TRADE_SYMBOL).point
            profit_points = price_diff / point if point > 0 else 0
            duration_minutes = (os.time() if hasattr(os, 'time') else __import__('time').time() - pos.time) / 60.0
            
            pos_data = {
                "type": "BUY" if is_buy else "SELL",
                "ticket": pos.ticket,
                "entry_price": pos.price_open,
                "current_price": cur_price,
                "profit_cash": pos.profit,
                "profit_points": profit_points,
                "volume": pos.volume,
                "duration_minutes": duration_minutes
            }
            
    return {
        "balance": acc.balance,
        "equity": acc.equity,
        "margin": acc.margin,
        "free_margin": acc.margin_free,
        "current_position": pos_data
    }

class KillSwitchPayload(BaseModel):
    active: bool
    reason: str = "Manual trigger via dashboard"


@app.post("/kill-switch")
def toggle_kill_switch(payload: KillSwitchPayload):
    kill_switch_file = os.path.join(BASE_DIR, "kill_switch.json")
    
    if payload.active:
        # 1. Write kill_switch.json
        import datetime
        status_data = {
            "active": True,
            "timestamp": datetime.datetime.now().isoformat(),
            "reason": payload.reason
        }
        try:
            with open(kill_switch_file, "w", encoding="utf-8") as f:
                json.dump(status_data, f, indent=2)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to activate kill switch: {e}")
            
        # 2. Terminate the agent process immediately!
        try:
            from watchdog import stop_agent
            stop_agent()
        except Exception as e:
            print(f"Error stopping agent via watchdog: {e}")
            
        # 3. Liquidate any active MetaTrader 5 positions for TRADE_SYMBOL
        liquidated = False
        try:
            if mt5.initialize():
                from trade_executor import close_current_trade
                # Loop to close all positions on TRADE_SYMBOL
                while True:
                    positions = mt5.positions_get(symbol=TRADE_SYMBOL)
                    if not positions:
                        break
                    ticket = positions[0].ticket
                    close_current_trade(ticket)
                    liquidated = True
        except Exception as e:
            print(f"Error during emergency position liquidation: {e}")
            
        # 4. Record action in health state
        try:
            import agent_health
            agent_health.record_action("emergency_kill", f"Active. Liquidated={liquidated}. Reason={payload.reason}")
        except Exception:
            pass
            
        return {"status": "ok", "message": "Emergency Kill Switch Activated.", "liquidated": liquidated}
    else:
        # Deactivate
        if os.path.exists(kill_switch_file):
            try:
                os.remove(kill_switch_file)
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Failed to reset kill switch: {e}")
                
        # Record action in health state
        try:
            import agent_health
            agent_health.record_action("emergency_kill_reset", "Deactivated. System re-armed.")
        except Exception:
            pass
            
        return {"status": "ok", "message": "Kill Switch Deactivated. System re-armed."}


@app.get("/status")
def get_status():
    """Returns the latest agent status merged with live MT5 account details"""
    json_path = os.path.join(BASE_DIR, "web_data.json")
    
    agent_data = {}
    if os.path.exists(json_path):
        try:
            with open(json_path, "r") as f:
                agent_data = json.load(f)
        except Exception as e:
            print(f"⚠️ Failed to read web_data.json: {e}")
            
    # Fallback default structure if json was missing or corrupted
    if not agent_data:
        agent_data = {
            "last_update": __import__('time').strftime('%Y-%m-%d %H:%M:%S'),
            "decision_data": {},
            "current_position": None,
            "system_mode": "HUNTER"
        }
        
    # Inject Kill Switch status
    import agent_health
    agent_data["kill_switch_active"] = agent_health.is_kill_switch_active()
        
    # Inject Live MT5 Details
    live_info = get_live_mt5_data()
    if live_info:
        agent_data["account"] = {
            "balance": live_info["balance"],
            "equity": live_info["equity"],
            "margin": live_info["margin"],
            "free_margin": live_info["free_margin"]
        }
        # If there is a live active position, override the cached one
        if live_info["current_position"]:
            agent_data["current_position"] = live_info["current_position"]
            agent_data["system_mode"] = "MANAGER"
        else:
            agent_data["current_position"] = None
            agent_data["system_mode"] = "HUNTER"
            
    agent_data["correlation_symbol"] = CORRELATION_SYMBOL
    agent_data["trade_symbol"] = TRADE_SYMBOL
            
    # Inject AI Router Provider Status
    try:
        from ai_client import AlphaSyndicateAI
        ai = AlphaSyndicateAI()
        agent_data["ai_status"] = ai.get_provider_status()
    except Exception as e:
        print(f"⚠️ Failed to get AI status in server: {e}")
        agent_data["ai_status"] = {}
            
    # Add the latest image filenames dynamically
    # Strictly check MQL5/Files (live screenshots) and do NOT fall back to historical folders
    charts = {}
    mql5_dir = None
    if mt5.initialize():
        info = mt5.terminal_info()
        if info:
            mql5_dir = os.path.join(info.data_path, "MQL5", "Files")
            os.makedirs(mql5_dir, exist_ok=True)
            try:
                open_charts = mt5.charts_get()
                if open_charts:
                    for c in open_charts:
                        p_name = "M30" if c.period == 30 else "H1" if c.period == 16385 else "H4" if c.period == 16388 else "M15" if c.period == 15 else "M5" if c.period == 5 else f"P{c.period}"
                        fname = f"{c.symbol}_{p_name}.png"
                        dest_file = os.path.join(mql5_dir, fname)
                        mt5.chart_screen_shot(c.id, dest_file, 1280, 720)
            except Exception as chart_err:
                print(f"⚠️ Chart screenshot capture error: {chart_err}")
            
    from data_loader import find_screenshot_file
    for friendly, folder in CHART_FOLDERS.items():
        copied = False
        if mql5_dir:
            tf_suffix = "M30" if friendly == "m30" else "H4" if friendly == "h4" else "H1"
            live_path = find_screenshot_file(mql5_dir, tf_suffix)

            if live_path and os.path.exists(live_path) and os.path.getsize(live_path) > 0:
                local_dest_dir = os.path.join(BASE_DIR, folder)
                os.makedirs(local_dest_dir, exist_ok=True)
                local_dest = os.path.join(local_dest_dir, f"live_{friendly}.png")
                try:
                    import shutil
                    shutil.copy2(live_path, local_dest)
                    charts[friendly] = f"/charts/{folder}/live_{friendly}.png?t={os.path.getmtime(local_dest)}"
                    copied = True
                except Exception as e:
                    print(f"⚠️ Error copying live chart to workspace: {e}")
                    
        if not copied:
            charts[friendly] = None
                
    # Fetch and attach SQLite token costs breakdown
    try:
        from performance_logger import get_token_costs
        agent_data["token_costs"] = get_token_costs()
    except Exception as e:
        print(f"⚠️ Failed to load token costs: {e}")
        agent_data["token_costs"] = {}
        
    agent_data["charts"] = charts
    return agent_data

@app.get("/health")
def get_agent_health():
    """
    Self-healing status: heartbeat, last successful cycle, per-stage results,
    provider circuit breakers, stale-code detection, preflight, and the log of
    automatic recovery actions taken.
    """
    try:
        from agent_health import get_health
        return get_health()
    except Exception as e:
        return {"status": "UNKNOWN", "problems": [f"health unavailable: {e}"]}

@app.get("/agent-process/status")
def get_agent_process_status():
    """Checks if the agent and watchdog processes are currently running."""
    import subprocess
    watchdog_running = False
    watchdog_pid = None
    try:
        creation = 0
        if os.name == "nt":
            creation = subprocess.CREATE_NO_WINDOW
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Process -Filter \"Name='python.exe' and CommandLine like '%watchdog.py%'\" | Select-Object -ExpandProperty ProcessId"],
            capture_output=True, text=True, timeout=10, creationflags=creation
        )
        pids = [int(x) for x in out.stdout.split() if x.strip().isdigit()]
        if pids:
            watchdog_running = True
            watchdog_pid = pids[0]
    except Exception as e:
        print(f"Error checking watchdog status: {e}")

    agent_running = False
    agent_pid = None
    try:
        creation = 0
        if os.name == "nt":
            creation = subprocess.CREATE_NO_WINDOW
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Process -Filter \"Name='python.exe' and CommandLine like '%main_agent.py%'\" | Select-Object -ExpandProperty ProcessId"],
            capture_output=True, text=True, timeout=10, creationflags=creation
        )
        pids = [int(x) for x in out.stdout.split() if x.strip().isdigit()]
        if pids:
            agent_running = True
            agent_pid = pids[0]
    except Exception as e:
        print(f"Error checking agent status: {e}")

    return {
        "watchdog": {"running": watchdog_running, "pid": watchdog_pid},
        "agent": {"running": agent_running, "pid": agent_pid}
    }


@app.post("/agent-process/start")
def start_agent_process():
    """Starts the agent and watchdog in the background."""
    import subprocess
    try:
        creation = 0
        if os.name == "nt":
            creation = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        
        subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "start_agent.ps1", "-Background"],
            cwd=BASE_DIR,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creation
        )
        return {"status": "ok", "message": "Agent and Watchdog startup triggered."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start agent: {e}")


@app.post("/agent-process/stop")
def stop_agent_process():
    """Stops the agent and watchdog processes."""
    import subprocess
    try:
        creation = 0
        if os.name == "nt":
            creation = subprocess.CREATE_NO_WINDOW
        
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "stop_agent.ps1"],
            cwd=BASE_DIR,
            capture_output=True, text=True, timeout=30, creationflags=creation
        )
        if res.returncode != 0:
            raise Exception(res.stderr or res.stdout)
            
        return {"status": "ok", "message": "Agent and Watchdog stopped successfully."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to stop agent: {e}")

@app.get("/model_activity")
def get_model_activity(limit: int = 40):
    """
    Live AI routing feed: recent per-model calls (provider, tokens, cost) for
    the model-activity stream, plus the current 3-lane router status so the
    UI can render even before any calls have been logged today.
    """
    # Prefer the rich brain-trace (prompt + output snippets per call). Fall back
    # to the token-usage rows (provider/cost only) if no trace exists yet.
    events = []
    ai_status = {}
    try:
        from ai_client import read_model_trace, AlphaSyndicateAI
        events = read_model_trace(limit=limit)
        ai_status = AlphaSyndicateAI().get_provider_status()
    except Exception as e:
        print(f"⚠️ Failed to fetch model trace / status: {e}")

    if not events:
        try:
            from performance_logger import get_recent_model_events
            events = get_recent_model_events(limit=limit)
        except Exception as e:
            print(f"⚠️ Failed to fetch model activity fallback: {e}")

    return {"events": events, "ai_status": ai_status}

@app.get("/candles")
def get_candles():
    """Fetches the last 50 candles directly from MT5 to build candlestick charts."""
    if not mt5.initialize():
        raise HTTPException(status_code=500, detail=f"MT5 Init failed: {mt5.last_error()}")
        
    rates = mt5.copy_rates_from_pos(TRADE_SYMBOL, mt5.TIMEFRAME_M30, 0, 50)
    if rates is None:
        raise HTTPException(status_code=500, detail="Failed to copy rates for symbol.")
        
    candles = []
    for r in rates:
        candles.append({
            "time": int(r['time']),
            "open": float(r['open']),
            "high": float(r['high']),
            "low": float(r['low']),
            "close": float(r['close']),
            "volume": int(r['tick_volume'])
        })
    return candles

@app.get("/performance")
def get_performance():
    """Returns the trade performance metrics and history from the SQLite database."""
    import sys
    sys.path.append(BASE_DIR)
    try:
        from performance_logger import get_performance_metrics, sync_with_mt5
        # Run sync first to keep it fresh
        sync_with_mt5()
        
        # Try to retrieve live balance from MT5
        live_balance = None
        if mt5.initialize():
            acc = mt5.account_info()
            if acc:
                live_balance = acc.balance
                
        return get_performance_metrics(live_balance=live_balance)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch performance: {str(e)}")

@app.get("/hermes/memory")
def get_hermes_memory():
    """Returns Hermes Memory telemetry including prediction counts, calibration accuracy, and recent counterfactuals."""
    import sys
    sys.path.append(BASE_DIR)
    try:
        from nous_hermes_bridge.poe_memory_subagent import PoeMemorySubagent
        return PoeMemorySubagent().get_poe_memory_summary()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch Hermes memory: {str(e)}")

@app.get("/poe/memory")
def get_poe_memory():
    """Returns Poe Memory Engine telemetry including prediction counts, calibration accuracy, and recent counterfactuals."""
    import sys
    sys.path.append(BASE_DIR)
    try:
        from nous_hermes_bridge.poe_memory_subagent import PoeMemorySubagent
        return PoeMemorySubagent().get_poe_memory_summary()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch Poe memory: {str(e)}")

@app.get("/hermes/committee")
def get_committee_status():
    """Returns health and status of The AI Management Committee and its parallel sub-agents."""
    return {
        "orchestrator": "NOUS HERMES ORCHESTRATOR",
        "status": "ONLINE",
        "committee_members": [
            {"id": 1, "name": "Macro Sentinel", "role": "News/Audio/OCR Digest", "skill": "vpa_market_sentinel", "status": "ACTIVE"},
            {"id": 2, "name": "VPA Chart Specialist", "role": "M30/H1/H4 VCP & Stage Analyst", "skill": "vpa_chart_analyst", "status": "ACTIVE"},
            {"id": 3, "name": "MT5 Order Executor", "role": "Order Execution & Risk Bounds", "skill": "vpa_order_executor", "status": "ACTIVE"}
        ],
        "poe_memory_engine": {
            "name": "Poe (Altered Carbon Memory Engine)",
            "skill": "vpa_counterfactual_auditor",
            "status": "ACTIVE"
        }
    }

@app.get("/gepa/evolution")
def get_gepa_evolution():
    """Returns GEPA / DSPy evolutionary prompt optimization summary and history."""
    import sys
    sys.path.append(BASE_DIR)
    try:
        from dspy_gepa_optimizer import GEPAPromptOptimizer
        return GEPAPromptOptimizer().get_evolution_summary()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch GEPA evolution: {str(e)}")

# Credential-shaped patterns scrubbed from log output before it leaves the host.
_SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),          # Google API keys
    re.compile(r"sk-or-v1-[0-9a-f]{16,}"),            # OpenRouter keys
    re.compile(r"sk-[A-Za-z0-9]{20,}"),               # Generic OpenAI-style keys
    re.compile(r"AKIA[0-9A-Z]{16}"),                  # AWS access key IDs
    re.compile(r"(?i)(api[_-]?key|authorization|bearer|secret|token)\s*[:=]\s*\S+"),
]


def _redact(line):
    for pattern in _SECRET_PATTERNS:
        line = pattern.sub("[REDACTED]", line)
    return line


@app.get("/logs")
def get_logs():
    """Returns the last 100 lines of agent.log (credential-redacted) for the dashboard console."""
    log_path = os.path.join(BASE_DIR, "agent.log")
    if not os.path.exists(log_path):
        return []
    try:
        with open(log_path, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
            return [_redact(line) for line in lines[-100:]]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read logs: {str(e)}")

@app.get("/news")
def get_live_news():
    """Returns the live structured news headlines and ForexFactory calendar events."""
    try:
        from news_agent import get_structured_news
        return get_structured_news()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch live news: {str(e)}")

@app.get("/diagnostics")
def get_diagnostics():
    """Performs a real-time system health check on all subsystems and feeds."""
    import os
    import sqlite3
    
    # 1. MT5 API Connection
    mt5_status = "OFFLINE"
    mql5_dir = None
    if mt5.initialize():
        mt5_status = "CONNECTED"
        info = mt5.terminal_info()
        if info:
            mql5_dir = os.path.join(info.data_path, "MQL5", "Files")
            
    # 2. Charts (Live screenshots)
    charts_status = {}
    if mql5_dir and os.path.exists(mql5_dir):
        live_files = {
            "m30": f"{TRADE_SYMBOL}_M30.png",
            "h1": f"{TRADE_SYMBOL}_H1.png",
            "h4": f"{TRADE_SYMBOL}_H4.png",
            "correlation": f"{CORRELATION_SYMBOL}_H1.png"
        }
        for k, fname in live_files.items():
            path = os.path.join(mql5_dir, fname)
            if os.path.exists(path) and os.path.getsize(path) > 0:
                charts_status[k] = "LIVE"
            else:
                charts_status[k] = "OFFLINE"
    else:
        charts_status = {"m30": "OFFLINE", "h1": "OFFLINE", "h4": "OFFLINE", "correlation": "OFFLINE"}
        
    # 3. Bloomberg Video (OCR)
    # Truthful signal: the capture stack must be present AND producing fresh
    # frames, AND the last OCR call must have actually been served by a model.
    # (Frame freshness alone would report LIVE even when analyze_frame fell back
    # to mock intelligence because every provider failed.)
    import time as _time
    video_status = "MOCK_FALLBACK"
    try:
        import playwright  # noqa: F401
        latest_frame = os.path.join(BASE_DIR, "scratch", "bloomberg_latest.png")
        frame_fresh = (
            os.path.exists(latest_frame)
            and os.path.getmtime(latest_frame) > _time.time() - 3600
        )
        if frame_fresh:
            ocr_served = False
            try:
                from ai_client import read_model_trace
                for ev in read_model_trace(limit=24):
                    if ev.get("task_type") != "vision_ocr":
                        continue
                    provider = str(ev.get("provider", "")).lower()
                    if provider not in ("", "none", "unknown"):
                        ocr_served = True
                        break
            except Exception:
                ocr_served = True  # trace unavailable — fall back to frame freshness
            video_status = "LIVE" if ocr_served else "MOCK_FALLBACK"
    except ImportError:
        video_status = "MOCK_FALLBACK"
        
    # 4. Bloomberg Audio (Whisper)
    audio_status = "LIVE"
    try:
        import faster_whisper
        import sounddevice
        import soundfile
    except ImportError:
        audio_status = "MOCK_FALLBACK"
        
    # 5. World Monitor (GIRI)
    giri_status = "LIVE"
    try:
        from world_monitor_bridge import WorldMonitorBridge
        wm = WorldMonitorBridge()
        wm_data = wm.fetch_geospatial_alerts()
        if not wm_data:
            giri_status = "OFFLINE"
    except Exception:
        giri_status = "OFFLINE"
        
    # 6. Database Connection
    db_status = "CONNECTED"
    try:
        db_path = os.path.join(BASE_DIR, "trades.db")
        conn = sqlite3.connect(db_path)
        conn.execute("SELECT 1")
        conn.close()
    except Exception:
        db_status = "ERROR"
        
    # 7. AI Router & Provider Status
    ai_status = {}
    gemini_status = "ACTIVE"
    try:
        from ai_client import AlphaSyndicateAI
        ai = AlphaSyndicateAI()
        ai_status = ai.get_provider_status()
        gemini_status = ai_status.get("gemini", {}).get("status", "ACTIVE")
    except Exception as e:
        print(f"⚠️ Failed to query AI status in diagnostics: {e}")
        gemini_status = "ERROR"

    return {
        "mt5_api": mt5_status,
        "charts": charts_status,
        "bloomberg_video": video_status,
        "bloomberg_audio": audio_status,
        "world_monitor_giri": giri_status,
        "database": db_status,
        "gemini_api": gemini_status,
        "ai_status": ai_status
    }

from fastapi.staticfiles import StaticFiles
FRONTEND_DIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "frontend", "dist")
if os.path.exists(FRONTEND_DIST):
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="static_frontend")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8008)
