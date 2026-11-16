import os
import sqlite3
import datetime
import time
import MetaTrader5 as mt5
import sys
import io

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

def safe_print(*args, **kwargs):
    try:
        encoding = 'ascii'
        try:
            encoding = sys.stdout.encoding or 'utf-8'
        except Exception:
            pass
        new_args = []
        for arg in args:
            if isinstance(arg, str):
                new_args.append(arg.encode(encoding, errors='replace').decode(encoding))
            else:
                new_args.append(arg)
        import builtins
        builtins.print(*new_args, **kwargs)
    except Exception:
        pass

print = safe_print

# Resolve database path relative to this script
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "trades.db")

def get_db_connection():
    """Returns a SQLite connection to trades.db"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initializes the SQLite database and creates/migrates the trades and token_usage tables."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS trades (
            ticket INTEGER PRIMARY KEY,
            symbol TEXT NOT NULL,
            type TEXT NOT NULL,
            open_price REAL NOT NULL,
            close_price REAL,
            open_time TEXT NOT NULL,
            close_time TEXT,
            volume REAL NOT NULL,
            profit_cash REAL,
            profit_points REAL,
            strategy_used TEXT,
            confidence INTEGER,
            reason TEXT,
            close_reason TEXT,
            status TEXT NOT NULL DEFAULT 'OPEN'
        )
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS token_usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            prompt_tokens INTEGER NOT NULL,
            completion_tokens INTEGER NOT NULL,
            total_tokens INTEGER NOT NULL,
            cached_prompt_tokens INTEGER DEFAULT 0,
            model TEXT NOT NULL
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS prediction_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            symbol TEXT NOT NULL,
            decision TEXT NOT NULL,
            confidence INTEGER NOT NULL,
            weinstein_stage TEXT,
            giri_score REAL,
            technical_alignment TEXT,
            fundamental_alignment TEXT,
            pre_trade_story TEXT,
            entry_price REAL NOT NULL,
            sl_price REAL,
            tp_price REAL,
            atr_at_entry REAL,
            mfe_points REAL DEFAULT 0.0,
            mae_points REAL DEFAULT 0.0,
            realized_direction TEXT,
            calibration_evaluated INTEGER DEFAULT 0,
            evaluation_time TEXT
        )
    """)
    
    # Check if 'evaluation' column exists and add it if missing (self-healing migration)
    try:
        cursor.execute("PRAGMA table_info(trades)")
        columns = [row[1] for row in cursor.fetchall()]
        if "evaluation" not in columns:
            print("[DB] Migrating database: Adding 'evaluation' column to trades table...")
            cursor.execute("ALTER TABLE trades ADD COLUMN evaluation TEXT")
            conn.commit()
    except Exception as e:
        print(f"[DB ERROR] Warning during database migration: {e}")
        
    conn.commit()
    conn.close()
    print(f"[DB] Database initialized at {DB_PATH}")

# ---------------------------------------------------------------------------
# Multi-provider pricing table (USD per 1M tokens: input, cached-input, output)
# Free lanes (Gemini free tier, OpenRouter ":free" models) resolve to $0.
# Bedrock paid models are matched by substring against the inference-profile
# ids used in ai_client.TASK_ROUTING.
# ---------------------------------------------------------------------------
PRICING = {
    # Bedrock — Anthropic Claude
    "claude-haiku-4-5":     {"input": 0.80, "cached": 0.08, "output": 4.00},
    "claude-sonnet-4-6":    {"input": 3.00, "cached": 0.30, "output": 15.00},
    # Bedrock — Amazon Nova
    "nova-lite":            {"input": 0.06, "cached": 0.015, "output": 0.24},
    "nova-micro":           {"input": 0.035, "cached": 0.00875, "output": 0.14},
    # Bedrock — Meta Llama
    "llama4-maverick":      {"input": 0.17, "cached": 0.17, "output": 0.60},
    # Free Lanes Commercial Stand-in Pricing (for production scaling budget estimation)
    "gemini":               {"input": 0.075, "cached": 0.01875, "output": 0.30},
    "openrouter":           {"input": 0.10, "cached": 0.025, "output": 0.40},
    "nemotron":             {"input": 0.10, "cached": 0.025, "output": 0.40},
    "groq":                 {"input": 0.075, "cached": 0.01875, "output": 0.30},
    "cerebras":             {"input": 0.10,  "cached": 0.025,   "output": 0.40},
    "sambanova":            {"input": 0.075, "cached": 0.01875, "output": 0.30},
    "mistral":              {"input": 0.10,  "cached": 0.025,   "output": 0.40},
}

# Conservative default fallback pricing (per 1M tokens) for any unmapped paid model
# so unknown models never silently price to zero.
_FALLBACK_RATES = {"input": 0.075, "cached": 0.01875, "output": 0.30}


def is_free_model(model):
    """Determines whether a model operates on a free tier or free API credits."""
    m = str(model).lower()
    if any(k in m for k in ("anthropic", "amazon", "nova", "bedrock")) or m.startswith("us."):
        return False
    if any(k in m for k in ("gemini", "groq", "cerebras", "sambanova", "mistral", "openrouter", "nemotron", ":free")):
        return True
    return False


def _resolve_rates(model, include_free_commercial=False):
    """
    Maps a model identifier string to a per-1M pricing dict.
    If include_free_commercial is True, returns commercial production rates for free models.
    """
    m = str(model).lower()
    is_free = is_free_model(m)

    if is_free and not include_free_commercial:
        return None

    for key, rates in PRICING.items():
        if key in m:
            return rates

    return _FALLBACK_RATES


def infer_provider(model):
    """Maps a model identifier string to its serving provider lane."""
    m = str(model).lower()
    if "groq" in m:
        return "groq"
    if "cerebras" in m:
        return "cerebras"
    if "gemini" in m:
        return "gemini"
    # Bedrock inference-profile ids (us.anthropic.* / us.amazon.* / us.meta.*)
    if any(k in m for k in ("anthropic", "amazon", "nova", "meta", "bedrock")) or m.startswith("us."):
        return "bedrock"
    # OpenRouter free models are namespaced "vendor/model:free"
    if ":free" in m or "/" in m or "openrouter" in m or "nemotron" in m:
        return "openrouter"
    return "unknown"


def calculate_model_cost(prompt, completion, cached, model, include_free_commercial=False):
    """
    Calculates the USD cost of a single AI call across any provider.
    If include_free_commercial=True, calculates full commercial production cost even for free lanes.
    """
    rates = _resolve_rates(model, include_free_commercial=include_free_commercial)
    if rates is None:
        return 0.0

    uncached = max(0, prompt - cached)
    cost = (
        (uncached * rates["input"] / 1_000_000.0)
        + (cached * rates["cached"] / 1_000_000.0)
        + (completion * rates["output"] / 1_000_000.0)
    )
    return cost


def calculate_gemini_cost(prompt, completion, cached, model):
    """Backward-compatible alias — now routes through the multi-provider pricer."""
    return calculate_model_cost(prompt, completion, cached, model)

def log_token_usage(prompt_tokens, completion_tokens, total_tokens, model, cached_prompt_tokens=0):
    """Logs a single AI call's token usage (any provider) to the SQLite database."""
    init_db()
    conn = get_db_connection()
    cursor = conn.cursor()
    timestamp = datetime.datetime.now().isoformat()
    try:
        cursor.execute("""
            INSERT INTO token_usage (timestamp, prompt_tokens, completion_tokens, total_tokens, cached_prompt_tokens, model)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (timestamp, prompt_tokens, completion_tokens, total_tokens, cached_prompt_tokens, model))
        conn.commit()
        print(f"[TOKEN] Logged usage: Prompt {prompt_tokens} (Cached {cached_prompt_tokens}) | Compl {completion_tokens} | Model {model}")
    except Exception as e:
        print(f"[DB ERROR] Failed to log token usage: {e}")
    finally:
        conn.close()

def get_token_costs():
    """Queries SQLite and compiles token cost breakdowns for Current, Daily, Weekly, Monthly, and Yearly periods."""
    init_db()
    conn = get_db_connection()
    cursor = conn.cursor()
    
    def query_sum_since(start_time_iso):
        cursor.execute("""
            SELECT prompt_tokens, completion_tokens, cached_prompt_tokens, model
            FROM token_usage
            WHERE timestamp >= ?
        """, (start_time_iso,))
        rows = cursor.fetchall()
        total_prompt = 0
        total_completion = 0
        total_cached = 0
        total_cost = 0.0
        total_projected_cost = 0.0
        for r in rows:
            p = r['prompt_tokens']
            c = r['completion_tokens']
            cached = r['cached_prompt_tokens'] or 0
            m = r['model']
            total_prompt += p
            total_completion += c
            total_cached += cached
            total_cost += calculate_model_cost(p, c, cached, m, include_free_commercial=False)
            total_projected_cost += calculate_model_cost(p, c, cached, m, include_free_commercial=True)
        return {
            "prompt_tokens": total_prompt,
            "completion_tokens": total_completion,
            "cached_prompt_tokens": total_cached,
            "cost": round(total_cost, 5),
            "projected_commercial_cost": round(total_projected_cost, 5)
        }
    
    def query_per_model_since(start_time_iso):
        """Returns a dict keyed by model with calls, tokens, and costs since start_time_iso."""
        cursor.execute("""
            SELECT model,
                   COUNT(*) as calls,
                   SUM(prompt_tokens) as prompt,
                   SUM(completion_tokens) as completion,
                   SUM(cached_prompt_tokens) as cached
            FROM token_usage
            WHERE timestamp >= ? AND model != 'none'
            GROUP BY model
        """, (start_time_iso,))
        result = {}
        for r in cursor.fetchall():
            m = r['model']
            p = r['prompt'] or 0
            c = r['completion'] or 0
            cch = r['cached'] or 0
            result[m] = {
                "calls": r['calls'] or 0,
                "prompt_tokens": p,
                "completion_tokens": c,
                "total_tokens": p + c,
                "actual_cost": round(calculate_model_cost(p, c, cch, m, include_free_commercial=False), 5),
                "commercial_cost": round(calculate_model_cost(p, c, cch, m, include_free_commercial=True), 5),
            }
        return result
    
    now = datetime.datetime.now()
    today_iso = now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    week_iso = (now - datetime.timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
    month_iso = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
    year_iso = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()
    
    # Fixed rolling windows for per-model period breakdowns
    d1_iso = (now - datetime.timedelta(days=1)).isoformat()
    d7_iso = (now - datetime.timedelta(days=7)).isoformat()
    d30_iso = (now - datetime.timedelta(days=30)).isoformat()
    d365_iso = (now - datetime.timedelta(days=365)).isoformat()
    
    # Current (Last scan)
    cursor.execute("""
        SELECT prompt_tokens, completion_tokens, cached_prompt_tokens, model, timestamp
        FROM token_usage
        ORDER BY id DESC LIMIT 1
    """)
    last_row = cursor.fetchone()
    if last_row:
        lp = last_row['prompt_tokens']
        lc = last_row['completion_tokens']
        lcached = last_row['cached_prompt_tokens'] or 0
        lm = last_row['model']
        current_scan = {
            "prompt_tokens": lp,
            "completion_tokens": lc,
            "cached_prompt_tokens": lcached,
            "cost": round(calculate_model_cost(lp, lc, lcached, lm, include_free_commercial=False), 5),
            "projected_commercial_cost": round(calculate_model_cost(lp, lc, lcached, lm, include_free_commercial=True), 5)
        }
    else:
        current_scan = {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "cached_prompt_tokens": 0,
            "cost": 0.0,
            "projected_commercial_cost": 0.0
        }
        
    daily = query_sum_since(today_iso)
    weekly = query_sum_since(week_iso)
    monthly = query_sum_since(month_iso)
    yearly = query_sum_since(year_iso)
    
    # Per-model period breakdowns (rolling windows)
    pm_1d = query_per_model_since(d1_iso)
    pm_7d = query_per_model_since(d7_iso)
    pm_30d = query_per_model_since(d30_iso)
    pm_365d = query_per_model_since(d365_iso)
    
    # Query per-model breakdown & monthly token projections
    cursor.execute("""
        SELECT model, 
               COUNT(*) as calls, 
               SUM(prompt_tokens) as prompt, 
               SUM(completion_tokens) as completion, 
               SUM(cached_prompt_tokens) as cached,
               MIN(timestamp) as first_seen,
               MAX(timestamp) as last_seen
        FROM token_usage
        WHERE model != 'none'
        GROUP BY model
        ORDER BY SUM(prompt_tokens + completion_tokens) DESC
    """)
    model_rows = cursor.fetchall()
    by_model = []
    
    _empty_period = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "actual_cost": 0, "commercial_cost": 0}
    
    for r in model_rows:
        m = r['model']
        calls = r['calls'] or 0
        prompt = r['prompt'] or 0
        completion = r['completion'] or 0
        cached = r['cached'] or 0
        tot = prompt + completion
        
        # Calculate time span for monthly projections
        first_t = datetime.datetime.fromisoformat(r['first_seen']) if r['first_seen'] else now
        last_t = datetime.datetime.fromisoformat(r['last_seen']) if r['last_seen'] else now
        hours_active = max(1.0, (last_t - first_t).total_seconds() / 3600.0)
        monthly_multiplier = 720.0 / hours_active  # 30 days * 24 hrs = 720 hrs
        
        # Price calculations
        act_cost = calculate_model_cost(prompt, completion, cached, m, include_free_commercial=False)
        comm_cost = calculate_model_cost(prompt, completion, cached, m, include_free_commercial=True)
        
        # Display name mapping
        m_lower = m.lower()
        if "groq" in m_lower:
            display_name = "Groq Llama 3.3 70B"
            provider = "groq"
        elif "cerebras" in m_lower:
            display_name = "Cerebras GPT-OSS 120B"
            provider = "cerebras"
        elif "sambanova" in m_lower:
            display_name = "SambaNova DeepSeek V3.1"
            provider = "sambanova"
        elif "mistral" in m_lower or "ministral" in m_lower or "codestral" in m_lower:
            display_name = "Mistral Medium"
            provider = "mistral"
        elif "gemini" in m_lower:
            display_name = "Gemini 2.5 Flash"
            provider = "gemini"
        elif "nemotron" in m_lower or "openrouter" in m_lower:
            display_name = "OpenRouter Nemotron 550B"
            provider = "openrouter"
        elif "claude-haiku" in m_lower:
            display_name = "AWS Bedrock Claude Haiku 4.5"
            provider = "bedrock"
        elif "claude-sonnet" in m_lower:
            display_name = "AWS Bedrock Claude Sonnet 4.6"
            provider = "bedrock"
        elif "nova-micro" in m_lower:
            display_name = "AWS Bedrock Nova Micro"
            provider = "bedrock"
        elif "nova-lite" in m_lower:
            display_name = "AWS Bedrock Nova Lite"
            provider = "bedrock"
        elif "llama" in m_lower:
            display_name = "AWS Bedrock Llama 4 Maverick"
            provider = "bedrock"
        else:
            display_name = m
            provider = infer_provider(m)
            
        rates = _resolve_rates(m, include_free_commercial=True) or _FALLBACK_RATES
        
        proj_monthly_prompt = int(prompt * monthly_multiplier)
        proj_monthly_comp = int(completion * monthly_multiplier)
        proj_monthly_tot = proj_monthly_prompt + proj_monthly_comp
        proj_monthly_cost = round(comm_cost * monthly_multiplier, 4)
        
        by_model.append({
            "model_id": m,
            "display_name": display_name,
            "provider": provider,
            "is_free": is_free_model(m),
            "calls": calls,
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": tot,
            "rates_per_1m": rates,
            "actual_cost": round(act_cost, 5),
            "commercial_cost": round(comm_cost, 5),
            "projected_monthly_prompt_tokens": proj_monthly_prompt,
            "projected_monthly_completion_tokens": proj_monthly_comp,
            "projected_monthly_tokens": proj_monthly_tot,
            "projected_monthly_cost": proj_monthly_cost,
            "periods": {
                "1d": pm_1d.get(m, _empty_period),
                "7d": pm_7d.get(m, _empty_period),
                "30d": pm_30d.get(m, _empty_period),
                "365d": pm_365d.get(m, _empty_period),
            }
        })

    conn.close()
    
    return {
        "current": current_scan,
        "daily": daily,
        "weekly": weekly,
        "monthly": monthly,
        "yearly": yearly,
        "by_model": by_model
    }

def get_recent_model_events(limit=40):
    """
    Returns the most recent AI routing events (newest first) for the live
    model-activity stream on the dashboard. Each event carries the serving
    provider (inferred from the model id), token counts, and true USD cost.
    """
    init_db()
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT timestamp, prompt_tokens, completion_tokens, total_tokens, cached_prompt_tokens, model
            FROM token_usage
            ORDER BY id DESC
            LIMIT ?
        """, (limit,))
        rows = cursor.fetchall()
    except Exception as e:
        print(f"[DB ERROR] Failed to fetch model events: {e}")
        rows = []
    finally:
        conn.close()

    events = []
    for r in rows:
        p = r["prompt_tokens"] or 0
        c = r["completion_tokens"] or 0
        cached = r["cached_prompt_tokens"] or 0
        model = r["model"]
        events.append({
            "timestamp": r["timestamp"],
            "provider": infer_provider(model),
            "model": model,
            "prompt_tokens": p,
            "completion_tokens": c,
            "total_tokens": r["total_tokens"] or (p + c),
            "cost": round(calculate_model_cost(p, c, cached, model), 6),
        })
    return events


def log_open_trade(ticket, symbol, trade_type, open_price, volume, strategy_used="UNKNOWN", confidence=0, reason="N/A"):
    """
    Inserts a newly opened trade into the database and archives its entry screenshots.
    """
    init_db()  # Ensure table exists and migrated
    conn = get_db_connection()
    cursor = conn.cursor()
    
    open_time = datetime.datetime.now().isoformat()
    try:
        cursor.execute("""
            INSERT OR IGNORE INTO trades 
            (ticket, symbol, type, open_price, open_time, volume, strategy_used, confidence, reason, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN')
        """, (ticket, symbol, trade_type, open_price, open_time, volume, strategy_used, confidence, reason))
        conn.commit()
        print(f"[TRADE] Logged OPEN trade: Ticket {ticket} | {trade_type} {symbol} | Price {open_price}")
        
        # Save entry screenshots for visual reinforcement learning self-reflection
        try:
            from data_loader import load_all_charts
            charts = load_all_charts()
            if charts:
                history_dir = os.path.join(BASE_DIR, "trade_history_images")
                os.makedirs(history_dir, exist_ok=True)
                for friendly_name, img in charts.items():
                    filename = f"ticket_{ticket}_{friendly_name}.png"
                    img.save(os.path.join(history_dir, filename))
                print(f"[IMAGE] Saved entry screenshots for ticket {ticket} to trade_history_images/")
            else:
                print(f"[IMAGE WARNING] No entry charts found to save for ticket {ticket}.")
        except Exception as img_err:
            print(f"[IMAGE ERROR] Failed to archive entry screenshots for ticket {ticket}: {img_err}")
            
    except Exception as e:
        print(f"[TRADE ERROR] Error logging open trade: {e}")
    finally:
        conn.close()

def log_close_trade(ticket, close_price=None, close_time=None, profit_cash=None, profit_points=None, close_reason=""):
    """
    Updates an existing trade record with exit parameters.
    If details are missing, it attempts to fetch them from MT5 history deals.
    """
    init_db()
    
    # If parameters are missing, try to fetch from MT5
    if close_price is None or profit_cash is None:
        if not mt5.initialize():
            print("⚠️ MT5 not initialized. Cannot retrieve exit details automatically.")
        else:
            time.sleep(1) # Let MT5 register the transaction history
            history_deals = mt5.history_deals_get(position=ticket)
            if history_deals:
                # Find exit deal
                exit_deals = [d for d in history_deals if d.entry == 1] # 1 is DEAL_ENTRY_OUT
                if exit_deals:
                    exit_deal = exit_deals[0]
                    close_price = exit_deal.price
                    close_time = datetime.datetime.fromtimestamp(exit_deal.time).isoformat()
                    profit_cash = sum(d.profit for d in history_deals) + sum(d.commission for d in history_deals) + sum(getattr(d, 'swap', 0.0) for d in history_deals)
                    
                    # Calculate profit in points/pips
                    symbol_info = mt5.symbol_info(exit_deal.symbol)
                    if symbol_info and symbol_info.point > 0:
                        entry_deals = [d for d in history_deals if d.entry == 0] # 0 is DEAL_ENTRY_IN
                        if entry_deals:
                            entry_deal = entry_deals[0]
                            # Buy profit = Close - Open; Sell profit = Open - Close
                            if entry_deal.type == 0: # BUY
                                diff = exit_deal.price - entry_deal.price
                            else: # SELL
                                diff = entry_deal.price - exit_deal.price
                            profit_points = diff / symbol_info.point
                    
                    # Check exit reason from comment or code
                    if not close_reason:
                        if exit_deal.reason == 5: # mt5.DEAL_REASON_SL
                            close_reason = "SL"
                        elif exit_deal.reason == 6: # mt5.DEAL_REASON_TP
                            close_reason = "TP"
                        elif "sl" in str(exit_deal.comment).lower():
                            close_reason = "SL"
                        elif "tp" in str(exit_deal.comment).lower():
                            close_reason = "TP"
                        else:
                            close_reason = "CLOSED"
                else:
                    print(f"⚠️ No exit deal (DEAL_ENTRY_OUT) found in MT5 history for position {ticket}.")
            else:
                print(f"⚠️ No deals found in MT5 history for position {ticket}.")

    if close_time is None:
        close_time = datetime.datetime.now().isoformat()

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            UPDATE trades 
            SET close_price = ?, close_time = ?, profit_cash = ?, profit_points = ?, close_reason = ?, status = 'CLOSED'
            WHERE ticket = ?
        """, (close_price, close_time, profit_cash, profit_points, close_reason, ticket))
        conn.commit()
        print(f"📝 Logged CLOSE trade: Ticket {ticket} | Close Price {close_price} | PnL ${profit_cash:.2f} | Reason {close_reason}")
    except Exception as e:
        print(f"❌ Error logging close trade: {e}")
    finally:
        conn.close()

def sync_with_mt5():
    """
    Self-healing sync check:
    Selects all database trades marked 'OPEN', checks if they are still active in MT5.
    If closed in MT5, it updates their status in the SQLite DB by reading execution history.
    """
    init_db()
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT ticket, symbol FROM trades WHERE status = 'OPEN'")
    open_db_trades = cursor.fetchall()
    conn.close()
    
    if not open_db_trades:
        return
        
    if not mt5.initialize():
        print("⚠️ MT5 Init failed during sync_with_mt5.")
        return

    for t_row in open_db_trades:
        ticket = t_row["ticket"]
        symbol = t_row["symbol"]
        
        # Check if position still exists in MT5
        active_pos = mt5.positions_get(ticket=ticket)
        if not active_pos:
            # Position has been closed! Sync exit details from MT5 history
            print(f"🔄 Syncing closed position {ticket} from MT5 history...")
            log_close_trade(ticket)

def get_performance_metrics(live_balance=None):
    """
    Calculates key trading metrics from the SQLite database, including Daily (calendar day), Weekly (rolling 7d), and Total ROI.
    Returns: Dict containing metrics, trade history, and equity curve points.
    """
    init_db()
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Query closed trades ordered by close time
    cursor.execute("""
        SELECT ticket, symbol, type, open_price, close_price, open_time, close_time, 
               volume, profit_cash, profit_points, strategy_used, confidence, reason, close_reason, evaluation 
        FROM trades 
        WHERE status = 'CLOSED'
        ORDER BY datetime(close_time) ASC
    """)
    rows = cursor.fetchall()
    conn.close()
    
    trades = []
    for row in rows:
        t = dict(row)
        eval_str = t.get("evaluation")
        if eval_str:
            try:
                t["evaluation"] = json.loads(eval_str)
            except Exception:
                pass
        trades.append(t)
    
    total_trades = len(trades)
    winning_trades = [t for t in trades if (t["profit_cash"] or 0) > 0]
    losing_trades = [t for t in trades if (t["profit_cash"] or 0) <= 0]
    
    win_count = len(winning_trades)
    loss_count = len(losing_trades)
    
    win_rate = (win_count / total_trades * 100) if total_trades > 0 else 0.0
    
    total_profit = sum(t["profit_cash"] or 0.0 for t in trades)
    gross_profit = sum(t["profit_cash"] or 0.0 for t in winning_trades)
    gross_loss = abs(sum(t["profit_cash"] or 0.0 for t in losing_trades))
    
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (gross_profit if gross_profit > 0 else 1.0)
    
    avg_win = (gross_profit / win_count) if win_count > 0 else 0.0
    avg_loss = (gross_loss / loss_count) if loss_count > 0 else 0.0
    
    # Calculate ROIs dynamically based on account balance
    if live_balance is None:
        # Fallback: assume starting capital was $10,000.00
        current_balance = 10000.00 + total_profit
    else:
        current_balance = live_balance
        
    starting_balance_total = current_balance - total_profit
    if starting_balance_total <= 0:
        starting_balance_total = 10000.00
    roi_total = (total_profit / starting_balance_total) * 100

    # Calculate Today (calendar day since midnight) and 7d rolling profits and ROIs
    now = datetime.datetime.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    seven_days_ago = now - datetime.timedelta(days=7)
    
    profit_24h = 0.0
    profit_7d = 0.0
    
    for t in trades:
        try:
            c_time_str = t["close_time"]
            if not c_time_str:
                continue
            if "T" in c_time_str:
                c_time = datetime.datetime.fromisoformat(c_time_str)
            else:
                c_time = datetime.datetime.strptime(c_time_str, "%Y-%m-%d %H:%M:%S")
                
            if c_time >= today_start:
                profit_24h += (t["profit_cash"] or 0.0)
            if c_time >= seven_days_ago:
                profit_7d += (t["profit_cash"] or 0.0)
        except Exception:
            pass
            
    starting_balance_24h = current_balance - profit_24h
    if starting_balance_24h <= 0:
        starting_balance_24h = 10000.00
    roi_daily = (profit_24h / starting_balance_24h) * 100

    starting_balance_7d = current_balance - profit_7d
    if starting_balance_7d <= 0:
        starting_balance_7d = 10000.00
    roi_weekly = (profit_7d / starting_balance_7d) * 100
    
    # Build Equity Curve
    equity_curve = [{"index": 0, "time": "Start", "profit": 0.0, "ticket": 0}]
    cumulative = 0.0
    for idx, t in enumerate(trades):
        cumulative += (t["profit_cash"] or 0.0)
        equity_curve.append({
            "index": idx + 1,
            "time": t["close_time"].split("T")[0] if "T" in t["close_time"] else t["close_time"],
            "profit": round(cumulative, 2),
            "ticket": t["ticket"]
        })
        
    return {
        "metrics": {
            "total_trades": total_trades,
            "win_rate": round(win_rate, 2),
            "total_profit": round(total_profit, 2),
            "profit_factor": round(profit_factor, 2),
            "avg_win": round(avg_win, 2),
            "avg_loss": round(avg_loss, 2),
            "win_count": win_count,
            "loss_count": loss_count,
            "roi_total": round(roi_total, 2),
            "roi_daily": round(roi_daily, 2),
            "roi_weekly": round(roi_weekly, 2),
            "profit_24h": round(profit_24h, 2),
            "profit_7d": round(profit_7d, 2)
        },
        "trades_history": trades[::-1],  # Return newest trades first
        "equity_curve": equity_curve
    }

# --- SELF TEST ---
if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    print("🧪 Running performance_logger self-test...")
    init_db()
    
    # Insert test trades
    test_ticket_1 = 123456
    test_ticket_2 = 123457
    
    log_open_trade(
        ticket=test_ticket_1,
        symbol="XAUUSD",
        trade_type="BUY",
        open_price=2300.50,
        volume=0.05,
        strategy_used="STRUCTURAL (AI)",
        confidence=85,
        reason="H1 Support breakout confirmation"
    )
    
    log_open_trade(
        ticket=test_ticket_2,
        symbol="XAUUSD",
        trade_type="SELL",
        open_price=2310.00,
        volume=0.02,
        strategy_used="ATR DYNAMIC",
        confidence=78,
        reason="DXY strength resistance rejection"
    )
    
    # Log closes manually
    log_close_trade(
        ticket=test_ticket_1,
        close_price=2315.50,
        close_time=(datetime.datetime.now() - datetime.timedelta(minutes=30)).isoformat(),
        profit_cash=750.00,
        profit_points=1500,
        close_reason="AI_TRIGGER"
    )
    
    log_close_trade(
        ticket=test_ticket_2,
        close_price=2312.00,
        close_time=datetime.datetime.now().isoformat(),
        profit_cash=-40.00,
        profit_points=-200,
        close_reason="SL"
    )
    
    # Calculate and output metrics
    metrics_data = get_performance_metrics()
    import json
    print("\n📈 Metrics Results:")
    print(json.dumps(metrics_data["metrics"], indent=4))
    print("\n📈 Equity Curve:")
    print(json.dumps(metrics_data["equity_curve"], indent=4))
    
    # Clean up test records
    conn = get_db_connection()
    c = conn.cursor()
    c.execute("DELETE FROM trades WHERE ticket IN (?, ?)", (test_ticket_1, test_ticket_2))
    conn.commit()
    conn.close()
    print("\n🧹 Cleaned up test trades from database.")
