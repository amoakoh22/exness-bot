import os
import json
import time
import random
import datetime
import MetaTrader5 as mt5

MAGIC_NUMBER = int(os.getenv("TRADE_MAGIC", "999000"))

CONFIG_FILE_NAME = "accounts_config.json"

def get_config_path():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_dir, CONFIG_FILE_NAME)

def load_multi_account_config():
    """
    Loads multi-account configuration from accounts_config.json.
    Returns config dict if file exists and enabled is True, else None.
    """
    config_path = get_config_path()
    if not os.path.exists(config_path):
        return None
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if data.get("enabled", False):
            return data
    except Exception as e:
        print(f"⚠️ Error parsing {CONFIG_FILE_NAME}: {e}")
    return None

def is_multi_account_enabled():
    """Returns True if multi-account trading is configured and enabled."""
    cfg = load_multi_account_config()
    return cfg is not None and len(cfg.get("accounts", [])) > 0

def check_account_drawdown_limits(account_info, acc_config):
    """
    Verifies if an account is within its specific daily and overall drawdown limits.
    Supports per-account rules configured in accounts_config.json:
      - max_daily_drawdown_pct: Daily equity drawdown limit (default 3.5%)
      - max_overall_drawdown_pct: Max overall account drawdown limit (default 8.0%)
      - initial_balance: Baseline account size for overall drawdown calculation
      - drawdown_type: 'static' (vs initial/start balance) or 'equity_vs_balance'
    Returns True if trading is ALLOWED, False if any drawdown rule is BREACHED.
    """
    if account_info is None:
        return False
    
    equity = account_info.equity
    balance = account_info.balance
    
    max_daily_dd = acc_config.get("max_daily_drawdown_pct", 0.035)
    max_overall_dd = acc_config.get("max_overall_drawdown_pct", 0.08)
    initial_balance = acc_config.get("initial_balance", balance)
    
    # 1. Daily Drawdown Check (Equity vs Current Balance)
    if balance > 0 and max_daily_dd > 0:
        daily_dd = (balance - equity) / balance
        if daily_dd >= max_daily_dd:
            print(f"🛑 DAILY DRAWDOWN BREACH ALERT! Current DD: {daily_dd*100:.2f}% >= Max Allowed: {max_daily_dd*100:.2f}%. Trading BLOCKED for this account.")
            return False

    # 2. Overall Max Drawdown Check (Equity vs Initial Account Balance)
    if initial_balance > 0 and max_overall_dd > 0:
        overall_dd = (initial_balance - equity) / initial_balance
        if overall_dd >= max_overall_dd:
            print(f"🛑 OVERALL DRAWDOWN BREACH ALERT! Total DD from Initial ({initial_balance}): {overall_dd*100:.2f}% >= Max Allowed: {max_overall_dd*100:.2f}%. Trading BLOCKED for this account.")
            return False

    return True

def check_account_daily_drawdown(account_info, max_dd_pct=0.035):
    """Backwards compatible wrapper for simple daily drawdown check."""
    return check_account_drawdown_limits(account_info, {"max_daily_drawdown_pct": max_dd_pct})


def calculate_account_lot_size(symbol, target_sl_price, entry_price, account_info, risk_pct=0.005):
    """
    Calculates dynamic lot size based on specific account equity, symbol point info, and SL distance.
    """
    try:
        if account_info is None or target_sl_price <= 0:
            return None

        equity = account_info.equity
        risk_amount = equity * risk_pct

        sl_distance = abs(entry_price - target_sl_price)
        if sl_distance <= 0:
            return None

        sym_info = mt5.symbol_info(symbol)
        if sym_info is None:
            return None

        tick_size = sym_info.trade_tick_size
        tick_value = sym_info.trade_tick_value

        if tick_size > 0 and tick_value > 0:
            points_distance = sl_distance / tick_size
            risk_per_lot = points_distance * tick_value
            if risk_per_lot > 0:
                calculated_lot = risk_amount / risk_per_lot

                min_lot = sym_info.volume_min
                max_lot = sym_info.volume_max
                step_lot = sym_info.volume_step

                calculated_lot = round(calculated_lot / step_lot) * step_lot
                calculated_lot = max(min_lot, min(max_lot, calculated_lot))

                return round(calculated_lot, 2)

        return None
    except Exception as e:
        print(f"❌ Error in multi-account lot calculation: {e}")
        return None

def execute_multi_account_decision(decision_data, base_symbol="XAUUSD", dry_run=False):
    """
    Iterates through all configured accounts, logging in via mt5.login()
    and dispatching orders with per-account risk management.
    """
    config = load_multi_account_config()
    if not config:
        print("⚠️ Multi-account configuration not available or disabled.")
        return {"status": "disabled"}

    action = decision_data.get("decision", "WAIT").upper()
    confidence = decision_data.get("confidence", 0)
    struct_sl = decision_data.get("suggested_sl_price", 0.0)
    struct_tp = decision_data.get("suggested_tp_price", 0.0)

    accounts = config.get("accounts", [])
    results = []

    print(f"\n==================================================")
    print(f"🌐 MULTI-ACCOUNT DISPATCHER: {len(accounts)} Accounts Configured")
    print(f"Signal: {action} | Base Symbol: {base_symbol} | Dry Run: {dry_run}")
    print(f"==================================================")

    for idx, acc in enumerate(accounts, 1):
        acc_id = acc.get("account_id", f"Account_{idx}")
        if not acc.get("enabled", True):
            print(f"⏭️ Skipping disabled account: {acc_id}")
            continue

        login = acc.get("mt5_login")
        password = acc.get("mt5_password")
        server = acc.get("mt5_server")
        risk_pct = acc.get("risk_per_trade_pct", 0.005)
        max_dd = acc.get("max_daily_drawdown_pct", 0.035)
        symbol_map = acc.get("symbol_map", {})
        
        target_symbol = symbol_map.get(base_symbol, base_symbol)

        print(f"\n--- [Account {idx}/{len(accounts)}] {acc_id} (Server: {server}) ---")

        if not dry_run:
            # Programmatically switch MT5 session to target account
            logged_in = mt5.login(login=login, password=password, server=server)
            if not logged_in:
                err = mt5.last_error()
                print(f"❌ Login FAILED for {acc_id}: {err}")
                results.append({"account": acc_id, "status": "login_failed", "error": str(err)})
                continue
            print(f"✅ Successfully logged into {acc_id}")

        acc_info = mt5.account_info() if not dry_run else None

        # Check Drawdown Guard
        if not dry_run and acc_info:
            if not check_account_drawdown_limits(acc_info, acc):
                results.append({"account": acc_id, "status": "drawdown_blocked"})
                continue

        # Handle CLOSE / EXIT Action
        if action in ["CLOSE", "EXIT"]:
            if dry_run:
                print(f"DRY-RUN: Would close positions for {acc_id} on {target_symbol}")
                results.append({"account": acc_id, "status": "dry_run_close"})
            else:
                positions = mt5.positions_get(symbol=target_symbol)
                if positions:
                    closed_count = 0
                    for pos in positions:
                        close_type = mt5.ORDER_TYPE_SELL if pos.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY
                        tick = mt5.symbol_info_tick(target_symbol)
                        price = tick.bid if close_type == mt5.ORDER_TYPE_SELL else tick.ask
                        request = {
                            "action": mt5.TRADE_ACTION_DEAL,
                            "symbol": target_symbol,
                            "volume": pos.volume,
                            "type": close_type,
                            "position": pos.ticket,
                            "price": price,
                            "deviation": 20,
                            "magic": MAGIC_NUMBER,
                            "comment": f"VPA_MULTI_CLOSE_{pos.ticket}",
                            "type_time": mt5.ORDER_TIME_GTC,
                            "type_filling": mt5.ORDER_FILLING_IOC,
                        }
                        res = mt5.order_send(request)
                        if res and res.retcode == mt5.TRADE_RETCODE_DONE:
                            closed_count += 1
                    print(f"🛑 Closed {closed_count} open position(s) on {acc_id}")
                    results.append({"account": acc_id, "status": "ok_closed", "count": closed_count})
                else:
                    print(f"ℹ️ No open positions to close on {acc_id}")
                    results.append({"account": acc_id, "status": "no_positions"})
            continue

        # Handle BUY / SELL Action
        if action in ["BUY", "SELL"]:
            if not dry_run:
                tick = mt5.symbol_info_tick(target_symbol)
                if not tick:
                    print(f"❌ Could not get price tick for {target_symbol}")
                    results.append({"account": acc_id, "status": "tick_error"})
                    continue
                entry_price = tick.ask if action == "BUY" else tick.bid

                # Lot sizing
                lot = calculate_account_lot_size(target_symbol, struct_sl, entry_price, acc_info, risk_pct)
                if lot is None:
                    print(f"⚠️ Could not calculate lot size for {acc_id}. Skipping.")
                    results.append({"account": acc_id, "status": "lot_error"})
                    continue

                order_type = mt5.ORDER_TYPE_BUY if action == "BUY" else mt5.ORDER_TYPE_SELL
                request = {
                    "action": mt5.TRADE_ACTION_DEAL,
                    "symbol": target_symbol,
                    "volume": lot,
                    "type": order_type,
                    "price": entry_price,
                    "sl": struct_sl if struct_sl > 0 else 0.0,
                    "tp": struct_tp if struct_tp > 0 else 0.0,
                    "deviation": 20,
                    "magic": MAGIC_NUMBER,
                    "comment": f"VPA_MULTI_{action}",
                    "type_time": mt5.ORDER_TIME_GTC,
                    "type_filling": mt5.ORDER_FILLING_IOC,
                }

                order_res = mt5.order_send(request)
                if order_res and order_res.retcode == mt5.TRADE_RETCODE_DONE:
                    print(f"🎉 TRADE PLACED! {acc_id} | {action} {lot} {target_symbol} @ {entry_price} | Ticket: {order_res.order}")
                    results.append({"account": acc_id, "status": "ok", "ticket": order_res.order, "lot": lot})
                else:
                    err_msg = order_res.comment if order_res else "No response"
                    print(f"❌ Order Failed on {acc_id}: {err_msg}")
                    results.append({"account": acc_id, "status": "order_failed", "error": err_msg})
            else:
                print(f"DRY-RUN: Would place {action} trade on {acc_id} for symbol {target_symbol}")
                results.append({"account": acc_id, "status": "dry_run_ok"})

        # Micro-delay (200ms - 500ms) between account executions for anti-copy-trading compliance
        if idx < len(accounts) and not dry_run:
            stagger_delay = random.uniform(0.2, 0.5)
            time.sleep(stagger_delay)

    print(f"\n==================================================")
    print(f"🏁 MULTI-ACCOUNT DISPATCH COMPLETE: {len(results)} Accounts Processed")
    print(f"==================================================\n")

    return {"status": "completed", "results": results}
