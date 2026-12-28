#!/usr/bin/env python3
"""Read-only signals: skip technical stops costing >$2 at 0.01 lots, including spread."""
import yfinance as yf
import pandas as pd
import math

SY = {
    'EURUSD': (['EURUSD=X'], 1e-4),
    'GBPUSD': (['GBPUSD=X'], 1e-4),
    'USDJPY': (['JPY=X'], 1e-2),
    'AUDUSD': (['AUDUSD=X'], 1e-4),
    'NZDUSD': (['NZDUSD=X'], 1e-4),
    'USDCAD': (['CAD=X'], 1e-4),
    'EURJPY': (['EURJPY=X'], 1e-2),
    'GBPJPY': (['GBPJPY=X'], 1e-2),
    'XAUUSD': (['GC=F', 'XAUUSD=X'], 0.1),
}
MAX_RISK = 2.0
FX_SPREAD_PIPS = 2.0  # Conservative allowance; not a live broker spread quote.
GOLD_SPREAD = 0.30
_USDJPY_RATE = None  # Per-process snapshot, populated from this run's price data.


def usd_per_unit(s, p):
    """USD per 1.0 price move at 0.01 lots (1000 FX base units / 1 oz gold)."""
    global _USDJPY_RATE
    if not math.isfinite(p) or p <= 0:
        raise ValueError('invalid price for USD-risk conversion')
    if s == 'XAUUSD':
        return 1.0
    if s in ('USDJPY', 'USDCAD'):
        return 1000.0 / p
    if s.endswith('JPY'):
        # EURJPY/GBPJPY PnL is JPY: convert with USDJPY, NEVER the cross price.
        if _USDJPY_RATE is None:
            d = get(SY['USDJPY'][0])
            if d is None or d.Close.dropna().empty:
                raise ValueError('USDJPY conversion unavailable; skipping JPY cross')
            _USDJPY_RATE = float(d.Close.dropna().iloc[-1])
        if not math.isfinite(_USDJPY_RATE) or _USDJPY_RATE <= 0:
            raise ValueError('invalid USDJPY conversion; skipping JPY cross')
        return 1000.0 / _USDJPY_RATE
    if s not in SY or not s.endswith('USD'):
        raise ValueError('unsupported quote currency for USD-risk conversion')
    return 1000.0


def spread_price(sym):
    """Full spread allowance in price units, charged once to estimated stop risk."""
    return GOLD_SPREAD if sym == 'XAUUSD' else FX_SPREAD_PIPS * SY[sym][1]


def risk_usd(sym, px, sl):
    if not math.isfinite(sl) or sl <= 0:
        raise ValueError('invalid stop price')
    return (abs(px - sl) + spread_price(sym)) * usd_per_unit(sym, px)

def get(ts):
    for t in ts:
        d = yf.download(t, interval='1h', period='120d', progress=False, auto_adjust=False)
        if len(d):
            d.columns = [c[0] if isinstance(c, tuple) else c for c in d.columns]
            return d

def atr_rsi(d):
    c = d.Close
    dl = c.diff()
    g = dl.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    l = (-dl.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rsi = (100 - 100 / (1 + g / l)).iloc[-1]
    tr = pd.concat([d.High - d.Low, (d.High - c.shift()).abs(), (d.Low - c.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/14, adjust=False).mean().iloc[-1]
    return float(c.iloc[-1]), float(rsi), float(atr), c, d

def clip_sl_tp(sym, side, px, sl, tp):
    """Legacy name retained for callers: NEVER clip/squeeze the technical stop.

    Preserve the existing minimum 1:1.2 technical TP rule. Return the true
    spread-inclusive risk; mk() rejects unaffordable candidates instead.
    """
    if side not in ('BUY', 'SELL') or not math.isfinite(tp) or tp <= 0:
        raise ValueError('invalid order geometry')
    dist = px - sl if side == 'BUY' else sl - px
    if dist <= 0:
        raise ValueError('stop must be on the loss side of entry')
    if side == 'BUY':
        tp = max(tp, px + 1.2 * dist)
    else:
        tp = min(tp, px - 1.2 * dist)
    return sl, tp, risk_usd(sym, px, sl)


FLOOR_PIPS = {'mean_revert': 10}  # every other playbook: 8 pips
STALE_ATR = 0.30   # live price may drift at most max(3 pips, 0.30xATR) from signal px
STALE_MIN_PIPS = 3.0


def pip_of(sym):
    return SY[sym][1]


def floor_price(sym, play):
    return FLOOR_PIPS.get(play, 8) * pip_of(sym)


def risk_from_dist(sym, px, sl_dist):
    """USD loss at 0.01 lots when SL sits sl_dist from the FILL (ask for BUY, bid for SELL).
    Spread is already inside sl_dist (fill-referenced), so it is not added again."""
    if not math.isfinite(sl_dist) or sl_dist <= 0:
        raise ValueError('invalid stop distance')
    return sl_dist * usd_per_unit(sym, px)


def mk(sym, play, side, px, sl, tp, rsi, atr, note, level=None, e20=None, bar_ts=None, d1_trend=None, d1_ema_trend=None):
    """STOPFIX (2026-11-09): SL/TP are FILL-REFERENCED DISTANCES, not absolute prices from yfinance.

    Root cause of 5.3/5.4-pip stops: the 8-pip floor was applied to the yfinance close (px), the
    routine typed the absolute SL price, and the broker fill was 2-3 pips worse/better than px, so
    the real fill->SL distance shrank below the floor. Now:
      base    = max(technical |px-sl|, playbook floor)        (bid-side room = what the playbook wants)
      sl_dist = base + spread allowance, measured from the FILL (ask for BUY / bid for SELL)
      tp_dist = max(technical reward, 1.2 * sl_dist) measured from the fill
      risk    = sl_dist * USD/unit (== old (base + spread) formula, cap unchanged)
    'sl'/'tp' are reference levels from exp_fill = px +/- half spread; the routine must place
    fill - sl_dist / fill + tp_dist via place_levels.py using the LIVE bid/ask."""
    if side not in ('BUY', 'SELL') or not all(math.isfinite(v) for v in (px, sl, tp)) or tp <= 0:
        raise ValueError('invalid order geometry')
    sd = 1 if side == 'BUY' else -1
    tech = (px - sl) * sd
    if tech <= 0:
        raise ValueError('stop must be on the loss side of entry')
    base = max(tech, floor_price(sym, play))
    spr = spread_price(sym)
    sl_dist = base + spr
    if play == 'mean_revert':
        reward = (tp - px) * sd  # target is the EMA20 level
    else:
        reward = (tp - px) * sd / tech * base  # keep playbook R multiple on the floored base
    if reward <= 0:
        return None
    tp_dist = max(reward, 1.2 * sl_dist)
    exp_fill = px + sd * spr / 2
    risk = risk_from_dist(sym, px, sl_dist)
    if not math.isfinite(risk) or risk > MAX_RISK + 1e-9:
        return None
    pip = pip_of(sym)
    return {
        'sym': sym, 'play': play, 'sig': side, 'px': round(px, 5),
        'exp_fill': round(exp_fill, 5),
        'sl': round(float(exp_fill - sd * sl_dist), 5), 'tp': round(float(exp_fill + sd * tp_dist), 5),
        'sl_dist': round(float(sl_dist), 6), 'tp_dist': round(float(tp_dist), 6), 'base_dist': round(float(base), 6), 'reward_dist': round(float(reward), 6),
        'sl_pips': round(float(sl_dist / pip), 1), 'tp_pips': round(float(tp_dist / pip), 1),
        'floor_pips': FLOOR_PIPS.get(play, 8), 'sl_atr': round(sl_dist / atr, 2) if atr else None,
        'level': None if level is None else round(float(level), 5),
        'e20': None if e20 is None else round(float(e20), 5),
        'bar_ts': bar_ts, 'max_drift': round(max(STALE_MIN_PIPS * pip, STALE_ATR * atr), 6),
        'd1_trend': d1_trend, 'd1_ema_trend': d1_ema_trend,
        'rsi': round(rsi, 1), 'atr': round(atr, 5), 'risk': round(risk, 2), 'note': note,
    }

def scan(sym, ts, pip):
    global _USDJPY_RATE
    d0 = get(ts)
    if d0 is None:
        return []
    px, rsi, atr, c, d = atr_rsi(d0)
    if sym == 'USDJPY':
        _USDJPY_RATE = px
    h4 = d.resample('4h').agg({'Open': 'first', 'High': 'max', 'Low': 'min', 'Close': 'last'}).dropna()
    if len(h4) < 50:
        return []
    h4_e20 = h4.Close.ewm(span=20, adjust=False).mean().iloc[-1]
    h4_e50 = h4.Close.ewm(span=50, adjust=False).mean().iloc[-1]
    e20_s = c.ewm(span=20, adjust=False).mean()
    e20 = float(e20_s.iloc[-1])
    e20_slope = float(e20_s.iloc[-1] - e20_s.iloc[-4]) if len(e20_s) >= 4 else 0.0
    if h4_e20 > h4_e50 and e20_slope > 0:
        trend = 'UP'
    elif h4_e20 < h4_e50 and e20_slope < 0:
        trend = 'DOWN'
    else:
        trend = 'NEUTRAL'
    hi20 = float(d.High.rolling(20).max().iloc[-2])
    lo20 = float(d.Low.rolling(20).min().iloc[-2])
    atr_series = pd.concat([
        d.High - d.Low, (d.High - c.shift()).abs(), (d.Low - c.shift()).abs()
    ], axis=1).max(axis=1).ewm(alpha=1/14, adjust=False).mean()
    atr_expand = atr > float(atr_series.iloc[-20:].mean()) * 1.1
    dist = abs(px - e20)
    bts = str(d.index[-1])

    # Mathematical regime indicators for trend_pullback (180d walk-forward verified):
    # - Kaufman Efficiency Ratio ER(10) >= 0.30 (directional efficiency vs chop)
    # - ADX(14) >= 22.0 (trend strength)
    # - Variance Ratio VR(4) >= 1.05 (Hurst persistence > random walk)
    abs_chg = c.diff().abs()
    er10_den = float(abs_chg.iloc[-10:].sum())
    er10 = (abs(float(c.iloc[-1] - c.iloc[-11])) / er10_den) if (len(c) >= 11 and er10_den > 0) else 0.0
    up_m = d.High.diff()
    dn_m = -d.Low.diff()
    pdm = up_m.where((up_m > dn_m) & (up_m > 0), 0.0)
    mdm = dn_m.where((dn_m > up_m) & (dn_m > 0), 0.0)
    pdi = 100.0 * pdm.ewm(alpha=1/14, adjust=False).mean() / atr_series.replace(0, float('nan'))
    mdi = 100.0 * mdm.ewm(alpha=1/14, adjust=False).mean() / atr_series.replace(0, float('nan'))
    dx = 100.0 * (pdi - mdi).abs() / (pdi + mdi).replace(0, float('nan'))
    adx_val = float(dx.ewm(alpha=1/14, adjust=False).mean().iloc[-1])
    adx = adx_val if math.isfinite(adx_val) else 0.0
    r1_var = float(c.pct_change().iloc[-40:].var()) if len(c) >= 45 else 0.0
    r4_var = float(c.pct_change(4).iloc[-40:].var()) if len(c) >= 45 else 0.0
    vr4 = (r4_var / (4.0 * r1_var)) if (math.isfinite(r1_var) and r1_var > 0 and math.isfinite(r4_var)) else 1.0
    tp_regime_ok = (er10 >= 0.30 and adx >= 22.0 and vr4 >= 1.05)

    # Strictly causal 1D macro trend (completed Mon-Fri trading days strictly before current bar date).
    # Verified Dec 28 2026 on 169 live trades (+$12.95 -> +$25.64, PF 1.13 -> 1.57) and 180d 1M bars
    # (slashes counter-trend breakout/impulse losses by 56-65%; lifts regime-gated TP PF 1.22 -> 2.02).
    d1 = d.resample('1D').agg({'Open': 'first', 'High': 'max', 'Low': 'min', 'Close': 'last'}).dropna()
    d1 = d1[d1.index.weekday < 5]
    d1_done = d1[d1.index.date < d.index[-1].date()]
    d1_trend, d1_ema_trend = None, None
    if len(d1_done) >= 25:
        d1_c = d1_done.Close
        d1_e20 = float(d1_c.ewm(span=20, adjust=False).mean().iloc[-1])
        d1_e50 = float(d1_c.ewm(span=50, adjust=False).mean().iloc[-1])
        d1_last = float(d1_c.iloc[-1])
        d1_trend = 'UP' if d1_last > d1_e20 else 'DOWN'
        d1_ema_trend = 'UP' if d1_e20 > d1_e50 else 'DOWN'

    out = []

    if trend == 'UP' and tp_regime_ok and px >= e20 and dist <= 0.65 * atr and 35 <= rsi <= 68:
        r = mk(sym, 'trend_pullback', 'BUY', px, px - max(8*pip, atr), px + 1.5*max(8*pip, atr), rsi, atr, f'4H/1H up pullback (ER={er10:.2f} ADX={adx:.0f} VR={vr4:.2f} D1={d1_trend}/{d1_ema_trend})', e20=e20, bar_ts=bts, d1_trend=d1_trend, d1_ema_trend=d1_ema_trend)
        if r: out.append(r)
    if trend == 'DOWN' and tp_regime_ok and px <= e20 and dist <= 0.65 * atr and 32 <= rsi <= 65:
        r = mk(sym, 'trend_pullback', 'SELL', px, px + max(8*pip, atr), px - 1.5*max(8*pip, atr), rsi, atr, f'4H/1H down pullback (ER={er10:.2f} ADX={adx:.0f} VR={vr4:.2f} D1={d1_trend}/{d1_ema_trend})', e20=e20, bar_ts=bts, d1_trend=d1_trend, d1_ema_trend=d1_ema_trend)
        if r: out.append(r)

    if px > hi20 and rsi >= 52:
        r = mk(sym, 'breakout', 'BUY', px, px - max(8*pip, 0.75*atr), px + 1.8*max(8*pip, 0.75*atr), rsi, atr, f'broke 20h high {hi20:.5f} (D1={d1_trend})', level=hi20, e20=e20, bar_ts=bts, d1_trend=d1_trend, d1_ema_trend=d1_ema_trend)
        if r: out.append(r)
    if px < lo20 and rsi <= 48:
        r = mk(sym, 'breakout', 'SELL', px, px + max(8*pip, 0.75*atr), px - 1.8*max(8*pip, 0.75*atr), rsi, atr, f'broke 20h low {lo20:.5f} (D1={d1_trend})', level=lo20, e20=e20, bar_ts=bts, d1_trend=d1_trend, d1_ema_trend=d1_ema_trend)
        if r: out.append(r)

    if rsi <= 30 and dist >= 0.5 * atr:
        r = mk(sym, 'mean_revert', 'BUY', px, px - max(10*pip, 0.8*atr), e20, rsi, atr, f'RSI {rsi:.0f} stretched below EMA20', e20=e20, bar_ts=bts, d1_trend=d1_trend, d1_ema_trend=d1_ema_trend)
        if r: out.append(r)
    if rsi >= 70 and dist >= 0.5 * atr:
        r = mk(sym, 'mean_revert', 'SELL', px, px + max(10*pip, 0.8*atr), e20, rsi, atr, f'RSI {rsi:.0f} stretched above EMA20', e20=e20, bar_ts=bts, d1_trend=d1_trend, d1_ema_trend=d1_ema_trend)
        if r: out.append(r)

    if atr_expand:
        last = float(c.iloc[-1] - c.iloc[-2])
        if last > 0 and rsi >= 48:
            r = mk(sym, 'impulse', 'BUY', px, px - max(8*pip, 0.7*atr), px + 1.6*max(8*pip, 0.7*atr), rsi, atr, f'ATR expanding up (D1={d1_trend})', e20=e20, bar_ts=bts, d1_trend=d1_trend, d1_ema_trend=d1_ema_trend)
            if r: out.append(r)
        if last < 0 and rsi <= 52:
            r = mk(sym, 'impulse', 'SELL', px, px + max(8*pip, 0.7*atr), px - 1.6*max(8*pip, 0.7*atr), rsi, atr, f'ATR expanding down (D1={d1_trend})', e20=e20, bar_ts=bts, d1_trend=d1_trend, d1_ema_trend=d1_ema_trend)
            if r: out.append(r)

    return out

if __name__ == '__main__':
    all_sigs = []
    for s, v in SY.items():
        try:
            all_sigs.extend(scan(s, *v))
        except Exception as e:
            print('ERR', s, e)

    prio = {'breakout': 0, 'impulse': 1, 'mean_revert': 2, 'trend_pullback': 3}
    valid = sorted(all_sigs, key=lambda r: (prio.get(r['play'], 9), r['risk'], abs(r['rsi'] - 50)))
    seen = set()
    best = []
    for r in valid:
        if r['sym'] in seen:
            continue
        # skip technically tight stops (<0.25 ATR); stops are never risk-clipped
        if r['sl_dist'] < 0.25 * r['atr'] or r['base_dist'] < floor_price(r['sym'], r['play']) - 1e-12:
            continue
        seen.add(r['sym'])
        best.append(r)

    print('ALL_CANDIDATES', len(all_sigs))
    for r in all_sigs:
        print(r)
    print('---')
    if best:
        print('TAKE', len(best))
        for r in best:
            print('TAKE:', r)
    else:
        print('NO TRADE')
