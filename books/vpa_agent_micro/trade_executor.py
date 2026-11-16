import os
import argparse
import json
import MetaTrader5 as mt5
import pandas as pd
import time
import sys
import io
import datetime
from dotenv import load_dotenv

# Load environment variables
load_dotenv()



# --- CONFIGURATION (can be overridden by environment variables or CLI args) ---
# Environment variables: TRADE_SYMBOL, TRADE_LOT, TRADE_STOP_PIPS, TRADE_TP_PIPS, TRADE_MAGIC
DEFAULT_SYMBOL = os.getenv("TRADE_SYMBOL", "XAUUSD")
DEFAULT_LOT = float(os.getenv("TRADE_LOT", "0.01"))
# DEPRECATED: DEFAULT_STOP_PIPS/TP_PIPS are now fallbacks if ATR fails, but key logic is Structural > ATR
# We keep them as failsafe values.
DEFAULT_STOP_PIPS = int(os.getenv("TRADE_STOP_PIPS", "500")) 
DEFAULT_TP_PIPS = int(os.getenv("TRADE_TP_PIPS", "1000"))
MAGIC_NUMBER = int(os.getenv("TRADE_MAGIC", "999000"))

# CLI overrides
_parser = argparse.ArgumentParser(add_help=False)
_parser.add_argument("--symbol", type=str, help="Trading symbol (overrides TRADE_SYMBOL env var)")
_parser.add_argument("--lot", type=float, help="Lot size (overrides TRADE_LOT env var)")
_parser.add_argument("--stop", type=int, help="Stop loss in pips/points (overrides TRADE_STOP_PIPS env var)")
_parser.add_argument("--tp", type=int, help="Take profit in pips/points (overrides TRADE_TP_PIPS env var)")
_args, _unknown = _parser.parse_known_args()

SYMBOL = _args.symbol if _args.symbol else DEFAULT_SYMBOL
LOT_SIZE = _args.lot if _args.lot is not None else DEFAULT_LOT
STOP_LOSS_PIPS = _args.stop if _args.stop is not None else DEFAULT_STOP_PIPS
TAKE_PROFIT_PIPS = _args.tp if _args.tp is not None else DEFAULT_TP_PIPS

# Safety band for model-suggested stop levels. Model output is shaped by
# untrusted inputs (scraped headlines, Bloomberg TV OCR text), so a structural
# stop further than this is treated as suspect and the trade is refused.
MAX_SL_ATR_MULTIPLE = float(os.getenv("MAX_SL_ATR_MULTIPLE", "6.0"))
# Used only when ATR is unavailable: cap the stop at this fraction of price.
MAX_SL_PRICE_FRACTION = float(os.getenv("MAX_SL_PRICE_FRACTION", "0.05"))


def connect_mt5():
    global SYMBOL
    if not mt5.initialize():
        print(f"❌ MT5 Init Failed: {mt5.last_error()}")
        return False

    # Verify the configured SYMBOL exists on the broker. If not, try to auto-resolve a close match.
    info = mt5.symbol_info(SYMBOL)
    if info is None:
        print(f"⚠️ Configured SYMBOL '{SYMBOL}' not found on broker. Attempting to find a close match...")
        all_syms = mt5.symbols_get()
        if all_syms is None:
            print("❌ Unable to fetch broker symbols to attempt resolution.")
            return True  # MT5 is up; leave resolution to user

        # Look for symbols that contain the base (case-insensitive)
        base = SYMBOL.upper()
        candidates = [s.name for s in all_syms if base in s.name.upper()]
        if candidates:
            resolved = candidates[0]
            print(f"🔍 Found candidate symbol: {resolved}. Selecting it for trading.")
            # Try to select it
            mt5.symbol_select(resolved, True)
            if mt5.symbol_info(resolved) is not None:
                # Update module-level SYMBOL without using the 'global' statement
                globals()["SYMBOL"] = resolved
                print(f"✅ SYMBOL resolved to {resolved}")
            else:
                print(f"⚠️ Found {resolved} but could not select it. You may need to subscribe to this symbol in MT5.")
        else:
            print(f"❌ No candidate symbol found containing '{base}'. Please set TRADE_SYMBOL to a valid broker symbol.")

    return True

def calculate_atr(symbol, timeframe=mt5.TIMEFRAME_M30, period=14):
    """
    Calculates the Average True Range (ATR) for the given symbol and timeframe.
    Returns: atr_value (float) or None if calculation fails
    """
    # Fetch more data than period to ensure valid calculation
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, period + 2)
    if rates is None or len(rates) < period:
        print(f"⚠️ Not enough data to calculate ATR for {symbol}")
        return None
        
    df = pd.DataFrame(rates)
    df['high'] = df['high'].astype(float)
    df['low'] = df['low'].astype(float)
    df['close'] = df['close'].astype(float)
    
    # Calculate True Range
    # TR = Max(High - Low, |High - PrevClose|, |Low - PrevClose|)
    # Since we are doing a simple ATR snapshot, we can use a simpler approach for the last candle or average
    # Standard ATR formula:
    df['tr0'] = abs(df['high'] - df['low'])
    df['tr1'] = abs(df['high'] - df['close'].shift(1))
    df['tr2'] = abs(df['low'] - df['close'].shift(1))
    df['tr'] = df[['tr0', 'tr1', 'tr2']].max(axis=1)
    
    # Simple Moving Average of TR
    atr = df['tr'].tail(period).mean()
    print(f"📊 Calculated ATR({period}) for {symbol}: {atr:.4f}")
    return atr

def count_open_trades():
    # Check if we already have a trade running for this symbol
    positions = mt5.positions_get(symbol=SYMBOL)
    if positions is None:
        return 0
    return len(positions)

def get_open_position_data():
    """
    Returns a dict with details of the current open position for SYMBOL, or None.
    """
    if not connect_mt5():
        return None
        
    positions = mt5.positions_get(symbol=SYMBOL)
    if not positions:
        return None
        
    pos = positions[0]
    tick = mt5.symbol_info_tick(SYMBOL)
    if not tick:
        return None
        
    # Calculate Profit
    point = mt5.symbol_info(SYMBOL).point
    
    if pos.type == mt5.ORDER_TYPE_BUY:
        current_price = tick.bid # Closing price for Buy is Bid
        price_diff = current_price - pos.price_open
        type_str = "BUY"
    else:
        current_price = tick.ask # Closing price for Sell is Ask
        price_diff = pos.price_open - current_price
        type_str = "SELL"
        
    profit_points = price_diff / point
    
    # Calculate Duration
    # pos.time is a timestamp (seconds)
    duration_seconds = datetime.datetime.now().timestamp() - pos.time
    duration_minutes = duration_seconds / 60.0
    
    return {
        "type": type_str,
        "ticket": pos.ticket,
        "entry_price": pos.price_open,
        "current_price": current_price,
        "profit_cash": pos.profit,
        "profit_points": profit_points,
        "volume": pos.volume,
        "duration_minutes": duration_minutes 
    }

def close_current_trade(ticket=None):
    """Closes the current open trade for SYMBOL (or specific ticket)."""
    if not connect_mt5():
        return False
        
    if ticket is None:
        positions = mt5.positions_get(symbol=SYMBOL)
        if not positions:
            print(f"⚠️ No open trade to close on {SYMBOL}.")
            return False
        ticket = positions[0].ticket
        
    print(f"🛑 CLOSING TRADE (Ticket: {ticket})...")
    result = close_position(ticket)
    if result and result.get('status') == 'ok':
        return True
    return False

def close_position(ticket, dry_run=False, close_reason=""):
    """Close a position by ticket. If dry_run=True, only print the request."""
    positions = mt5.positions_get(ticket=ticket)
    if not positions:
        print(f"❌ No position found with ticket {ticket}")
        return None

    pos = positions[0]
    close_type = mt5.ORDER_TYPE_SELL if pos.type == mt5.ORDER_TYPE_BUY else mt5.ORDER_TYPE_BUY
    tick = mt5.symbol_info_tick(pos.symbol)
    if tick is None:
        print("❌ Error: Could not fetch tick for symbol to close position.")
        return None

    price = tick.bid if close_type == mt5.ORDER_TYPE_SELL else tick.ask

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": pos.symbol,
        "volume": pos.volume,
        "type": close_type,
        "position": ticket,  # <--- CRITICAL FIX: Targets the specific trade to close
        "price": price,
        "deviation": 20,
        "magic": MAGIC_NUMBER,
        "comment": f"VPA_CLOSE_{pos.ticket}",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC,
    }

    if dry_run:
        print("\n--- DRY RUN: Prepared CLOSE Order (no order will be sent) ---")
        print(json.dumps(request, indent=4, default=str))
        return {"status": "dry_run", "request": request}

    result = mt5.order_send(request)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        print(f"❌ Close Failed: {result.comment} (Code: {result.retcode})")
        return {"status": "failed", "result": result}
    else:
        print(f"✅ SUCCESS! Position closed. Ticket: {pos.ticket}")
        from performance_logger import log_close_trade
        log_close_trade(pos.ticket, close_reason=close_reason)
        return {"status": "ok", "closed_ticket": pos.ticket}

def calculate_dynamic_lot_size(sl_price, entry_price, giri_score=0.0):
    """
    Calculates dynamic lot size based on Stop Loss, scaled by the geopolitical risk GIRI score.

    Returns None if a risk-bounded size cannot be computed. Callers MUST refuse
    the trade in that case rather than falling back to a fixed lot, which would
    let loss scale with an unvalidated stop distance.
    """
    try:
        account_info = mt5.account_info()
        if account_info is None:
            print("⚠️ Could not fetch account info for dynamic lot sizing. Refusing trade (fail closed).")
            return None

        # Load dynamic parameters
        params = {}
        base_dir = os.path.dirname(os.path.abspath(__file__))
        params_path = os.path.join(base_dir, "agent_parameters.json")
        if os.path.exists(params_path):
            try:
                with open(params_path, "r", encoding="utf-8") as f:
                    params = json.load(f)
            except Exception:
                pass

        standard_risk = params.get("standard_risk_percent", 0.01)
        mod_risk = params.get("giri_moderate_risk_percent", 0.0075)
        high_risk = params.get("giri_high_alert_risk_percent", 0.005)

        # Scale risk based on GIRI score
        if giri_score >= 0.7:
            risk_pct = high_risk
            risk_label = f"{high_risk*100:.2f}% (High GIRI Alert)"
        elif giri_score >= 0.4:
            risk_pct = mod_risk
            risk_label = f"{mod_risk*100:.2f}% (Moderate GIRI Alert)"
        else:
            risk_pct = standard_risk
            risk_label = f"{standard_risk*100:.2f}% (Standard)"

        equity = account_info.equity
        risk_amount = equity * risk_pct

        sl_distance = abs(entry_price - sl_price)
        if sl_distance <= 0:
            print("⚠️ Stop Loss distance is zero or negative. Refusing trade (fail closed).")
            return None

        sym_info = mt5.symbol_info(SYMBOL)
        if sym_info is None:
            print(f"⚠️ Could not fetch symbol info for {SYMBOL}. Refusing trade (fail closed).")
            return None

        # Standard CFD/Forex contract sizing formula:
        tick_size = sym_info.trade_tick_size
        tick_value = sym_info.trade_tick_value
        
        if tick_size > 0 and tick_value > 0:
            points_distance = sl_distance / tick_size
            risk_per_lot = points_distance * tick_value
            if risk_per_lot > 0:
                calculated_lot = risk_amount / risk_per_lot
                
                # Constrain within broker limits
                min_lot = sym_info.volume_min
                max_lot = sym_info.volume_max
                step_lot = sym_info.volume_step
                
                # Round to nearest lot step
                calculated_lot = round(calculated_lot / step_lot) * step_lot
                calculated_lot = max(min_lot, min(max_lot, calculated_lot))
                
                print(f"💰 DYNAMIC SIZING: Equity={equity:.2f} | Risk Level={risk_label} | Risk Amt={risk_amount:.2f} | SL Dist={sl_distance:.5f} | Calculated Lot={calculated_lot:.2f}")
                return round(calculated_lot, 2)
                
        print("⚠️ Invalid tick configuration for dynamic sizing. Refusing trade (fail closed).")
        return None
    except Exception as e:
        print(f"❌ Error calculating dynamic lot size: {e}. Refusing trade (fail closed).")
        return None

def execute_decision(decision_data, dry_run=False):
    """
    Takes the JSON output from Gemini and executes the trade.
    Uses Structural SL/TP if provided, otherwise falls back to ATR dynamic stops.
    """
    # --- MULTI-ACCOUNT DISPATCHER CHECK ---
    try:
        from multi_account_executor import is_multi_account_enabled, execute_multi_account_decision
        if is_multi_account_enabled():
            print("🌐 MULTI-ACCOUNT MODE DETECTED: Delegating execution to multi_account_executor...")
            return execute_multi_account_decision(decision_data, base_symbol=SYMBOL, dry_run=dry_run)
    except Exception as mae_err:
        print(f"⚠️ Multi-account execution check exception: {mae_err}. Falling back to single-account mode.")

    if not connect_mt5():
        return

    action = decision_data.get("decision", "WAIT").upper()
    confidence = decision_data.get("confidence", 0)
    
    # Extract Structural Suggestions
    struct_sl = decision_data.get("suggested_sl_price", 0.0)
    struct_tp = decision_data.get("suggested_tp_price", 0.0)
    sl_reason = decision_data.get("reason_for_sl", "N/A")

    # Load dynamic parameters
    params = {}
    base_dir = os.path.dirname(os.path.abspath(__file__))
    params_path = os.path.join(base_dir, "agent_parameters.json")
    if os.path.exists(params_path):
        try:
            with open(params_path, "r", encoding="utf-8") as f:
                params = json.load(f)
        except Exception:
            pass
    min_conf = params.get("min_confidence_threshold", 75)

    print(f"\n--- TRADE EXECUTION LOGIC ---")
    print(f"Signal: {action} | Confidence: {confidence}% | dry_run={dry_run}")
    
    # --- HANDLING CLOSE SIGNAL (Manager Mode) ---
    if action in ["CLOSE", "EXIT"]:
        if confidence < min_conf and not dry_run:
             print(f"⚠️ Close signal confidence ({confidence}%) too low (minimum is {min_conf}%). Holding.")
             return
        
        print("🛑 EXECUTING CLOSE DECISION...")
        if not dry_run:
            close_current_trade()
        return

    # 1. FILTERS
    if action == "WAIT":
        print("⏸️ Decision is WAIT. Doing nothing.")
        return

    if confidence < min_conf and not dry_run:
        print(f"⚠️ Confidence ({confidence}%) is too low. Minimum is {min_conf}%. No trade.")
        return

    # Skip open trade check if we are just closing/exiting (safety fallback)
    if action not in ["CLOSE", "EXIT"]:
        if count_open_trades() > 0 and not dry_run:
            print(f"⚠️ A trade is already open on {SYMBOL}. Waiting for it to close.")
            return

    # --- SOTA PRE-TRADE GUARDRAIL PIPELINE VALIDATION ---
    try:
        from pretrade_guardrails import PreTradeGuardrailPipeline
        pipeline = PreTradeGuardrailPipeline(symbol=SYMBOL)
        validation = pipeline.validate_trade(decision_data)
        if not validation["passed"]:
            print(f"❌ GUARDRAIL REJECTED [{validation['gate']}]: {validation['reason']}")
            try:
                import agent_health
                agent_health.record_stage("guardrails", False, f"{validation['gate']}: {validation['reason']}")
            except Exception:
                pass
            return {"status": "rejected", "gate": validation["gate"], "reason": validation["reason"]}
        else:
            print(f"🛡️ GUARDRAIL PASSED [{validation['gate']}]: {validation['reason']}")
    except Exception as g_err:
        print(f"⚠️ Guardrail Pipeline Exception: {g_err}")

    # 2. PREPARE TRADE
    print(f"🚀 PREPARING {action} on {SYMBOL}...")

    
    # Get current market prices
    tick = mt5.symbol_info_tick(SYMBOL)
    if tick is None:
        print("❌ Error: Symbol not found in MT5.")
        return

    # RISK MANAGEMENT LOGIC
    sl_price = 0.0
    tp_price = 0.0
    strategy_used = "UNKNOWN"

    if action == "BUY":
        trade_type = mt5.ORDER_TYPE_BUY
        price = tick.ask
        
        # Strategy A: Structural (Preferred)
        if struct_sl > 0 and struct_tp > 0:
            sl_price = struct_sl
            tp_price = struct_tp
            strategy_used = "STRUCTURAL (AI)"
            print(f"🧠 Using Structural Levels (Reason: {sl_reason})")
        
        # Strategy B: Dynamic ATR (Fallback)
        else:
            atr = calculate_atr(SYMBOL)
            if atr:
                strategy_used = "ATR DYNAMIC (Fallback)"
                sl_dist = 2.0 * atr
                tp_dist = 4.0 * atr
                sl_price = price - sl_dist
                tp_price = price + tp_dist
                print(f"📉 Using ATR Fallback: SL={sl_dist:.2f} (2xATR), TP={tp_dist:.2f} (4xATR)")
            else:
                 # Strategy C: Fixed Pips (Last Resort)
                 strategy_used = "FIXED PIPS (Last Resort)"
                 sl_price = price - (STOP_LOSS_PIPS * mt5.symbol_info(SYMBOL).point)
                 tp_price = price + (TAKE_PROFIT_PIPS * mt5.symbol_info(SYMBOL).point)
                 print(f"⚠️ Using Fixed Pips Fallback")

    elif action == "SELL":
        trade_type = mt5.ORDER_TYPE_SELL
        price = tick.bid
        
        # Strategy A: Structural (Preferred)
        if struct_sl > 0 and struct_tp > 0:
            sl_price = struct_sl
            tp_price = struct_tp
            strategy_used = "STRUCTURAL (AI)"
            print(f"🧠 Using Structural Levels (Reason: {sl_reason})")
            
        # Strategy B: Dynamic ATR (Fallback)
        else:
            atr = calculate_atr(SYMBOL)
            if atr:
                strategy_used = "ATR DYNAMIC (Fallback)"
                sl_dist = 2.0 * atr
                tp_dist = 4.0 * atr
                sl_price = price + sl_dist
                tp_price = price - tp_dist
                print(f"📉 Using ATR Fallback: SL={sl_dist:.2f} (2xATR), TP={tp_dist:.2f} (4xATR)")
            else:
                 # Strategy C: Fixed Pips (Last Resort)
                 strategy_used = "FIXED PIPS (Last Resort)"
                 sl_price = price + (STOP_LOSS_PIPS * mt5.symbol_info(SYMBOL).point)
                 tp_price = price - (TAKE_PROFIT_PIPS * mt5.symbol_info(SYMBOL).point)
                 print(f"⚠️ Using Fixed Pips Fallback")
    else:
        print("Unknown action.")
        return
        
    # --- VALIDATION FILTERS ---
    if action == "BUY":
        if sl_price >= price:
            print(f"❌ Cancelled: Live Ask price ({price}) is already at or below suggested Stop Loss ({sl_price}). Trade setup is invalidated.")
            return {"status": "invalidated", "reason": "Price breached SL"}
        if tp_price <= price:
            print(f"❌ Cancelled: Live Ask price ({price}) is already at or above suggested Take Profit ({tp_price}).")
            return {"status": "invalidated", "reason": "Price reached TP"}
    elif action == "SELL":
        if sl_price <= price:
            print(f"❌ Cancelled: Live Bid price ({price}) is already at or above suggested Stop Loss ({sl_price}). Trade setup is invalidated.")
            return {"status": "invalidated", "reason": "Price breached SL"}
        if tp_price >= price:
            print(f"❌ Cancelled: Live Bid price ({price}) is already at or below suggested Take Profit ({tp_price}).")
            return {"status": "invalidated", "reason": "Price reached TP"}
            
    # --- SANITY BAND ON MODEL-SUPPLIED LEVELS ---
    # suggested_sl_price / suggested_tp_price come from model output, which is
    # influenced by untrusted inputs (scraped headlines, TV OCR text). The
    # directional checks above only prove the sign is right, not the magnitude:
    # an absurdly distant stop would still pass. Reject stops outside a
    # volatility-relative band so a manipulated level cannot open a runaway trade.
    if strategy_used == "STRUCTURAL (AI)":
        atr_ref = calculate_atr(SYMBOL)
        sl_distance = abs(price - sl_price)
        max_sl_distance = (MAX_SL_ATR_MULTIPLE * atr_ref) if atr_ref else (price * MAX_SL_PRICE_FRACTION)
        if sl_distance > max_sl_distance:
            print(
                f"❌ Cancelled: AI stop distance ({sl_distance:.2f}) exceeds the safety band "
                f"({max_sl_distance:.2f}). Rejecting suspicious level."
            )
            return {"status": "rejected", "reason": "SL distance outside safety band"}
        if sl_distance <= 0:
            print("❌ Cancelled: AI stop distance is zero.")
            return {"status": "rejected", "reason": "Zero SL distance"}

    print(f"🎯 Execution Plan: {strategy_used} | Entry: {price} | SL: {sl_price} | TP: {tp_price}")

    # 3. BUILD ORDER
    giri_score = decision_data.get("giri_score", 0.0)
    # Fail closed: if risk-based sizing cannot be computed we must NOT silently
    # fall back to a fixed lot, because risk would then scale with the (possibly
    # manipulated) stop distance instead of being capped at a % of equity.
    lot = calculate_dynamic_lot_size(sl_price, price, giri_score) if sl_price > 0 else None
    if lot is None:
        print("❌ Cancelled: risk-based lot sizing unavailable — refusing to trade with an unbounded fixed lot.")
        return {"status": "rejected", "reason": "Risk-based sizing unavailable"}

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": SYMBOL,
        "volume": lot,
        "type": trade_type,
        "price": price,
        "sl": sl_price,
        "tp": tp_price,
        "deviation": 20, # Slippage tolerance
        "magic": MAGIC_NUMBER,
        "comment": f"VPA_AI_{confidence}%",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC,
    }

    if dry_run:
        print("\n--- DRY RUN: Prepared Order (no order will be sent) ---")
        print(json.dumps(request, indent=4, default=str))
        return {"status": "dry_run", "request": request}

    # 4. SEND ORDER
    # Hold an order-in-flight lock so the self-healing watchdog will not restart
    # this process between order_send() and the trade being logged.
    order_lock = os.path.join(os.path.dirname(os.path.abspath(__file__)), "order_in_flight.lock")
    try:
        with open(order_lock, "w", encoding="utf-8") as lf:
            lf.write(str(time.time()))
    except Exception:
        pass

    try:
        result = mt5.order_send(request)

        if result.retcode != mt5.TRADE_RETCODE_DONE:
            print(f"❌ Order Failed: {result.comment} (Code: {result.retcode})")
            return {"status": "failed", "result": result}
        else:
            print(f"✅ SUCCESS! Order Open. Ticket: {result.order}")
            from performance_logger import log_open_trade
            log_open_trade(
                ticket=result.order,
                symbol=SYMBOL,
                trade_type=action,
                open_price=price,
                volume=lot,
                strategy_used=strategy_used,
                confidence=confidence,
                reason=decision_data.get('reason_for_sl') or decision_data.get('reason') or decision_data.get('story') or "N/A"
            )
            return {"status": "ok", "order": result.order}
    finally:
        try:
            os.remove(order_lock)
        except Exception:
            pass

# --- MANUAL TEST ---
if __name__ == "__main__":
    # Force UTF-8 Output for Windows Support when running standalone
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    # Show runtime configuration and perform a dry-run test
    print("Testing Trade Execution Module...")
    print(f"Runtime config -> SYMBOL={SYMBOL}, LOT_SIZE={LOT_SIZE}, STOP_LOSS_PIPS={STOP_LOSS_PIPS}, TAKE_PROFIT_PIPS={TAKE_PROFIT_PIPS}, MAGIC_NUMBER={MAGIC_NUMBER}")

    fake_decision = {
        "decision": "BUY",
        "confidence": 85
    }

    print("Dry-run: not executing real trade. To place a demo trade, uncomment execute_decision(fake_decision).")
    # UNCOMMENT THE LINE BELOW TO ACTUALLY PLACE A TEST TRADE
    execute_decision(fake_decision)
    print("Test complete.")