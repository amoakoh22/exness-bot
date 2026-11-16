import time
import sys
import statistics
import MetaTrader5 as mt5
from trade_executor import close_position, STOP_LOSS_PIPS, calculate_atr, MAGIC_NUMBER
from vpa_brain import get_vpa_analysis

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

# Monitor configuration defaults
MONITOR_INTERVAL = 30  # seconds between checks
VOLUME_MULTIPLIER_STRONG = 2.0  # high volume relative to average considered 'strong'
VOLUME_MULTIPLIER_ULTRA = 3.0   # ultra-high volume (stopping-volume)
SPREAD_MULTIPLIER_WIDE = 1.5
SPREAD_MULTIPLIER_NARROW = 0.5
LOOKBACK_BARS = 6  # number of bars to compute averages
TIMEFRAME = mt5.TIMEFRAME_M30  # analyze 30m bars by default


def _get_recent_bars(symbol, timeframe=TIMEFRAME, lookback=LOOKBACK_BARS):
    now = int(time.time())
    bars = mt5.copy_rates_from(symbol, timeframe, now, lookback)
    if bars is None or len(bars) < 2:
        return None
    return bars


def _vpa_conditions_for_close(pos, bars):
    """Return (should_close:bool, reason:str) using VPA-inspired checks."""
    # pos: position object from mt5.positions_get
    # bars: array of rate dicts (each has open, high, low, close, tick_volume)
    recent = bars[-1]
    prev = bars[:-1]

    avg_volume = statistics.mean([b['tick_volume'] for b in prev]) if prev else 0
    avg_spread = statistics.mean([(b['high'] - b['low']) for b in prev]) if prev else 0

    last_volume = recent['tick_volume']
    last_spread = recent['high'] - recent['low']
    last_is_down = recent['close'] < recent['open']
    last_is_up = recent['close'] > recent['open']

    # BUY positions: close on signs of strong opposite pressure
    if pos.type == mt5.ORDER_TYPE_BUY or pos.type == mt5.POSITION_TYPE_BUY:
        # Wide spread down + high volume => weakness
        if last_is_down and last_volume > avg_volume * VOLUME_MULTIPLIER_STRONG and last_spread > avg_spread * SPREAD_MULTIPLIER_WIDE:
            return True, "Wide down spread + High volume (weakness)"
        # Narrow spread + ultra-high volume = stopping volume => reversal impending
        if last_spread < avg_spread * SPREAD_MULTIPLIER_NARROW and last_volume > avg_volume * VOLUME_MULTIPLIER_ULTRA:
            return True, "Narrow spread + Ultra-high volume (stopping volume)"

    # SELL positions: symmetric logic
    if pos.type == mt5.ORDER_TYPE_SELL or pos.type == mt5.POSITION_TYPE_SELL:
        if last_is_up and last_volume > avg_volume * VOLUME_MULTIPLIER_STRONG and last_spread > avg_spread * SPREAD_MULTIPLIER_WIDE:
            return True, "Wide up spread + High volume (weakness for sellers)"
        if last_spread < avg_spread * SPREAD_MULTIPLIER_NARROW and last_volume > avg_volume * VOLUME_MULTIPLIER_ULTRA:
            return True, "Narrow spread + Ultra-high volume (stopping volume)"

    return False, "No VPA trigger"


def monitor_position(ticket=None, symbol=None, max_checks=0, interval=MONITOR_INTERVAL, use_ai=True, dry_run=True, test_mode=False, test_scenario='vpa_close'):
    """Monitor a given position (by ticket or symbol) and close it when exit conditions are met.

    - If ticket is provided it'll monitor that specific position; otherwise monitors first open position for symbol.
    - max_checks=0 => run until closed or manually stopped.
    - use_ai: when True, poll get_vpa_analysis() and close on opposite signal with confidence >=75.
    - dry_run=True prevents actual order sends and only simulates closes.
    - test_mode=True injects a mock position and synthetic bars for testing. test_scenario chooses which trigger to simulate:
        - 'vpa_close' : creates a BUY position and last bar shows wide down spread + high volume -> VPA close
        - 'ai_close'  : creates a BUY position and AI returns SELL with high confidence -> AI-triggered close
    """
    checks = 0
    print(f"Starting monitor: ticket={ticket}, symbol={symbol}, interval={interval}s, dry_run={dry_run}, test_mode={test_mode}, test_scenario={test_scenario}")

    # Test-mode: create a mock position and synthetic bars
    if test_mode:
        class _MockPos:
            def __init__(self, ticket, sym, side, volume=0.01, price_open=1000.0):
                self.ticket = ticket
                self.symbol = sym
                # mt5 uses 0 for buy, 1 for sell
                self.type = 0 if side == 'BUY' else 1
                self.volume = volume
                self.price_open = price_open
                self.sl = STOP_LOSS_PIPS
        # Choose a fake symbol
        test_symbol = symbol or globals().get('SYMBOL', 'TEST')
        mock_pos = _MockPos(ticket or 999999, test_symbol, 'BUY', volume=0.01, price_open=90650.0)

        # Synthetic bars: create previous bars with normal volume/spread, and last bar to simulate trigger
        def _make_bar(open_p, high, low, close, vol):
            return {'open': open_p, 'high': high, 'low': low, 'close': close, 'tick_volume': vol}

        normal_bars = [ _make_bar(90600,90620,90580,90610,100) for _ in range(LOOKBACK_BARS-1) ]

        if test_scenario == 'vpa_close':
            # last bar: wide down spread + high volume
            last = _make_bar(90660,90700,90500,90520,400)
        elif test_scenario == 'ai_close':
            # last bar: neutral
            last = _make_bar(90650,90680,90640,90670,90)
        else:
            last = _make_bar(90650,90680,90640,90670,90)

        bars = normal_bars + [last]

        # Enter a short loop simulating checks
        while True:
            pos = mock_pos
            print(f"[TEST MODE] Monitoring mock position ticket={pos.ticket}, symbol={pos.symbol}, type={'BUY' if pos.type==0 else 'SELL'}")

            should_close, reason = _vpa_conditions_for_close(pos, bars)
            print(f"[TEST MODE] VPA check -> should_close={should_close}, reason={reason}")
            if should_close:
                print(f"[TEST MODE] VPA trigger: closing position due to {reason}")
                return close_position(pos.ticket, dry_run=dry_run)

            # AI-based check
            if use_ai and checks % 1 == 0:
                print("[TEST MODE] Polling AI (mocked)...")
                if test_scenario == 'ai_close':
                    # Mock an opposing AI signal
                    ai_action = 'SELL'
                    ai_conf = 85
                else:
                    ai_action = 'BUY'
                    ai_conf = 20

                print(f"[TEST MODE] AI decision (mock): {ai_action} (conf={ai_conf})")
                if ai_conf >= 75:
                    if (pos.type == mt5.ORDER_TYPE_BUY and ai_action == 'SELL') or (pos.type == mt5.ORDER_TYPE_SELL and ai_action == 'BUY'):
                        print("[TEST MODE] AI indicates opposite action — closing position.")
                        return close_position(pos.ticket, dry_run=dry_run)

            checks += 1
            if max_checks and checks >= max_checks:
                print("[TEST MODE] Reached max checks; exiting monitor.")
                return

            time.sleep(interval)

    # --- Normal runtime path ---
    while True:
        # locate position
        if ticket is not None:
            pos_list = mt5.positions_get(ticket=ticket)
        elif symbol is not None:
            pos_list = mt5.positions_get(symbol=symbol)
        else:
            print("No ticket or symbol provided to monitor.")
            return

        if not pos_list:
            print("Position no longer exists. Exiting monitor.")
            return

        pos = pos_list[0]
        print(f"Monitoring position ticket={pos.ticket}, type={'BUY' if pos.type==0 else 'SELL'}, volume={pos.volume}")

        # 1) VPA-based checks using recent bars
        bars = _get_recent_bars(pos.symbol)
        if bars is not None:
            should_close, reason = _vpa_conditions_for_close(pos, bars)
            print(f"VPA check -> should_close={should_close}, reason={reason}")
            if should_close:
                print(f"Trigger: closing position due to VPA reason: {reason}")
                return close_position(pos.ticket, dry_run=dry_run, close_reason="VPA_TRIGGER")
        else:
            print("Insufficient bars to run VPA checks")

        # 2) AI-based check (fresh opinion) - optional and less frequent
        if use_ai and checks % 4 == 0:  # less frequent: every 4 checks
            try:
                print("Polling AI for fresh decision...")
                ai_decision = get_vpa_analysis()
                if ai_decision and 'decision' in ai_decision:
                    ai_action = ai_decision['decision'].upper()
                    ai_conf = ai_decision.get('confidence', 0)
                    print(f"AI decision: {ai_action} (conf={ai_conf})")
                    # If AI strongly disagrees, close
                    if ai_conf >= 75:
                        if (pos.type == mt5.ORDER_TYPE_BUY and ai_action == 'SELL') or (pos.type == mt5.ORDER_TYPE_SELL and ai_action == 'BUY'):
                            print("AI indicates opposite action with high confidence — closing position.")
                            return close_position(pos.ticket, dry_run=dry_run, close_reason="AI_TRIGGER")
            except Exception as e:
                print(f"AI poll failed: {e}")

        # Load GIRI score from exported web data or fallback to direct polling
        giri_score = 0.0
        try:
            import json
            with open("web_data.json", "r") as f:
                web_data = json.load(f)
                giri_score = web_data.get("decision_data", {}).get("giri_score", 0.0)
        except Exception:
            try:
                from world_monitor_bridge import WorldMonitorBridge
                wm_bridge = WorldMonitorBridge()
                wm_data = wm_bridge.fetch_geospatial_alerts()
                giri_score, _ = wm_bridge.calculate_giri(wm_data)
            except Exception:
                giri_score = 0.0

        # Load dynamic parameters
        import os
        params = {}
        base_dir = os.path.dirname(os.path.abspath(__file__))
        params_path = os.path.join(base_dir, "agent_parameters.json")
        if os.path.exists(params_path):
            try:
                with open(params_path, "r", encoding="utf-8") as f:
                    params = json.load(f)
            except Exception:
                pass

        default_atr_mult = params.get("default_atr_multiplier", 1.5)
        giri_atr_mult = params.get("giri_atr_multiplier", 2.2)
        std_time_bars = params.get("standard_time_stop_bars", 12)
        giri_time_bars = params.get("giri_time_stop_bars", 18)

        # Adjust parameters based on GIRI score
        time_stop_bars = giri_time_bars if giri_score >= 0.6 else std_time_bars
        time_stop_limit = float(time_stop_bars * 30.0) # 30 mins per M30 bar
        breakeven_mult = giri_atr_mult if giri_score >= 0.6 else default_atr_mult

        # 3) Brent Donnelly Time-Stop Rule (Section 7): Exit if open for >= time_stop_limit mins (12 or 18 bars)
        duration_minutes = (time.time() - pos.time) / 60.0
        if duration_minutes >= time_stop_limit:
            print(f"⏳ Time-Stop triggered: Position open for {duration_minutes:.1f}m (limit: {time_stop_limit:.1f}m / {time_stop_bars} bars). Closing trade.")
            return close_position(pos.ticket, dry_run=dry_run, close_reason="TIME_STOP")

        # 4) Don Guy Breakeven Adjustment: Move SL to entry if profit exceeds +breakeven_mult * ATR
        atr = calculate_atr(pos.symbol)
        tick = mt5.symbol_info_tick(pos.symbol)
        if atr and tick:
            is_buy = (pos.type == 0 or pos.type == mt5.ORDER_TYPE_BUY)
            cur_price = tick.bid if is_buy else tick.ask
            profit = (cur_price - pos.price_open) if is_buy else (pos.price_open - cur_price)
            
            # Check if profit exceeds breakeven_mult * ATR
            if profit > breakeven_mult * atr:
                # Check if Stop Loss is not already moved to or beyond entry price
                needs_update = False
                if is_buy and pos.sl < pos.price_open:
                    needs_update = True
                elif not is_buy and (pos.sl > pos.price_open or pos.sl == 0.0):
                    needs_update = True

                if needs_update:
                    print(f"🛡️ Profit ({profit:.4f}) exceeds 1.5xATR ({1.5*atr:.4f}). Adjusting Stop Loss to Breakeven ({pos.price_open:.4f}).")
                    if not dry_run:
                        request = {
                            "action": mt5.TRADE_ACTION_SLTP,
                            "position": pos.ticket,
                            "symbol": pos.symbol,
                            "sl": pos.price_open,
                            "tp": pos.tp,
                            "magic": MAGIC_NUMBER
                        }
                        res = mt5.order_send(request)
                        if res.retcode != mt5.TRADE_RETCODE_DONE:
                            print(f"❌ Breakeven SL Update Failed: {res.comment} (Code: {res.retcode})")
                        else:
                            print("✅ Breakeven SL Updated successfully.")

        # 5) Advanced Multi-Mode Trailing Stop (Smart Trailing Manager)
        try:
            from trailing_manager import SmartTrailingManager
            trail_mode = params.get("trailing_stop_mode", "ATR")
            atr_mult = params.get("trailing_atr_multiplier", 1.5)
            trail_mgr = SmartTrailingManager(mode=trail_mode, atr_mult=atr_mult)
            trail_mgr.apply_trailing_stop(pos, dry_run=dry_run)
        except Exception as trail_err:
            print(f"⚠️ Trailing stop error: {trail_err}")

        checks += 1
        if max_checks and checks >= max_checks:
            print("Reached max checks; exiting monitor.")
            return

        time.sleep(interval)


if __name__ == '__main__':
    # Example usage when running standalone for a ticket you supply
    import sys
    if len(sys.argv) < 2:
        print('Usage: python order_monitor.py <ticket> [--live]')
    else:
        ticket = int(sys.argv[1])
        dry = '--live' not in sys.argv
        monitor_position(ticket=ticket, dry_run=dry)
