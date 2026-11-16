#!/usr/bin/env python3
"""Book-derived playbooks (FxAIContext, 2026-11-10): Coulling (VPA), Shannon, Minervini, Nison.
Same return shape as vpa.detect(): {(pattern, side): (mask Series[bool], stop_reference_price Series)}, side +1 BUY / -1 SELL.
Every rule uses only data up to and including the signal bar (1H, entry = next bar). Rules + citations:
  /workspace/research/books/{coulling_vpa,shannon,minervini,nison}_rules.md ; backtest: research/books/backtest_books.py
Takes the feature frame from vpa.features(df)."""
import numpy as np, pandas as pd

# R multiple (TP = R x base stop) per pattern
RMULT_BOOKS = {
    # Coulling (A Complete Guide to VPA)
    'c_brk': 1.5, 'c_brk_mid': 1.5, 'c_brk_retest': 1.5, 'c_stop_seq': 1.5, 'c_star_sr': 1.5, 'c_star_rep': 1.5,
    'c_climax_cl': 1.5, 'c_valid3': 1.5, 'c_test_bk': 1.5, 'c_doji': 1.5, 'c_nodemand_bk': 1.5,
    # Shannon (TA Using Multiple Timeframes)
    's_align_hh': 1.5, 's_align_hh3': 3.0,
    # Minervini (Trade Like a Stock Market Wizard)
    'm_vcp': 2.0, 'm_vcp_r3': 3.0,
    # Nison (Japanese Candlestick Charting Techniques)
    'n_engulf': 1.5, 'n_engulf_loc': 1.5, 'n_hammer': 1.5, 'n_hammer_loc': 1.5, 'n_hangman': 1.5, 'n_star': 1.5,
    'n_star_loc': 1.5, 'n_mstar': 1.5, 'n_pierce': 1.5, 'n_harami': 1.5, 'n_soldiers': 1.5, 'n_tweezer': 1.5,
}
BOOK_PATTERNS = list(RMULT_BOOKS)
BOOK_DOC = {'c': 'Coulling', 's': 'Shannon', 'm': 'Minervini', 'n': 'Nison'}


def _pivots(f):
    """Coulling isolated pivots (Complete Guide p172-173): pivot high = centre bar has higher high AND higher low than both
    neighbours; pivot low = lower low AND lower high. Confirmed on the 3rd bar (index i, centre i-1). Returns flags at i and levels."""
    H, L = f.H, f.L
    c_hi = (H.shift(1) > H.shift(2)) & (L.shift(1) > L.shift(2)) & (H.shift(1) > H) & (L.shift(1) > L)
    c_lo = (L.shift(1) < L.shift(2)) & (H.shift(1) < H.shift(2)) & (L.shift(1) < L) & (H.shift(1) < H)
    ceil = H.shift(1).where(c_hi).ffill()
    floor = L.shift(1).where(c_lo).ffill()
    return c_hi, c_lo, ceil, floor


def _fractals(f, k=2):
    """Simple swing high/low: bar higher/lower than k bars each side; known k bars later."""
    H, L = f.H, f.L
    sh = pd.Series(True, index=H.index); sl = pd.Series(True, index=H.index)
    for j in range(1, k + 1):
        sh &= (H.shift(k) > H.shift(k - j)) & (H.shift(k) > H.shift(k + j))
        sl &= (L.shift(k) < L.shift(k - j)) & (L.shift(k) < L.shift(k + j))
    sh_val = H.shift(k).where(sh); sl_val = L.shift(k).where(sl)
    return sh_val, sl_val


def _htf(f):
    """Higher-timeframe context from the 1H closes (previous COMPLETED bar only): 4H EMA10/20/50 stack + daily SMA template."""
    C = f.C
    h4 = C.resample('4h').last().dropna()
    e10, e20, e50 = (h4.ewm(span=s, adjust=False).mean() for s in (10, 20, 50))
    up4 = ((e10 > e20) & (e20 > e50) & (e10 > e10.shift(1)) & (e20 > e20.shift(1)) & (e50 > e50.shift(1)) & (h4 > e10)).astype(int)
    dn4 = ((e10 < e20) & (e20 < e50) & (e10 < e10.shift(1)) & (e20 < e20.shift(1)) & (e50 < e50.shift(1)) & (h4 < e10)).astype(int)
    al4 = (up4 - dn4).shift(1).reindex(f.index, method='ffill')
    d = C.resample('1D').last().dropna()
    s50, s150, s200 = (d.rolling(n).mean() for n in (50, 150, 200))
    hi252, lo252 = d.rolling(252, min_periods=120).max(), d.rolling(252, min_periods=120).min()
    pos = (d - lo252) / (hi252 - lo252)
    # Minervini Trend Template (Trade Like a Stock Market Wizard p94): price>150&200, 150>200, 200 rising >=1 month (21d),
    # 50>150>200, price>50; 52w criteria adapted to FX as "in the top quarter of the 252-day range" (>=30% above low is meaningless in FX)
    tt_up = ((d > s150) & (d > s200) & (s150 > s200) & (s200 > s200.shift(21)) & (s50 > s150) & (d > s50) & (pos >= 0.75)).astype(int)
    tt_dn = ((d < s150) & (d < s200) & (s150 < s200) & (s200 < s200.shift(21)) & (s50 < s150) & (d < s50) & (pos <= 0.25)).astype(int)
    tt = (tt_up - tt_dn).shift(1).reindex(f.index, method='ffill')
    return al4, tt


def detect_books(f):
    O, H, L, C, atr = f.O, f.H, f.L, f.C, f.atr
    vr, sr, cp, lw, uw, body = f.vr, f.sr, f.cp, f.lw, f.uw, f.body
    p = lambda s, n=1: s.shift(n)
    sb = lambda s, n=1: s.shift(n, fill_value=False)
    out = {}
    c_hi, c_lo, ceil, floor = _pivots(f)
    nph = c_hi.astype(int).rolling(30).sum(); npl = c_lo.astype(int).rolling(30).sum()
    al4, tt = _htf(f)
    tr = f.trend

    # ============================================================ COULLING
    # c_brk: congestion breakout validated by volume (Complete Guide ch7 p176-181, ch11 p246-248). Congestion = >=2 isolated pivot
    # highs AND >=2 pivot lows in the last 30 bars, box 1-4 ATR high; the bar CLOSES with 'clear water' (>=0.2 ATR) beyond the ceiling/floor
    # on well-above-average, rising volume (vr>=1.5, V>V[-1]), wide spread; first close outside. Stop = other side of the box (floor/ceiling,
    # p247 'below the last pivot low'); c_brk_mid = natural-protection stop in the lower region of the box (p184).
    box = (ceil - floor)
    inbox = (box >= 1.0 * atr) & (box <= 4.0 * atr) & (nph >= 2) & (npl >= 2)
    stay_u = H.rolling(12).max().shift(1) <= ceil + 0.3 * atr
    stay_d = L.rolling(12).min().shift(1) >= floor - 0.3 * atr
    bu = inbox & (C > ceil + 0.2 * atr) & (p(C) <= ceil) & stay_u & (vr >= 1.5) & (f.V > f.V1) & (sr >= 1.0) & (cp >= 0.6)
    bd = inbox & (C < floor - 0.2 * atr) & (p(C) >= floor) & stay_d & (vr >= 1.5) & (f.V > f.V1) & (sr >= 1.0) & (cp <= 0.4)
    out[('c_brk', 1)] = (bu, floor); out[('c_brk', -1)] = (bd, ceil)
    out[('c_brk_mid', 1)] = (bu, (ceil + floor) / 2); out[('c_brk_mid', -1)] = (bd, (ceil + floor) / 2)
    # c_brk_retest: ch7 p179 / ch11: after the validated break price pulls back to test the broken level on LOW/falling volume and holds
    lvl_u = ceil.where(bu).shift(1).ffill(limit=10); lvl_d = floor.where(bd).shift(1).ffill(limit=10)
    out[('c_brk_retest', 1)] = ((L <= lvl_u + 0.25 * atr) & (C > lvl_u) & (vr <= 0.9) & (cp >= 0.5), np.minimum(L, lvl_u - 0.3 * atr))
    out[('c_brk_retest', -1)] = ((H >= lvl_d - 0.25 * atr) & (C < lvl_d) & (vr <= 0.9) & (cp <= 0.5), np.maximum(H, lvl_d + 0.3 * atr))

    # c_stop_seq: STOPPING / TOPPING-OUT volume as a SEQUENCE (ch6 p155-158) + patience (Principle 2, p60-61: act on confirmation, not
    # on the first signal). Waterfall (prior 10-bar move >=1.5 ATR); >=2 of the last 3 bars with deep lower wick (>=0.3) on above-avg
    # volume (vr>=1.2) closing in the upper half of the bar; the last of them hammer-like (lw>=0.45, body<=0.4); CONFIRMATION bar = next bar
    # closes above the hammer's high. Stop = lowest low of the sequence.
    wick_b = (lw >= 0.3) & (vr >= 1.2) & (cp >= 0.5); wick_s = (uw >= 0.3) & (vr >= 1.2) & (cp <= 0.5)
    seq_b = (p(f.ret10, 2) <= -1.5) & (sb(wick_b,1).astype(int) + sb(wick_b,2).astype(int) + sb(wick_b,3).astype(int) >= 2) \
            & (p(lw) >= 0.45) & (p(body) <= 0.4) & (C > p(H))
    seq_s = (p(f.ret10, 2) >= 1.5) & (sb(wick_s,1).astype(int) + sb(wick_s,2).astype(int) + sb(wick_s,3).astype(int) >= 2) \
            & (p(uw) >= 0.45) & (p(body) <= 0.4) & (C < p(L))
    out[('c_stop_seq', 1)] = (seq_b, L.rolling(4).min()); out[('c_stop_seq', -1)] = (seq_s, H.rolling(4).max())

    # c_star_sr / c_star_rep: shooting star / hammer (premier candles, ch6 p132-142): long wick (>=0.55 of range), small body (<=0.3),
    # volume at least average (vr>=1.0; 'only volume gives a clear signal'), AT support/resistance (within 0.3 ATR of the 20-bar extreme, p135);
    # _rep adds p133-135: a second similar candle within 6 bars at the same level (0.4 ATR) with the volume rising.
    star = (uw >= 0.55) & (body <= 0.3) & (lw <= 0.2); ham = (lw >= 0.55) & (body <= 0.3) & (uw <= 0.2)
    at_hi = H >= f.hi20 - 0.3 * atr; at_lo = L <= f.lo20 + 0.3 * atr
    out[('c_star_sr', -1)] = (star & (vr >= 1.0) & at_hi, H); out[('c_star_sr', 1)] = (ham & (vr >= 1.0) & at_lo, L)
    star_w = (uw >= 0.45) & (body <= 0.35); ham_w = (lw >= 0.45) & (body <= 0.35)
    def _rep(w, hi=True):
        m = pd.Series(False, index=f.index)
        for k in range(1, 7):
            lvl_ok = ((H.shift(k) - H).abs() <= 0.4 * atr) if hi else ((L.shift(k) - L).abs() <= 0.4 * atr)
            m |= (w.shift(k) & lvl_ok & (f.V > f.V.shift(k)))
        return m
    out[('c_star_rep', -1)] = (star & (vr >= 1.0) & at_hi & _rep(star_w, True), H)
    out[('c_star_rep', 1)] = (ham & (vr >= 1.0) & at_lo & _rep(ham_w, False), L)

    # c_climax_cl: buying/selling CLIMAX cluster (ch5 p114-119, p125-130): 'two or three times on high volume' deep-wick narrow-body bars
    # (wick>=0.4, body<=0.35, vr>=2.0) at the extreme of the move, then the market 'breaks lower/higher, and fast' -> enter on the first
    # close beyond the cluster (below cluster low for a selling climax = insiders selling at the top). Stop = cluster extreme.
    fl_s = (uw >= 0.4) & (body <= 0.35) & (vr >= 2.0) & (H >= f.hi20 - 1.0 * atr)
    fl_b = (lw >= 0.4) & (body <= 0.35) & (vr >= 2.0) & (L <= f.lo20 + 1.0 * atr)
    n_s = fl_s.astype(int).shift(1).rolling(6).sum(); n_b = fl_b.astype(int).shift(1).rolling(6).sum()
    cl_low = L.where(fl_s).shift(1).rolling(6, min_periods=1).min(); cl_high = H.where(fl_s).shift(1).rolling(6, min_periods=1).max()
    cb_high = H.where(fl_b).shift(1).rolling(6, min_periods=1).max(); cb_low = L.where(fl_b).shift(1).rolling(6, min_periods=1).min()
    out[('c_climax_cl', -1)] = ((n_s >= 2) & (C < cl_low) & (C < O), cl_high)
    out[('c_climax_cl', 1)] = ((n_b >= 2) & (C > cb_high) & (C > O), cb_low)

    # c_valid3: VALIDATION (ch4 p74-77, 'rising prices = rising volume'): three consecutive same-direction bars, no counter wicks,
    # widening spreads and rising volume validate the trend -> join the continuation (with the 4H trend). Stop = low of the 3 bars.
    rg = (H - L)
    up3 = (C > O) & (p(C) > p(O)) & (p(C, 2) > p(O, 2)) & (rg > p(rg)) & (p(rg) > p(rg, 2)) & (f.V > f.V1) & (f.V1 > f.V2) & (cp >= 0.7) & (tr == 1)
    dn3 = (C < O) & (p(C) < p(O)) & (p(C, 2) < p(O, 2)) & (rg > p(rg)) & (p(rg) > p(rg, 2)) & (f.V > f.V1) & (f.V1 > f.V2) & (cp <= 0.3) & (tr == -1)
    out[('c_valid3', 1)] = (up3, L.rolling(3).min()); out[('c_valid3', -1)] = (dn3, H.rolling(3).max())

    # c_test_bk: book-faithful TEST (ch5 p100-108): after stopping volume / climax in the last 30 bars, a NARROW-bodied bar with a DEEP lower
    # wick (supply test; narrow spread, body<=0.4, wick>=0.4) on LOW volume (vr<=0.7) back into the area of the heavy selling (low within
    # 0.5 ATR of the stopping bar low). Mirror = demand test (upper wick) after buying climax. Stop = test bar extreme.
    st_b = (f.ret10 <= -1.0) & (vr >= 1.8) & (cp >= 0.5) & (lw >= 0.35); st_s = (f.ret10 >= 1.0) & (vr >= 1.8) & (cp <= 0.5) & (uw >= 0.35)
    zone_b = L.where(st_b).shift(2).rolling(30, min_periods=1).min(); zone_s = H.where(st_s).shift(2).rolling(30, min_periods=1).max()
    out[('c_test_bk', 1)] = ((body <= 0.4) & (lw >= 0.4) & (vr <= 0.7) & (L <= zone_b + 0.5 * atr) & zone_b.notna() & (C >= O - 0.2 * rg), L)
    out[('c_test_bk', -1)] = ((body <= 0.4) & (uw >= 0.4) & (vr <= 0.7) & (H >= zone_s - 0.5 * atr) & zone_s.notna() & (C <= O + 0.2 * rg), H)

    # c_doji: long-legged doji (ch6 p145-148): both wicks long vs body (>=0.3 each, body<=0.15) validated by AT LEAST average volume,
    # preferably high (vr>=1.5; low volume = trap/anomaly -> stand aside); at the extreme of a move (20-bar) -> reversal. Stop = bar extreme.
    ll = (body <= 0.15) & (lw >= 0.3) & (uw >= 0.3) & (vr >= 1.5)
    out[('c_doji', -1)] = (ll & at_hi & (f.ret10 >= 1.0), H); out[('c_doji', 1)] = (ll & at_lo & (f.ret10 <= -1.0), L)

    # c_nodemand_bk: Coulling's only 'no demand' (ch5 p105-107): TEST OF DEMAND after a distribution/selling climax - market marked higher,
    # no demand, closes back near the open on very low volume, inside a 4H DOWN-trend (cf. vpa.py no_demand which is canon-based)
    out[('c_nodemand_bk', -1)] = ((uw >= 0.35) & (vr <= 0.6) & (body <= 0.4) & (H >= f.hi10 - 0.3 * atr) & (tr == -1), H)

    # ============================================================ SHANNON
    # s_align_hh: trend alignment (ch10-12, pdf p100-128): primary = 4H EMA 10>20>50 all rising & price > EMA10 (stacked, rising MAs;
    # MA crossovers = indecision, p102); intermediate = 1H higher low (stop 'just below the most recent higher low', p120);
    # trigger = FIRST HIGHER HIGH: close breaks the last swing high (p124 'Stage 2 - Participate'). Fixed SL/TP only (no scaling/trailing).
    # _hh3 = Shannon's 1:3 risk/reward (p163).
    sh_val, sl_val = _fractals(f, 2)
    last_sh = sh_val.ffill(); last_sl = sl_val.ffill()
    prev_sl = sl_val.dropna().shift(1).reindex(f.index, method='ffill'); prev_sh = sh_val.dropna().shift(1).reindex(f.index, method='ffill')
    hl = last_sl > prev_sl; lh = last_sh < prev_sh
    s_up = (al4 == 1) & hl & (C > last_sh) & (p(C) <= last_sh) & (last_sl < C)
    s_dn = (al4 == -1) & lh & (C < last_sl) & (p(C) >= last_sl) & (last_sh > C)
    for nm in ('s_align_hh', 's_align_hh3'):
        out[(nm, 1)] = (s_up, last_sl); out[(nm, -1)] = (s_dn, last_sh)

    # ============================================================ MINERVINI
    # m_vcp: SEPA = Trend Template qualifier on the DAILY (p94; FX-adapted) + VCP (ch10 p213-218): successive contractions (each 5-bar range
    # < 0.75 of the one before, three of them), volume contracting on the right side, buy as price breaks the pivot (10-bar high) on
    # volume >= average ('moves above the pivot point on expanding volume', p218). Stop = low of the tight area; R=2 / 3 (he targets >=2:1, p293).
    r5 = H.rolling(5).max() - L.rolling(5).min()
    c1, c2, c3 = p(r5), p(r5, 5), p(r5, 10)
    contract = (c1 < 0.75 * c2) & (c2 < 0.75 * c3)
    v5 = f.V.rolling(5).mean(); dry = p(v5) < p(v5, 5)
    pivh = H.rolling(10).max().shift(1); pivl = L.rolling(10).min().shift(1)
    mv_u = (tt == 1) & contract & dry & (C > pivh) & (vr >= 1.0) & (cp >= 0.6)
    mv_d = (tt == -1) & contract & dry & (C < pivl) & (vr >= 1.0) & (cp <= 0.4)
    for nm in ('m_vcp', 'm_vcp_r3'):
        out[(nm, 1)] = (mv_u, L.rolling(5).min()); out[(nm, -1)] = (mv_d, H.rolling(5).max())

    # ============================================================ NISON (Contemporary Guide, ch4-6; each needs a definable trend, ch4 'three criteria')
    dn_tr = (p(C) < p(C, 6)); up_tr = (p(C) > p(C, 6))                 # prior short-term trend (5-bar)
    big_dn = (p(C, 2) - p(C, 8)) / atr.shift(2) <= -0.8; big_up = (p(C, 2) - p(C, 8)) / atr.shift(2) >= 0.8
    # engulfing: second real body engulfs the first, opposite colour (ch4 'The Engulfing Pattern'); stop beyond the pattern's extreme (Exh 4.15-4.17)
    be = (p(C) < p(O)) & (C > O) & (C >= p(O)) & (O <= p(C)) & big_dn & (body >= 0.5)
    se = (p(C) > p(O)) & (C < O) & (C <= p(O)) & (O >= p(C)) & big_up & (body >= 0.5)
    out[('n_engulf', 1)] = (be, np.minimum(L, p(L))); out[('n_engulf', -1)] = (se, np.maximum(H, p(H)))
    out[('n_engulf_loc', 1)] = (be & at_lo, np.minimum(L, p(L))); out[('n_engulf_loc', -1)] = (se & at_hi, np.maximum(H, p(H)))
    # hammer: lower shadow >=2x real body, little/no upper shadow, small body at top of range, after a decline (ch4 'three criteria')
    rbody = (C - O).abs()
    shp_h = ((np.minimum(O, C) - L) >= 2 * rbody) & ((H - np.maximum(O, C)) <= 0.15 * (H - L)) & (rbody > 0) & ((H - L) >= 0.5 * atr)
    hammer = shp_h & (p(C) < p(C, 6)) & (f.ret10 <= -0.8)
    hang = shp_h & (p(C) > p(C, 6)) & (f.ret10 >= 0.8)
    out[('n_hammer', 1)] = (hammer, L); out[('n_hammer_loc', 1)] = (hammer & at_lo, L)
    # hanging man MUST be confirmed (ch4 p. 'a hanging man should be confirmed'): next bar closes under the hanging man's real body
    out[('n_hangman', -1)] = (sb(hang,1) & (C < np.minimum(p(O), p(C))), np.maximum(H, p(H)))
    # shooting star: small real body at the low of the range, upper shadow >=2x body, after a rally (ch5)
    shp_s = ((H - np.maximum(O, C)) >= 2 * rbody) & ((np.minimum(O, C) - L) <= 0.15 * (H - L)) & (rbody > 0) & ((H - L) >= 0.5 * atr)
    star_n = shp_s & (p(C) > p(C, 6)) & (f.ret10 >= 0.8)
    out[('n_star', -1)] = (star_n, H); out[('n_star_loc', -1)] = (star_n & at_hi, H)
    # morning / evening star: long candle, small real body (star) , third candle closes beyond the midpoint of the first (ch5)
    mid1 = (p(O, 2) + p(C, 2)) / 2
    ms = (p(C, 2) < p(O, 2)) & (body.shift(2) >= 0.5) & (body.shift(1) <= 0.3) & (C > O) & (C > mid1) & sb(big_dn,1)
    es = (p(C, 2) > p(O, 2)) & (body.shift(2) >= 0.5) & (body.shift(1) <= 0.3) & (C < O) & (C < mid1) & sb(big_up,1)
    out[('n_mstar', 1)] = (ms, L.rolling(3).min()); out[('n_mstar', -1)] = (es, H.rolling(3).max())
    # piercing pattern / dark-cloud cover: close beyond 50% of prior real body (ch4); opens beyond prior extreme not required on 24h FX
    mid = (p(O) + p(C)) / 2
    pc = (p(C) < p(O)) & (C > O) & (C > mid) & (C < p(O)) & big_dn & (p(body) >= 0.5)
    dc = (p(C) > p(O)) & (C < O) & (C < mid) & (C > p(O)) & big_up & (p(body) >= 0.5)
    out[('n_pierce', 1)] = (pc, np.minimum(L, p(L))); out[('n_pierce', -1)] = (dc, np.maximum(H, p(H)))
    # harami: small real body inside a prior long real body, after a trend (ch6)
    bh = (p(C) < p(O)) & (p(body) >= 0.6) & (np.maximum(O, C) < p(O)) & (np.minimum(O, C) > p(C)) & (body <= 0.4) & big_dn
    sh_ = (p(C) > p(O)) & (p(body) >= 0.6) & (np.maximum(O, C) < p(C)) & (np.minimum(O, C) > p(O)) & (body <= 0.4) & big_up
    out[('n_harami', 1)] = (bh & (C > O), np.minimum(L, p(L))); out[('n_harami', -1)] = (sh_ & (C < O), np.maximum(H, p(H)))
    # three advancing white soldiers / three black crows (ch6): at the end of a trend they presage reversal per Nison; test as continuation-exhaustion
    sol = (C > O) & (p(C) > p(O)) & (p(C, 2) > p(O, 2)) & (C > p(C)) & (p(C) > p(C, 2)) & (body >= 0.5)
    cro = (C < O) & (p(C) < p(O)) & (p(C, 2) < p(O, 2)) & (C < p(C)) & (p(C) < p(C, 2)) & (body >= 0.5)
    out[('n_soldiers', 1)] = (sol & (tr == 1), L.rolling(3).min()); out[('n_soldiers', -1)] = (cro & (tr == -1), H.rolling(3).max())
    # tweezers top/bottom: two bars with (near) matching highs/lows at an extreme, second bar reverses (ch6)
    tb = ((L - p(L)).abs() <= 0.1 * atr) & (p(C) < p(O)) & (C > O) & at_lo & (f.ret10 <= -0.8)
    tt_ = ((H - p(H)).abs() <= 0.1 * atr) & (p(C) > p(O)) & (C < O) & at_hi & (f.ret10 >= 0.8)
    out[('n_tweezer', 1)] = (tb, np.minimum(L, p(L))); out[('n_tweezer', -1)] = (tt_, np.maximum(H, p(H)))
    # clean up masks: bool, no NaN
    for k, (m, r) in list(out.items()):
        out[k] = (m.fillna(False).astype(bool), r)
    return out
