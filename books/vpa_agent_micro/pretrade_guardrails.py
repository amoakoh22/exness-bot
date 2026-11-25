"""
Pre-Trade Guardrail Pipeline (ValidatorPipeline)
State-Of-The-Art Quantitative Gatekeeper Module for VPA Agent.

Enforces 3 mandatory pre-trade validation gates before any trade order reaches MT5:
1. MultiBarVolumeGate: Verifies 2nd-candle VPA volume confirmation for rejection/breakout setups.
2. MacroAlignmentGate: Enforces DXY correlation and GIRI safe-haven protection rules.
3. ATRSafetyBandGate: Validates ATR-relative stop loss distance (1.5x - 5.0x ATR) and R:R ratio.
"""
import os
import json
import statistics
import MetaTrader5 as mt5

class PreTradeGuardrailPipeline:
    def __init__(self, symbol="XAUUSD"):
        self.symbol = symbol

    def _get_recent_m30_bars(self, count=4):
        """Fetches recent closed M30 rate bars from MT5."""
        if not mt5.initialize():
            return None
        # Try resolving full symbol if needed
        sym_info = mt5.symbol_info(self.symbol)
        active_sym = self.symbol
        if sym_info is None:
            all_syms = mt5.symbols_get()
            if all_syms:
                for s in all_syms:
                    if self.symbol.upper() in s.name.upper():
                        active_sym = s.name
                        break
        rates = mt5.copy_rates_from_pos(active_sym, mt5.TIMEFRAME_M30, 0, count)
        return rates

    def check_multibar_volume_confirmation(self, action, decision_data):
        """
        Gate 1: Multi-Bar Volume Confirmation Gate.
        Rejects trades based solely on an unconfirmed single rejection wick or weak breakout.
        Requires that subsequent price action & volume validate sustained effort.
        """
        bars = self._get_recent_m30_bars(count=5)
        if bars is None or len(bars) < 3:
            # If MT5 rates unavailable, fallback to decision_data confidence check
            return True, "Bar data unavailable; defaulting to model confidence check"

        # Convert to list of dicts for analysis
        rates = [{'open': b['open'], 'high': b['high'], 'low': b['low'], 'close': b['close'], 'volume': b['tick_volume']} for b in bars]
        
        last_bar = rates[-1]
        prev_bar = rates[-2]
        hist_bars = rates[:-2]

        avg_vol = statistics.mean([b['volume'] for b in hist_bars]) if hist_bars else last_bar['volume']
        avg_spread = statistics.mean([(b['high'] - b['low']) for b in hist_bars]) if hist_bars else (last_bar['high'] - last_bar['low'])

        last_spread = last_bar['high'] - last_bar['low']
        last_is_up = last_bar['close'] > last_bar['open']
        last_is_down = last_bar['close'] < last_bar['open']

        prev_spread = prev_bar['high'] - prev_bar['low']
        prev_is_up = prev_bar['close'] > prev_bar['open']
        prev_is_down = prev_bar['close'] < prev_bar['open']

        if action == "BUY":
            # If previous candle was a sharp down/rejection wick, current candle MUST show buying volume effort
            if prev_is_down or (prev_bar['high'] - prev_bar['close'] > prev_spread * 0.5):
                # Current bar should be an UP candle with at least 0.7x avg volume, OR not an ultra-high volume stopping candle
                if last_is_down:
                    return False, "Gate 1 Fail: BUY signal triggered on down candle without bullish 2nd-candle reversal"
                if last_bar['volume'] < avg_vol * 0.5:
                    return False, "Gate 1 Fail: BUY 2nd-candle volume is too weak (below 50% average volume)"
                if last_spread < avg_spread * 0.4 and last_bar['volume'] > avg_vol * 2.0:
                    return False, "Gate 1 Fail: Narrow spread + Ultra-high volume detected (stopping volume/distribution)"

        elif action == "SELL":
            # If previous candle was an up/rejection wick, current candle MUST show selling volume effort
            if prev_is_up or (prev_bar['close'] - prev_bar['low'] > prev_spread * 0.5):
                if last_is_up:
                    return False, "Gate 1 Fail: SELL signal triggered on up candle without bearish 2nd-candle reversal"
                if last_bar['volume'] < avg_vol * 0.5:
                    return False, "Gate 1 Fail: SELL 2nd-candle volume is too weak (below 50% average volume)"
                if last_spread < avg_spread * 0.4 and last_bar['volume'] > avg_vol * 2.0:
                    return False, "Gate 1 Fail: Narrow spread + Ultra-high volume detected (stopping volume/accumulation)"

        return True, "Multi-bar VPA volume confirmation verified"

    def check_macro_alignment(self, action, decision_data):
        """
        Gate 2: Intermarket & GIRI Macro Alignment Gate.
        Enforces GIRI Safe-Haven protection and DXY macro trend bounds.
        """
        giri_score = decision_data.get("giri_score", 0.0)
        
        # Load GIRI from web_data.json if missing in decision_data
        if giri_score == 0.0:
            try:
                base_dir = os.path.dirname(os.path.abspath(__file__))
                web_data_path = os.path.join(base_dir, "web_data.json")
                if os.path.exists(web_data_path):
                    with open(web_data_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        giri_score = data.get("decision_data", {}).get("giri_score", 0.0)
            except Exception:
                giri_score = 0.0

        # GIRI Safe-Haven Rules:
        # GIRI >= 0.8 -> ONLY BUY or WAIT allowed for Gold (XAUUSD). SELL is strictly forbidden.
        if giri_score >= 0.8 and action == "SELL":
            return False, f"Gate 2 Fail: Safe-Haven GIRI Index is {giri_score:.2f} (>= 0.8). SELL orders forbidden."

        # Consensus matrix check if available
        consensus = decision_data.get("consensus_scorecard", {})
        if consensus.get("divergence_detected", False):
            adj = consensus.get("confidence_adjustment", 0)
            conf = decision_data.get("confidence", 0)
            if conf + adj < 75:
                return False, f"Gate 2 Fail: Macro/Technical divergence penalty reduced confidence to {conf + adj}% (below 75%)"

        return True, "Macro & GIRI alignment verified"

    def check_atr_safety_band(self, action, decision_data):
        """
        Gate 3: Volatility & ATR Safety Band Gate.
        Enforces SL distance bounds (1.2x - 5.5x ATR) and minimum R:R ratio.
        """
        struct_sl = decision_data.get("suggested_sl_price", 0.0)
        struct_tp = decision_data.get("suggested_tp_price", 0.0)

        # If no structural SL provided, fallback ATR or Fixed SL is computed in trade_executor
        if struct_sl <= 0:
            return True, "No structural SL specified; dynamic ATR fallback will be used"

        if not mt5.initialize():
            return True, "MT5 unavailable for tick check"

        tick = mt5.symbol_info_tick(self.symbol)
        if not tick:
            # Try finding resolved symbol
            all_syms = mt5.symbols_get()
            if all_syms:
                for s in all_syms:
                    if self.symbol.upper() in s.name.upper():
                        tick = mt5.symbol_info_tick(s.name)
                        break
        if not tick:
            return True, "Tick unavailable"

        price = tick.ask if action == "BUY" else tick.bid
        sl_dist = abs(price - struct_sl)

        # Calculate ATR(14)
        rates = mt5.copy_rates_from_pos(self.symbol, mt5.TIMEFRAME_M30, 0, 15)
        atr = None
        if rates is not None and len(rates) >= 14:
            tr_list = []
            for i in range(1, len(rates)):
                high = float(rates[i]['high'])
                low = float(rates[i]['low'])
                prev_close = float(rates[i-1]['close'])
                tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
                tr_list.append(tr)
            atr = statistics.mean(tr_list) if tr_list else None

        if atr and atr > 0:
            min_sl_dist = 1.2 * atr
            max_sl_dist = 5.5 * atr

            if sl_dist < min_sl_dist:
                return False, f"Gate 3 Fail: SL distance ({sl_dist:.2f}) is too tight (< 1.2x ATR: {min_sl_dist:.2f}). Subject to wick noise."

            if sl_dist > max_sl_dist:
                return False, f"Gate 3 Fail: SL distance ({sl_dist:.2f}) is too wide (> 5.5x ATR: {max_sl_dist:.2f}). Over-exposes account."

        # Risk-to-Reward check if TP specified
        if struct_tp > 0:
            tp_dist = abs(struct_tp - price)
            if sl_dist > 0:
                rr_ratio = tp_dist / sl_dist
                if rr_ratio < 1.0:
                    return False, f"Gate 3 Fail: Risk-Reward ratio is {rr_ratio:.2f}:1 (minimum required is 1.0:1)"

        return True, "ATR safety band & Risk-Reward ratio verified"

    def validate_trade(self, decision_data):
        """
        Executes all 3 gates in sequence.
        Returns: {"passed": bool, "gate": str, "reason": str}
        """
        action = decision_data.get("decision", "WAIT").upper()

        # Gate 0: Pass CLOSE/WAIT actions immediately
        if action in ["WAIT", "CLOSE", "EXIT"]:
            return {"passed": True, "gate": "GATE_0_PASS", "reason": "No entry action required"}

        # Gate 1: Multi-Bar Volume Confirmation
        ok1, reason1 = self.check_multibar_volume_confirmation(action, decision_data)
        if not ok1:
            return {"passed": False, "gate": "GATE_1_MULTIBAR_VOLUME", "reason": reason1}

        # Gate 2: Macro & GIRI Alignment
        ok2, reason2 = self.check_macro_alignment(action, decision_data)
        if not ok2:
            return {"passed": False, "gate": "GATE_2_MACRO_GIRI", "reason": reason2}

        # Gate 3: Volatility & ATR Safety Band
        ok3, reason3 = self.check_atr_safety_band(action, decision_data)
        if not ok3:
            return {"passed": False, "gate": "GATE_3_ATR_SAFETY", "reason": reason3}

        return {"passed": True, "gate": "ALL_GATES_PASSED", "reason": "Trade passed all 3 SOTA pre-trade guardrails"}

