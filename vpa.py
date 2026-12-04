#!/usr/bin/env python3
"""VPA (Volume Price Analysis, Wyckoff/Coulling-style) signal module for Boom.

Source: Dukascopy 1H BID candles incl. `volume` (dukascopy_python, ~1-3 s/symbol, fetched in
parallel, <15 s total). Dukascopy's candle volume is a feed-activity (tick-volume style) measure -
the same kind of proxy Coulling uses for FX. yfinance FX volume is always 0 (checked 2026-11-10).
Signal bar = last COMPLETED 1H bar; entry reference px = last 1-minute close (live price).
Patterns are vectorised (detect()) so the exact same code drives live scanning and the backtest.

Live:   from vpa import scan_all ; cands = scan_all(mk, SY)   (decide.py does this)
CLI:    python3 vpa.py            -> prints candidates (standalone, builds its own mk)
Rules:  /workspace/research/books/coulling_vpa_rules.md (book-faithful, cited) + {shannon,minervini,nison}_rules.md; books module /workspace/books_rules.py
"""
import datetime as dt, logging, math, time, warnings
import numpy as np, pandas as pd
warnings.filterwarnings('ignore')
logging.disable(logging.INFO)

DUKA = {'EURUSD': 'I_EUR_USD', 'GBPUSD': 'I_GBP_USD', 'USDJPY': 'I_USD_JPY', 'AUDUSD': 'I_AUD_USD',
        'NZDUSD': 'I_NZD_USD', 'USDCAD': 'I_USD_CAD', 'EURJPY': 'I_EUR_JPY', 'GBPJPY': 'I_GBP_JPY',
        'XAUUSD': 'I_XAU_USD'}
PIPS = {'EURUSD': 1e-4, 'GBPUSD': 1e-4, 'USDJPY': 1e-2, 'AUDUSD': 1e-4, 'NZDUSD': 1e-4, 'USDCAD': 1e-4,
        'EURJPY': 1e-2, 'GBPJPY': 1e-2, 'XAUUSD': 0.1}   # same pip convention as scan_multi.SY
HIST_DAYS = 90
# R multiple (TP = R x base stop) per pattern
RMULT = {'stopping': 1.5, 'climax': 1.5, 'no_demand': 1.5, 'no_supply': 1.5, 'test': 1.5,
         'upthrust': 1.5, 'shakeout': 1.5, 'absorb': 1.5, 'valid_break': 1.8,
         # --- ported from Samuel's VPA_Agent_Micro (VPASkills.md code blocks + AlphaSyndicateSkills.md), 2026-11-10
         # R=2.0 (Samuel's min 1:2 R:R) kept only where it improved PF in BOTH halves of the 2018-26 backtest
         'star': 2.0, 'climax1': 2.0, 'trap': 2.0, 'weak': 2.0, 'exhaust': 2.0, 'stopseq': 1.5,
         'effort2': 1.5, 'toptop': 2.0, 'brk_test': 1.5, 'vcp': 1.5}
# --- 2026-11-10 FxAIContext books (Coulling/Shannon/Minervini/Nison): rules in /workspace/books_rules.py, backtest research/books/backtest_books.py.
try:
    from books_rules import detect_books, RMULT_BOOKS, BOOK_PATTERNS
    RMULT.update(RMULT_BOOKS)
except Exception as _e:                                  # never let the books module break the live scan
    detect_books, RMULT_BOOKS, BOOK_PATTERNS = None, {}, []
INCLUDE_BOOKS = detect_books is not None
# Book patterns are all CODED; only those meeting OOS PF>=1.0 & n>=100 (pre-registered, as-coded) are enabled. Result: only c_stop_seq
# (OOS PF 1.125 n=126, but IS 0.627 / full 0.879 / 90% CI 0.70-1.11 -> noise band; ranked weak-tier, no gold). All others stay disabled:
# re-enable one with ENABLED_BOOKS.add('c_brk_retest') etc. Full table: research/books/backtest_books_out.txt
ENABLED_BOOKS = {'c_stop_seq'}
# Coulling Principle 2 (Complete Guide p60-61, 'don't act immediately as soon as a signal appears'): CONFIRMATION bar = next bar closes in the
# trade direction, beyond the signal bar's close, without breaking the stop reference; stop ref widens to include the confirming bar.
# Applied only where it improved PF in the 2018-26 backtest (research/books/confirm_test_out.txt): shakeout .728->1.011 (OOS 1.127 n=157),
# climax .738->1.073, exhaust .803->.859, vcp .842->1.149, effort2 .943->1.231, valid_break .886->.945. NOT applied (it hurt): no_demand, no_supply,
# stopping, upthrust, brk_test, absorb, test (mixed). Set CONFIRM = set() for the pre-books behaviour.
CONFIRM = {'shakeout', 'climax', 'exhaust', 'vcp', 'effort2', 'valid_break'}
PATTERNS = list(RMULT)
SAM_PATTERNS = ['star', 'climax1', 'trap', 'weak', 'exhaust', 'stopseq', 'effort2', 'toptop', 'brk_test', 'vcp']
INCLUDE_SAM = True            # set False to get exactly the pre-port (9-pattern) detector
# Per-pattern A/B vs the pre-port detector (research/vpa/backtest_sam_out.txt): where Samuel's version of the SAME idea tested
# worse than ours, ours is kept and his is parked here (one-line re-enable): climax1<climax, stopseq<stopping, weak<=absorb.
# Also parked: trap/toptop/star - bar-level rules that fire on 3-4% of all bars (n=29k/5.5k/0.7k), PF 0.76, and dilute the 2-slot
# portfolio from PF 0.859 (old patterns) to 0.751 even when ranked last. Re-enable by deleting them from this set.
DISABLED = {'climax1', 'stopseq', 'weak', 'trap', 'toptop', 'star'}
DISABLED |= {p for p in BOOK_PATTERNS if p not in ENABLED_BOOKS}   # books: coded, tested, disabled unless in ENABLED_BOOKS
# Ported patterns that tested PF<0.85 are ranked below the older patterns (vpa_score -1.0). Samuel ordered them live anyway;
# the learn.py loop (pooled 'vpa' family + own-pattern weights after 3 trades) will re-rank them from live results.
WEAK_TIER = {'star', 'trap', 'exhaust', 'toptop', 'effort2', 'vcp', 'brk_test', 'climax1', 'stopseq', 'weak', 'c_stop_seq'}

# ---------------------------------------------------------------- data (live)
def _duka():
    import dukascopy_python as d
    import dukascopy_python.instruments as m
    return d, m

def fetch_1h(sym, days=HIST_DAYS, now=None):
    d, m = _duka()
    now = now or dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    c = d.fetch_candles(getattr(m, DUKA[sym]), 1, d.TimeUnit.HOUR, d.OfferSide.BID, now - dt.timedelta(days=days), now)
    df = d.to_dataframe(c)[['open', 'high', 'low', 'close', 'volume']]
    df.index = pd.to_datetime(df.index, utc=True)
    df = df[~df.index.duplicated()].sort_index()
    # keep completed bars only
    nowu = pd.Timestamp(now, tz='UTC')
    return df[df.index + pd.Timedelta(hours=1) <= nowu + pd.Timedelta(seconds=5)]

def fetch_px(sym, now=None):
    """Last 1-minute BID close (live reference price). None on failure."""
    try:
        d, m = _duka()
        now = now or dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
        c = d.fetch_candles(getattr(m, DUKA[sym]), 1, d.TimeUnit.MINUTE, d.OfferSide.BID, now - dt.timedelta(hours=3), now)
        x = d.to_dataframe(c)
        return float(x['close'].iloc[-1]), str(x.index[-1])
    except Exception:
        return None, None

# ---------------------------------------------------------------- features / patterns
def features(df, shuffle_vol=None):
    """df: 1H OHLCV (utc index). Everything uses only data up to and including each bar."""
    f = pd.DataFrame(index=df.index)
    O, H, L, C, V = (df[k].astype(float) for k in ('open', 'high', 'low', 'close', 'volume'))
    if shuffle_vol is not None:
        V = pd.Series(np.random.default_rng(shuffle_vol).permutation(V.values), index=V.index)
    rng = (H - L).replace(0, np.nan)
    tr = pd.concat([H - L, (H - C.shift()).abs(), (L - C.shift()).abs()], axis=1).max(axis=1)
    f['atr'] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    dl = C.diff(); g = dl.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean(); l_ = (-dl.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    f['rsi'] = 100 - 100 / (1 + g / l_.replace(0, np.nan))
    f['sr'] = rng / (H - L).rolling(20).mean().shift(1)           # relative spread (effort in price)
    f['cp'] = (C - L) / rng                                       # close position in bar (0 = low, 1 = high)
    f['lw'] = (np.minimum(O, C) - L) / rng                        # lower wick fraction
    f['uw'] = (H - np.maximum(O, C)) / rng
    # relative volume vs same hour-of-day mean over previous 20 sessions (removes tick-volume seasonality)
    hb = V.groupby(V.index.hour).transform(lambda x: x.rolling(20, min_periods=8).mean().shift(1))
    f['vr'] = V / hb.replace(0, np.nan)
    f['V'] = V; f['V1'] = V.shift(1); f['V2'] = V.shift(2)
    f['ret10'] = (C.shift(1) - C.shift(11)) / f['atr'].shift(1)  # prior 10-bar move in ATRs
    f['hi20'] = H.rolling(20).max().shift(1); f['lo20'] = L.rolling(20).min().shift(1)
    f['hi10'] = H.rolling(10).max().shift(1); f['lo10'] = L.rolling(10).min().shift(1)
    f['hh3'] = H.rolling(3).max(); f['ll3'] = L.rolling(3).min()
    f['hh2'] = H.rolling(2).max(); f['ll2'] = L.rolling(2).min()
    # 4H trend (EMA50 vs EMA200 of the previous COMPLETED 4H bar), as scan_multi
    h4 = C.resample('4h').last().dropna()
    tr4 = (h4.ewm(span=50, adjust=False).mean() > h4.ewm(span=200, adjust=False).mean()).astype(int) * 2 - 1
    f['trend'] = tr4.shift(1).reindex(f.index, method='ffill')
    f['body'] = (C - O).abs() / rng                               # body fraction of range
    f['ret4'] = (C.shift(1) - C.shift(5)) / f['atr'].shift(1)
    # Weinstein stage (AlphaSyndicate sec.1): H4 close vs rising 150-bar SMA -> +1 stage2 / -1 stage4 / 0 flat-ish
    s150 = h4.rolling(150).mean()
    stg = pd.Series(0, index=h4.index)
    stg[(h4 > s150) & (s150 > s150.shift(6))] = 1
    stg[(h4 < s150) & (s150 < s150.shift(6))] = -1
    f['stage'] = stg.shift(1).reindex(f.index, method='ffill')
    f['O'], f['H'], f['L'], f['C'] = O, H, L, C
    return f

def detect(f):
    """Returns {(pattern, side): (mask Series[bool], stop_reference_price Series)}. side +1 BUY / -1 SELL."""
    O, H, L, C, atr = f.O, f.H, f.L, f.C, f.atr
    vr, sr, cp, lw, uw = f.vr, f.sr, f.cp, f.lw, f.uw
    out = {}
    # 1. STOPPING VOLUME: heavy volume in a trend, bar closes off the extreme with a long wick -> absorption
    st_b = (f.ret10 <= -1.0) & (vr >= 1.8) & (cp >= 0.5) & (lw >= 0.35) & (sr >= 0.8)
    st_s = (f.ret10 >= 1.0) & (vr >= 1.8) & (cp <= 0.5) & (uw >= 0.35) & (sr >= 0.8)
    out[('stopping', 1)] = (st_b, L); out[('stopping', -1)] = (st_s, H)
    # 2. CLIMAX (selling/buying) bar = previous bar, confirmed by this bar reversing through its midpoint on lower volume
    p = lambda s: s.shift(1)
    cl_b0 = (p(f.ret10) <= -1.5) & (p(sr) >= 1.3) & (p(vr) >= 2.2) & (p(C) < p(O))
    cl_s0 = (p(f.ret10) >= 1.5) & (p(sr) >= 1.3) & (p(vr) >= 2.2) & (p(C) > p(O))
    cl_b = cl_b0 & (C > O) & (C > (p(H) + p(L)) / 2) & (f.V < p(f.V))
    cl_s = cl_s0 & (C < O) & (C < (p(H) + p(L)) / 2) & (f.V < p(f.V))
    out[('climax', 1)] = (cl_b, np.minimum(L, p(L))); out[('climax', -1)] = (cl_s, np.maximum(H, p(H)))
    # 3. NO DEMAND / NO SUPPLY: narrow, low-volume bar (volume below prior two bars) in the direction of the move
    # (location required: at the 20-bar extreme, very low volume + narrow spread - otherwise it fires on ~1/3 of all bars)
    # 2026-11-10: + 4H-downtrend gate (Samuel's Weinstein Stage-4 'SELL ONLY / weak volume on up-pullbacks' rule): PF 1.12 -> 1.26,
    # IS 0.96->1.18, OOS 1.27->1.34 (n 874 -> 382)
    nd = (C > O) & (sr <= 0.6) & (vr <= 0.6) & (f.V < f.V1) & (f.V < f.V2) & (C >= f.hi20 - 0.3 * atr) & (f.trend == -1)
    ns_ = (C < O) & (sr <= 0.6) & (vr <= 0.6) & (f.V < f.V1) & (f.V < f.V2) & (C <= f.lo20 + 0.3 * atr)
    out[('no_demand', -1)] = (nd, f.hh3); out[('no_supply', 1)] = (ns_, f.ll3)
    # 4. TEST: low-volume probe beyond the last 10-bar extreme after stopping volume in the last 20 bars, closing back inside
    recent_st_b = st_b.shift(2).rolling(18).max().fillna(0).astype(bool)
    recent_st_s = st_s.shift(2).rolling(18).max().fillna(0).astype(bool)
    t_b = (L < f.lo10) & (vr <= 0.8) & (cp >= 0.5) & recent_st_b
    t_s = (H > f.hi10) & (vr <= 0.8) & (cp <= 0.5) & recent_st_s
    out[('test', 1)] = (t_b, L); out[('test', -1)] = (t_s, H)
    # 5. UPTHRUST / SHAKEOUT: heavy-volume poke through the 20-bar extreme that closes back inside (trap)
    out[('upthrust', -1)] = ((H > f.hi20) & (C < f.hi20) & (cp <= 0.4) & (vr >= 1.5), H)
    out[('shakeout', 1)] = ((L < f.lo20) & (C > f.lo20) & (cp >= 0.6) & (vr >= 1.5), L)
    # 6. EFFORT-vs-RESULT (absorption): heavy volume but narrow spread at an extreme -> opposing side is absorbing
    out[('absorb', -1)] = ((C > O) & (vr >= 1.8) & (sr <= 0.7) & (C >= f.hi20 - 1.0 * atr), f.hh2)
    out[('absorb', 1)] = ((C < O) & (vr >= 1.8) & (sr <= 0.7) & (C <= f.lo20 + 1.0 * atr), f.ll2)
    # 7. VALIDATED BREAKOUT: price and volume agree - wide up bar on high volume through 20-bar high, with 4H trend
    out[('valid_break', 1)] = ((C > f.hi20) & (vr >= 1.3) & (sr >= 1.2) & (cp >= 0.7) & (f.trend == 1), C - 0.75 * atr)
    out[('valid_break', -1)] = ((C < f.lo20) & (vr >= 1.3) & (sr >= 1.2) & (cp <= 0.3) & (f.trend == -1), C + 0.75 * atr)
    if INCLUDE_SAM:
        out.update(detect_sam(f))
    if INCLUDE_BOOKS:
        out.update(detect_books(f))
    out = _apply_confirm(out, f)
    return {k: v for k, v in out.items() if k[0] not in DISABLED}

def _apply_confirm(out, f):
    """Coulling 'patience': for patterns in CONFIRM the signal moves to the NEXT bar if it closes with the trade (see CONFIRM note)."""
    C, O, H, L = f.C, f.O, f.H, f.L
    for (pat, sd), (m, ref) in list(out.items()):
        if pat not in CONFIRM: continue
        pm = m.shift(1, fill_value=False); pr = ref.shift(1)
        if sd > 0:
            out[(pat, sd)] = (pm & (C > C.shift(1)) & (C > O) & (L >= pr), np.minimum(pr, L))
        else:
            out[(pat, sd)] = (pm & (C < C.shift(1)) & (C < O) & (H <= pr), np.maximum(pr, H))
    return out

def detect_sam(f):
    """Rules ported from Samuel's VPA_Agent_Micro knowledge base (Coulling code-detection blocks in VPASkills.md and
    the Alpha Syndicate setups in AlphaSyndicateSkills.md). Same return shape as detect(). Volume is relative (vr)."""
    O, H, L, C, atr = f.O, f.H, f.L, f.C, f.atr
    vr, sr, cp, lw, uw, body = f.vr, f.sr, f.cp, f.lw, f.uw, f.body
    p = lambda s: s.shift(1)
    out = {}
    # A. SHOOTING STAR / HAMMER (VPASkills sec.4): wick >60% of range, body <20%, opposite wick <10%, volume >=1.3x avg
    #    shooting star after an up-move -> SELL ; hammer after a down-move -> BUY
    out[('star', -1)] = ((uw > 0.6) & (body < 0.2) & (lw < 0.1) & (vr >= 1.3) & (f.ret10 >= 0.5), H)
    out[('star', 1)] = ((lw > 0.6) & (body < 0.2) & (uw < 0.1) & (vr >= 1.3) & (f.ret10 <= -0.5), L)
    # B. SINGLE-BAR CLIMAX (VPASkills sec.2 'Code Detection'): deep wick + narrow body + volume >2.5x + prior trend
    out[('climax1', 1)] = ((lw > 0.4) & (body < 0.3) & (vr > 2.5) & (f.ret10 <= -1.0), L)
    out[('climax1', -1)] = ((uw > 0.4) & (body < 0.3) & (vr > 2.5) & (f.ret10 >= 1.0), H)
    # C. TRAP MOVE (sec.3 anomaly 1): wide spread (>1.5x avg) on BELOW-average volume -> fade the bar
    out[('trap', -1)] = ((C > O) & (sr > 1.5) & (vr < 1.0), H)
    out[('trap', 1)] = ((C < O) & (sr > 1.5) & (vr < 1.0), L)
    # D. WEAKNESS / STRENGTH DEVELOPING (sec.3 anomaly 2): narrow spread (<0.5x) + high volume (>1.5x) after a trend
    out[('weak', -1)] = ((sr < 0.5) & (vr > 1.5) & (f.ret10 >= 1.0), f.hh2)
    out[('weak', 1)] = ((sr < 0.5) & (vr > 1.5) & (f.ret10 <= -1.0), f.ll2)
    # E. EXHAUSTION (sec.3 anomaly 3/4): >3 candles one way with falling volume each bar
    vfall = (f.V < f.V1) & (f.V1 < f.V2) & (f.V2 < f.V.shift(3))
    up4 = (C > C.shift(1)) & (C.shift(1) > C.shift(2)) & (C.shift(2) > C.shift(3)) & (C.shift(3) > C.shift(4))
    dn4 = (C < C.shift(1)) & (C.shift(1) < C.shift(2)) & (C.shift(2) < C.shift(3)) & (C.shift(3) < C.shift(4))
    out[('exhaust', -1)] = (up4 & vfall, f.hh3); out[('exhaust', 1)] = (dn4 & vfall, f.ll3)
    # F. STOPPING / TOPPING SEQUENCE (sec.5): >=2 of last 3 bars wicked on heavy volume with volume rising, last bar hammer/star
    lwk = ((lw >= 0.3) & (vr >= 1.3)).astype(int); uwk = ((uw >= 0.3) & (vr >= 1.3)).astype(int)
    seq_b = (lwk + lwk.shift(1) + lwk.shift(2) >= 2) & (lw >= 0.5) & (cp >= 0.6) & (vr >= 1.3) & ((f.V > f.V1) | (f.V1 > f.V2)) & (f.ret10 <= -1.0)
    seq_s = (uwk + uwk.shift(1) + uwk.shift(2) >= 2) & (uw >= 0.5) & (cp <= 0.4) & (vr >= 1.3) & ((f.V > f.V1) | (f.V1 > f.V2)) & (f.ret10 >= 1.0)
    out[('stopseq', 1)] = (seq_b, f.ll3); out[('stopseq', -1)] = (seq_s, f.hh3)
    # G. EFFORT-AFTER-STOPPING (AlphaSyndicate setups 1.1 / 2.1): effort-down bar, stopping candle at the 20-bar low (both wicks,
    #    small body), then a wide clean effort-up bar making a higher low and closing above the stopping candle's high
    eff_dn = (p(p(sr)) >= 1.3) & (p(p(C)) < p(p(O)))
    stop_c = (p(body) < 0.4) & (p(lw) >= 0.2) & (p(uw) >= 0.2) & (p(L) <= p(f.lo20) + 0.3 * p(atr))
    trig_u = (C > O) & (sr >= 1.2) & (body >= 0.7) & (L > p(L)) & (C > p(H))
    out[('effort2', 1)] = (eff_dn & stop_c & trig_u, np.minimum(L, p(L)))
    eff_up = (p(p(sr)) >= 1.3) & (p(p(C)) > p(p(O)))
    top_c = (p(body) < 0.4) & (p(lw) >= 0.2) & (p(uw) >= 0.2) & (p(H) >= p(f.hi20) - 0.3 * p(atr))
    trig_d = (C < O) & (sr >= 1.2) & (body >= 0.7) & (H < p(H)) & (C < p(L))
    out[('effort2', -1)] = (eff_up & top_c & trig_d, np.maximum(H, p(H)))
    # H. TOPPING + TOPPING (AlphaSyndicate setup 2.2): two sequential upper-wick bars near the 10-bar high, 2nd makes a lower low
    out[('toptop', -1)] = ((uw >= 0.4) & (p(uw) >= 0.4) & (H >= f.hi10 - 0.3 * atr) & (L < p(L)), f.hh2)
    out[('toptop', 1)] = ((lw >= 0.4) & (p(lw) >= 0.4) & (L <= f.lo10 + 0.3 * atr) & (H > p(H)), f.ll2)   # mirror
    # I. POST-BREAKOUT TEST (VPASkills sec.6): within 10 bars of a validated breakout, price returns to the broken level
    #    on LOW volume and holds -> continuation
    vb_u = (C > f.hi20) & (vr >= 1.3) & (sr >= 1.2) & (cp >= 0.7)
    vb_d = (C < f.lo20) & (vr >= 1.3) & (sr >= 1.2) & (cp <= 0.3)
    lvl_u = f.hi20.where(vb_u).shift(2).ffill(limit=9)       # level of the most recent breakout, >=2 bars ago, <=10 bars ago
    lvl_d = f.lo20.where(vb_d).shift(2).ffill(limit=9)
    out[('brk_test', 1)] = ((L <= lvl_u + 0.3 * atr) & (C > lvl_u) & (vr <= 0.8) & (f.trend == 1), np.minimum(L, lvl_u - 0.3 * atr))
    out[('brk_test', -1)] = ((H >= lvl_d - 0.3 * atr) & (C < lvl_d) & (vr <= 0.8) & (f.trend == -1), np.maximum(H, lvl_d + 0.3 * atr))
    # J. VCP micro-breakout (AlphaSyndicate sec.4): 3 successively tighter 5-bar ranges, volume drying, break of last 5-bar range
    r5 = H.rolling(5).max() - L.rolling(5).min()
    r5a, r5b, r5c = p(r5), p(r5).shift(5), p(r5).shift(10)
    v5 = f.V.rolling(5).mean()
    contract = (r5a < r5b) & (r5b < r5c) & (p(v5) < p(v5).shift(5))
    mh, ml = H.rolling(5).max().shift(1), L.rolling(5).min().shift(1)
    out[('vcp', 1)] = (contract & (C > mh) & (vr >= 1.0) & (f.trend == 1), ml)
    out[('vcp', -1)] = (contract & (C < ml) & (vr >= 1.0) & (f.trend == -1), mh)
    return out

def vpa_score(pat, side, row):
    s = 2.0
    if row.trend == side: s += 0.5
    elif row.trend == -side and pat in ('valid_break',): s -= 0.5
    if row.vr >= 2.5 and pat in ('stopping', 'climax', 'upthrust', 'shakeout', 'absorb'): s += 0.5
    if pat in WEAK_TIER: s -= 1.0
    return s

# ---------------------------------------------------------------- live candidates
def candidates(sym, mk, df=None, px=None, now=None):
    """VPA candidates for the last completed 1H bar, built through scan_multi.mk (stopfix geometry)."""
    pip = PIPS[sym]
    df = fetch_1h(sym, now=now) if df is None else df
    if len(df) < 400: return []
    f = features(df)
    D = detect(f)
    last = f.iloc[-1]
    bar_ts = str(f.index[-1])
    if px is None:
        px, _ = fetch_px(sym, now=now)
    if px is None: px = float(last.C)
    out = []
    for (pat, side), (mask, ref) in D.items():
        if not bool(mask.iloc[-1]): continue
        if sym == 'XAUUSD' and pat in WEAK_TIER: continue   # ported patterns on gold: PF 0.48 in backtest (stop floor vs $2 cap)
        slref = float(ref.iloc[-1]); sd = side
        # reference stop = bar extreme (beyond the pivot); one pip buffer; entry measured from live px
        slref = slref - sd * pip
        tech = (px - slref) * sd
        if not math.isfinite(tech) or tech <= 0: continue
        R = RMULT[pat]
        tp = px + sd * R * tech
        r = mk(sym, 'vpa_' + pat, 'BUY' if sd > 0 else 'SELL', px, slref, tp, float(last.rsi), float(last.atr),
               f'VPA {pat}: vr={last.vr:.2f} sr={last.sr:.2f} cp={last.cp:.2f} trend4h={int(last.trend) if pd.notna(last.trend) else 0}',
               level=None, e20=None, bar_ts=bar_ts)
        if r:
            r['vpa_score'] = vpa_score(pat, side, last); r['vr'] = round(float(last.vr), 2)
            out.append(r)
    return out

def scan_all(mk, SY=None, verbose=True):
    """Fetch all symbols in parallel (Dukascopy), return VPA candidates. Never raises."""
    from concurrent.futures import ThreadPoolExecutor
    syms = [s for s in DUKA if SY is None or s in SY]
    t0 = time.time(); data = {}
    def job(s):
        try: return s, fetch_1h(s), fetch_px(s)[0], None
        except Exception as e: return s, None, None, e
    with ThreadPoolExecutor(5) as ex:
        for s, df, px, err in ex.map(job, syms):
            data[s] = (df, px, err)
    res = []
    for s in syms:
        df, px, err = data[s]
        if err is not None or df is None:
            if verbose: print('VPA_ERR', s, err)
            continue
        try: res += candidates(s, mk, df=df, px=px)
        except Exception as e:
            if verbose: print('VPA_ERR', s, e)
    if verbose:
        last = max((d[0].index[-1] for d in data.values() if d[0] is not None and len(d[0])), default=None)
        print(f'VPA fetched {len(syms)} symbols in {time.time()-t0:.1f}s; latest 1H bar {last}; {len(res)} candidates')
    return res

if __name__ == '__main__':
    import os as _os, sys as _sys
    from pathlib import Path as _Path
    _root = _Path(_os.environ.get('BOOM_ROOT') or _Path(__file__).resolve().parent)
    if str(_root) not in _sys.path:
        _sys.path.insert(0, str(_root))
    import scan_multi as _sm
    # JPY-cross USD conversion needs USDJPY: seed from Dukascopy (no yfinance)
    try: _sm._USDJPY_RATE = fetch_px('USDJPY')[0]
    except Exception: pass
    for r in scan_all(_sm.mk, _sm.SY): print(r)
