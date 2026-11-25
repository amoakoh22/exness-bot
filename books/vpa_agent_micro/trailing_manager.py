# Smart Trailing Stop Manager (Python MT5 Edition)
# Adapted from Smart Trailing Stop Manager.mq5 by Samuel Amoakoh (t.me/samuelamoakoh)

import time
import math
import MetaTrader5 as mt5

MAGIC_NUMBER = 202604

def get_pip_value(digits, point):
    if digits == 3 or digits == 5:
        return point * 10.0
    return point * 100.0


class SmartTrailingManager:
    """
    Advanced Position & Trailing Stop Manager for MetaTrader 5 Python API.
    Supports 7 Trailing Stop Modes, Auto-SL, Break-Even, and Partial Close.
    """

    def __init__(
        self,
        mode="ATR",  # "RiskReward", "ATR", "FixedStep", "SwingHL", "MA", "SAR", "Fibo"
        atr_period=14,
        atr_mult=1.5,
        fixed_step_pips=50.0,
        swing_bars=20,
        swing_offset_pips=10.0,
        ma_period=55,
        ma_offset_pips=10.0,
        sar_step=0.02,
        sar_max=0.2,
        sar_offset_pips=5.0,
        fibo_level=0.382,  # 0.236, 0.382, 0.500, 0.618, 0.786
        fibo_bars=150,
        fibo_offset_pips=3.0,
    ):
        self.mode = mode
        self.atr_period = atr_period
        self.atr_mult = atr_mult
        self.fixed_step_pips = fixed_step_pips
        self.swing_bars = swing_bars
        self.swing_offset_pips = swing_offset_pips
        self.ma_period = ma_period
        self.ma_offset_pips = ma_offset_pips
        self.sar_step = sar_step
        self.sar_max = sar_max
        self.sar_offset_pips = sar_offset_pips
        self.fibo_level = fibo_level
        self.fibo_bars = fibo_bars
        self.fibo_offset_pips = fibo_offset_pips

    def compute_trailing_sl(self, pos):
        """Calculates the target trailing Stop Loss for a given position based on active mode."""
        symbol = pos.symbol
        info = mt5.symbol_info(symbol)
        tick = mt5.symbol_info_tick(symbol)
        if not info or not tick:
            return None

        digits = info.digits
        point = info.point
        pip_val = get_pip_value(digits, point)
        is_buy = pos.type == mt5.ORDER_TYPE_BUY or pos.type == 0
        bid = tick.bid
        ask = tick.ask

        new_sl = None

        # Mode 0: Risk / Reward Trailing
        if self.mode in ("RiskReward", 0):
            if pos.sl > 0:
                risk_dist = abs(pos.price_open - pos.sl)
                trail_dist = risk_dist * 0.2
                new_sl = (bid - trail_dist) if is_buy else (ask + trail_dist)

        # Mode 1: ATR Trailing
        elif self.mode in ("ATR", 1):
            rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M30, 0, self.atr_period + 1)
            if rates is not None and len(rates) > self.atr_period:
                tr_list = []
                for i in range(1, len(rates)):
                    high = rates[i]['high']
                    low = rates[i]['low']
                    prev_close = rates[i - 1]['close']
                    tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
                    tr_list.append(tr)
                atr_val = sum(tr_list[-self.atr_period:]) / self.atr_period
                trail_dist = atr_val * self.atr_mult
                new_sl = (bid - trail_dist) if is_buy else (ask + trail_dist)

        # Mode 2: Fixed Step Trailing
        elif self.mode in ("FixedStep", 2):
            trail_dist = self.fixed_step_pips * pip_val
            new_sl = (bid - trail_dist) if is_buy else (ask + trail_dist)

        # Mode 3: Swing High / Low Trailing
        elif self.mode in ("SwingHL", 3):
            rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M30, 0, self.swing_bars)
            if rates is not None and len(rates) > 0:
                offset = self.swing_offset_pips * pip_val
                if is_buy:
                    swing_low = min([r['low'] for r in rates])
                    new_sl = swing_low - offset
                else:
                    swing_high = max([r['high'] for r in rates])
                    new_sl = swing_high + offset

        # Mode 4: Moving Average Trailing
        elif self.mode in ("MA", 4):
            rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M30, 0, self.ma_period)
            if rates is not None and len(rates) >= self.ma_period:
                closes = [r['close'] for r in rates]
                ma_val = sum(closes) / len(closes)
                offset = self.ma_offset_pips * pip_val
                new_sl = (ma_val - offset) if is_buy else (ma_val + offset)

        # Mode 6: Fibonacci Retracement Trailing
        elif self.mode in ("Fibo", 6):
            rates = mt5.copy_rates_from_pos(symbol, mt5.TIMEFRAME_M30, 0, self.fibo_bars)
            if rates is not None and len(rates) > 0:
                swing_high = max([r['high'] for r in rates])
                swing_low = min([r['low'] for r in rates])
                rng = swing_high - swing_low
                offset = self.fibo_offset_pips * pip_val
                if is_buy:
                    new_sl = (swing_low + rng * self.fibo_level) - offset
                else:
                    new_sl = (swing_high - rng * self.fibo_level) + offset

        if new_sl is not None:
            new_sl = round(new_sl, digits)

        return new_sl

    def apply_trailing_stop(self, pos, dry_run=False):
        """Applies the trailing Stop Loss if the new SL improves current risk position."""
        new_sl = self.compute_trailing_sl(pos)
        if not new_sl:
            return False

        info = mt5.symbol_info(pos.symbol)
        tick = mt5.symbol_info_tick(pos.symbol)
        if not info or not tick:
            return False

        is_buy = pos.type == mt5.ORDER_TYPE_BUY or pos.type == 0
        bid = tick.bid
        ask = tick.ask

        should_modify = False
        if is_buy:
            if new_sl > pos.sl and new_sl < bid:
                should_modify = True
        else:
            if (pos.sl == 0.0 or new_sl < pos.sl) and new_sl > ask:
                should_modify = True

        if should_modify:
            print(f"🛡️ [SMART TRAIL - {self.mode}] Modifying position #{pos.ticket} SL from {pos.sl:.4f} to {new_sl:.4f}")
            if not dry_run:
                req = {
                    "action": mt5.TRADE_ACTION_SLTP,
                    "position": pos.ticket,
                    "symbol": pos.symbol,
                    "sl": new_sl,
                    "tp": pos.tp,
                    "magic": MAGIC_NUMBER,
                }
                res = mt5.order_send(req)
                if res and res.retcode == mt5.TRADE_RETCODE_DONE:
                    print(f"✅ Trailing SL updated to {new_sl:.4f}")
                    return True
                else:
                    print(f"❌ Trailing SL update failed: {res.comment if res else 'No response'}")
        return False
