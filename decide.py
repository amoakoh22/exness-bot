#!/usr/bin/env python3
"""Boom multi-factor decision stack: Technical + Fundamentals (news) + Sentiment.
No broker API, no trading. Prints TAKE/SKIP lines for the routine."""
import json, math, os, sys, datetime as dt, urllib.parse, urllib.request, warnings
from pathlib import Path
warnings.filterwarnings('ignore')
import yfinance as yf
BOOM_ROOT = Path(os.environ.get('BOOM_ROOT') or Path(__file__).resolve().parent)
if str(BOOM_ROOT) not in sys.path:
    sys.path.insert(0, str(BOOM_ROOT))
from scan_multi import SY, scan, mk, clip_sl_tp, get, risk_from_dist, floor_price, spread_price, MAX_RISK
import security_utils

NOW = dt.datetime.now(dt.timezone.utc)
CCY = lambda s: ('XAU', 'USD') if s == 'XAUUSD' else (s[:3], s[3:])

# ---------- FUNDAMENTALS: ForexFactory weekly calendar (faireconomy JSON mirror)
_CALENDAR_URL = 'https://nfs.faireconomy.media/ff_calendar_thisweek.json'

def calendar():
    try:
        req = urllib.request.Request(_CALENDAR_URL, headers={'User-Agent': 'Mozilla/5.0'})
        raw = security_utils.https_urlopen(req, timeout=15)
        ev = json.loads(raw.decode('utf-8'))
        out = []
        for e in ev:
            t = dt.datetime.fromisoformat(e['date']).astimezone(dt.timezone.utc)
            out.append((t, e['country'], e['impact'], e['title']))
        return out, 'forexfactory(faireconomy json)'
    except Exception as ex:
        return None, f'calendar_unavailable:{ex}'
EV, NEWS_SRC = calendar()

def fund_check(sym, win=30):
    if EV is None:
        return True, 'calendar unavailable (not blocking)'
    cs = set(CCY(sym)) | ({'USD'} if sym == 'XAUUSD' else set())
    for t, c, imp, title in EV:
        if imp == 'High' and c in cs and abs((t - NOW).total_seconds()) <= win * 60:
            return False, f'{c} {title} @{t:%H:%M}Z'
    nxt = sorted([(t, c, title) for t, c, imp, title in EV if imp == 'High' and c in cs and t > NOW])
    return True, (f'next high: {nxt[0][1]} {nxt[0][2]} @{nxt[0][0]:%a %H:%M}Z' if nxt else 'no high-impact ahead')

# ---------- SENTIMENT: DXY/UUP, VIX, gold, SPY, EURUSD 1h/1d changes
def chg(tk, bars=24):
    try:
        d = yf.download(tk, interval='1h', period='10d', progress=False, auto_adjust=False)
        c = d['Close'].dropna().squeeze()
        return float(c.iloc[-1] / c.iloc[-1 - min(bars, len(c) - 1)] - 1) * 100, float(c.iloc[-1])
    except Exception:
        return None, None

def sentiment():
    dxy, _ = chg('DX-Y.NYB')
    if dxy is None: dxy, _ = chg('UUP')
    vixc, vix = chg('^VIX')
    spy, _ = chg('SPY')
    gold, _ = chg('GC=F')
    eur, _ = chg('EURUSD=X')
    usd = (dxy or 0) - (eur or 0) * 0.6
    risk = (spy or 0) - (vixc or 0) / 10 + (-(vix - 20) / 10 if vix else 0)
    r = {'dxy_24h%': dxy, 'vix': vix, 'vix_24h%': vixc, 'spy_24h%': spy, 'gold_24h%': gold, 'eur_24h%': eur}
    r = {k: (round(v, 2) if v is not None else None) for k, v in r.items()}
    r['usd'] = 'usd_strong' if usd > 0.15 else 'usd_weak' if usd < -0.15 else 'usd_neutral'
    r['risk'] = 'risk_on' if risk > 0.3 else 'risk_off' if risk < -0.3 else 'risk_neutral'
    return r
SENT = sentiment()

def sent_align(sym, side):
    """+1 aligned, -1 conflict, 0 neutral. Long USD = buy USDxxx / sell xxxUSD."""
    b, q = CCY(sym)
    s = 0
    u = SENT['usd']
    if u != 'usd_neutral' and 'USD' in (b, q):
        long_usd = (b == 'USD') == (side == 'BUY')
        s += 1 if long_usd == (u == 'usd_strong') else -1
    rk = SENT['risk']
    if rk != 'risk_neutral':
        # risk-on: long AUD/NZD/GBP vs JPY/USD; short JPY, gold. risk-off: reverse
        riskc = {'AUD': 1, 'NZD': 1, 'GBP': .5, 'EUR': .5, 'CAD': .5, 'USD': -.5, 'JPY': -1, 'XAU': -1}
        exp = riskc.get(b, 0) - riskc.get(q, 0)
        if side == 'SELL': exp = -exp
        if abs(exp) >= .5:
            s += 1 if (exp > 0) == (rk == 'risk_on') else -1
    return s

# ---------- TECHNICAL extras: 126h momentum (adapted from quantjourney FX momentum)
def tech_score(r, mom):
    if r['play'] == 'renko_fakeflip':
        return float(r.get('renko_score', 3.5))
    if r['play'].startswith('vpa_'):
        # VPA playbooks: own pattern score (2.0 base, +0.5 4H-trend aligned / extreme volume); no momentum bonus
        # because most are reversal/absorption patterns that trade against the last 126h move.
        base = float(r.get('vpa_score', 2.0))
        if 40 <= r['rsi'] <= 60: base += 0.5
        return base
    base = {'breakout': 3, 'impulse': 2, 'trend_pullback': 2, 'mean_revert': 1}[r['play']]
    if mom is not None and ((mom > 0) == (r['sig'] == 'BUY')): base += 1
    if 40 <= r['rsi'] <= 60: base += 0.5
    return base

cands, moms = [], {}
for s, (ts, pip) in SY.items():
    try:
        sigs = scan(s, ts, pip)
        d = get(ts); c = d.Close
        moms[s] = float(c.iloc[-1] / c.iloc[-127] - 1) if len(c) > 127 else None
        cands += sigs
    except Exception as e:
        print('ERR', s, e)

# ---------- VPA candidates (Dukascopy tick-volume; vpa.py). Same filters/learn/streak apply below.
try:
    if str(BOOM_ROOT) not in sys.path:
        sys.path.insert(0, str(BOOM_ROOT))
    import vpa as _vpa
    _vc = _vpa.scan_all(mk, SY)
    cands += _vc
    print('VPA_CANDIDATES', len(_vc), [(c['sym'], c['play'], c['sig']) for c in _vc])
except Exception as _e:
    print('VPA_ERR (vpa skipped, other playbooks unaffected):', _e)

# ---------- Renko FakeFlip Trap (EURJPY 15p; 180d 3-regime validated PF 2.03; renko_live.py)
try:
    import renko_live as _renko
    _rc = _renko.scan_renko_fakeflip(mk, SY, now=NOW)
    cands += _rc
    print('RENKO_CANDIDATES', len(_rc), [(c['sym'], c['play'], c['sig']) for c in _rc])
except Exception as _e:
    print('RENKO_ERR (renko skipped, other playbooks unaffected):', _e)

import json as _json, os as _os
_LW_PATH = BOOM_ROOT / 'research' / 'learn_weights.json'
try:
    if _LW_PATH.exists():
        with open(_LW_PATH, encoding='utf-8') as _lwf:
            LW = _json.load(_lwf)
    else:
        LW = {}
except Exception: LW={}
def learn_adj(play, sym):
    pe=LW.get('play',{}).get(play,{})
    if play.startswith('vpa_') and pe.get('n',0)<3:  # new VPA pattern: borrow the pooled 'vpa' family score until it has 3 own trades
        pe=LW.get('play',{}).get('vpa',{})
    pa=pe.get('score_adj',0.0); sa_=LW.get('sym',{}).get(sym,{}).get('score_adj',0.0)
    return pa, sa_, pa+0.5*sa_

def quarantine_status(play, sym, now_utc):
    """Enforce learn.py v2 Page-Hinkley drift quarantine with 72h time-decay probation."""
    pe = LW.get('play', {}).get(play, {})
    if play.startswith('vpa_') and pe.get('n', 0) < 3:
        pe = LW.get('play', {}).get('vpa', {})
    se = LW.get('sym', {}).get(sym, {})
    probation_reasons = []
    for label, entry in ((f'play:{play}', pe), (f'sym:{sym}', se)):
        if not entry or not entry.get('quarantined'):
            continue
        q_hours = float(entry.get('quarantine_hours', 72.0))
        last_ts = entry.get('last_ts')
        elapsed_h = None
        if last_ts:
            try:
                t_last = dt.datetime.fromisoformat(str(last_ts).replace('Z', '+00:00'))
                if t_last.tzinfo is None:
                    t_last = t_last.replace(tzinfo=dt.timezone.utc)
                elapsed_h = (now_utc - t_last).total_seconds() / 3600.0
            except Exception:
                elapsed_h = None
        if elapsed_h is None or elapsed_h < q_hours:
            rem = q_hours if elapsed_h is None else max(0.0, q_hours - elapsed_h)
            return 'BLOCK', f'bayesian quarantine ({label}, ewPF={entry.get("ew_pf")}, {rem:.0f}h left)'
        probation_reasons.append(f'{label} ewPF={entry.get("ew_pf")}')
    if probation_reasons:
        return 'PROBATION', f'bayesian probation ({", ".join(probation_reasons)})'
    return 'OK', ''

# ---------- LOSING-STREAK GUARD (journal-based)
# When consecutive closed losses >= STREAK_ON from most-recent trade backward:
#   TAKE only if score >= STREAK_MIN_SCORE AND sent_align > 0 (agrees with SENT bias),
#   and never re-enter a symbol that stopped out within STREAK_COOL_H hours.
# Threshold rationale: total = tech_score + sa*1.5 + learn_adj.
#   tech_score is ~1..4.5; sa typically -2..+2; learn_adj ~-2..+2.
#   Normal TAKEs often land ~1.0..2.5 with neutral sentiment.
#   STREAK_MIN_SCORE=4.0 requires a clearly positive stack (e.g. breakout tech 3
#   + sa=+1 → +1.5, or impulse+mom with positive learn). Combined with sa>0
#   this is the top tier: sentiment-aligned AND high combined score.
STREAK_ON = 3
STREAK_MIN_SCORE = 4.0
STREAK_COOL_H = 2.0
STALE_DATA_MIN = 130  # skip if newest yfinance 1H bar started > this many minutes ago
JOURNAL = str(BOOM_ROOT / 'research' / 'trade_journal.jsonl')

def load_journal():
    if not _os.path.exists(JOURNAL):
        return []
    out = []
    with open(JOURNAL, encoding='utf-8') as _jf:
        for line in _jf:
            line = line.strip()
            if not line: continue
            try: out.append(_json.loads(line))
            except Exception: pass
    return out

def losing_streak(journal):
    """Count consecutive losses from most recent closed trade backward."""
    n = 0
    for r in reversed(journal):
        res = r.get('result')
        if res == 'loss': n += 1
        elif res == 'win': break
        else: break  # unknown / missing stops the streak count
    return n

def recent_closed_symbols(journal, hours=STREAK_COOL_H):
    """Symbols with ANY closed trade (TP or SL) within the last `hours` hours."""
    cut = NOW - dt.timedelta(hours=hours)
    cool = set()
    for r in journal:
        ts = r.get('ts') or ''
        try:
            t = dt.datetime.fromisoformat(ts.replace('Z', '+00:00'))
            if t.tzinfo is None: t = t.replace(tzinfo=dt.timezone.utc)
        except Exception:
            continue
        if t >= cut:
            cool.add(r.get('sym'))
    return cool

_JOURNAL = load_journal()
STREAK = losing_streak(_JOURNAL)
COOL_SYMS = recent_closed_symbols(_JOURNAL)
print(f'STREAK {STREAK} (guard {"ON" if STREAK >= STREAK_ON else "off"}; '
      f'min_score={STREAK_MIN_SCORE} when on; cool_syms_2h={sorted(COOL_SYMS) or "-"})')

# ---------- PROFIT-FIRST HARD FILTERS (7 Dec 2026 Forensic Audit of 135 live trades)
# Cut all negative/flat expectancy leaks immediately:
# - Symbols cut: GBPUSD (-$4.85, 12.5% WR), NZDUSD (-$3.57, 44% WR), USDCAD (-$1.46, 33% WR),
#   USDJPY (+$0.21 over 20 trades = spread churn), XAUUSD (-$0.39).
# - Session cut: Asia 00:00-06:59 UTC (-$4.12, 40% WR, 29.6% of all gross losses) & rollover 21-23 UTC.
# - Playbooks cut: mean_revert (0% WR, -$1.29); breakout requires score >= 4.0 (45% WR, PF 1.14).
ALLOWED_SYMS = {'EURUSD', 'AUDUSD', 'EURJPY', 'GBPJPY'}
ACTIVE_UTC_HOURS = range(7, 21)  # London (07-12 UTC) + NY (13-20 UTC) only
FRIDAY_CUTOFF_HOUR = 12          # Block new entries Fri >= 12:00 UTC (180d sim: +$25.70 saved, DD -$27.30, 0/3 -> 2/3 regimes)
D1_FILTER_PLAYS = {'trend_pullback', 'breakout', 'impulse'}
BLOCKED_PLAYS = {'mean_revert'}
BREAKOUT_MIN_SCORE = 4.0


def check_macro_and_weekend(cand, now_utc):
    """Return list of blocker strings for Friday cutoff and completed-day 1D macro alignment."""
    blockers = []
    if now_utc.weekday() == 4 and now_utc.hour >= FRIDAY_CUTOFF_HOUR:
        blockers.append(f'friday gap guard ({now_utc.hour:02d}Z >= {FRIDAY_CUTOFF_HOUR:02d}Z cutoff)')
    play = cand.get('play')
    if play in D1_FILTER_PLAYS:
        exp_dir = 'UP' if cand.get('sig') == 'BUY' else 'DOWN'
        d1_t = cand.get('d1_trend')
        d1_et = cand.get('d1_ema_trend')
        if d1_t in ('UP', 'DOWN') and d1_t != exp_dir:
            blockers.append(f'counter-1D macro trend ({cand.get("sig")} vs D1={d1_t})')
        elif play == 'trend_pullback' and d1_et in ('UP', 'DOWN') and d1_et != exp_dir:
            blockers.append(f'counter-1D EMA20/50 trend ({cand.get("sig")} vs D1_EMA={d1_et})')
    return blockers


def ccy_exposures(sym, side):
    """Return directional exposures on major shared drivers (USD, JPY) to block correlated double-bets."""
    b, q = CCY(sym)
    sd = 1 if side == 'BUY' else -1
    out = set()
    if b in ('USD', 'JPY'):
        out.add((b, sd))
    if q in ('USD', 'JPY'):
        out.add((q, -sd))
    return out


rows = []
for r in cands:
    fok, fev = fund_check(r['sym'])
    sa = sent_align(r['sym'], r['sig'])
    ts_ = tech_score(r, moms.get(r['sym']))
    reason = []
    if r['sym'] not in ALLOWED_SYMS:
        reason.append(f"profit-first symbol kill-switch ({r['sym']} cut)")
    if NOW.hour not in ACTIVE_UTC_HOURS:
        reason.append(f"session block ({NOW.hour:02d}Z outside London/NY 07-20Z)")
    reason.extend(check_macro_and_weekend(r, NOW))
    if r['play'] in BLOCKED_PLAYS:
        reason.append(f"playbook kill-switch ({r['play']} cut)")
    if r['sym'] in COOL_SYMS:
        reason.append(f"post-close cooldown ({r['sym']} closed within {STREAK_COOL_H:g}h)")
    # Defense in depth: recompute from exact emitted levels, not rounded dollar display.
    # STOPFIX: risk/floor measured on the fill-referenced distance (spread already inside sl_dist).
    full_risk = risk_from_dist(r['sym'], r['px'], r['sl_dist'])
    if r['sl_dist'] < 0.25 * r['atr']: reason.append('SL<0.25ATR noise')
    if r['sl_dist'] + 1e-12 < floor_price(r['sym'], r['play']) + spread_price(r['sym']):
        reason.append(f"SL {r['sl_pips']}p < floor {r['floor_pips']}p + spread")
    try:
        _age = (NOW - dt.datetime.fromisoformat(str(r.get('bar_ts')))).total_seconds() / 60
    except Exception:
        _age = None
    if _age is None or _age > STALE_DATA_MIN:
        reason.append(f'stale yfinance bar (age {None if _age is None else round(_age)} min)')
    if not math.isfinite(full_risk) or full_risk > MAX_RISK + 1e-9: reason.append('spread-inclusive risk>$2')
    if not fok: reason.append('high-impact news ' + fev)
    if sa <= -2 or (sa == -1 and ts_ < 3): reason.append('sentiment conflict')
    raw_score = ts_ + sa * 1.5
    total = raw_score
    _pa,_sa,_la = learn_adj(r['play'], r['sym'])
    total += _la
    print('LEARN_ADJ', r['sym'], r['play'], f'play={_pa:+} sym={_sa:+} total_adj={_la:+}')
    _qstate, _qmsg = quarantine_status(r['play'], r['sym'], NOW)
    if _qstate == 'BLOCK' and not reason:
        reason.append(_qmsg)
    elif _qstate == 'PROBATION' and not reason:
        if sa <= 0 or raw_score < 4.0:
            reason.append(f'{_qmsg}: need raw_score>=4.0 & sent_align>0 (got raw={round(raw_score,2)}, sa={sa})')
    elif total < 3.5 and not reason:
        reason.append(f'min score floor: score {round(total,2)} < 3.5')
    if r['play'] == 'breakout' and (total < BREAKOUT_MIN_SCORE or sa <= 0) and not reason:
        reason.append(f'breakout quality gate: need score>={BREAKOUT_MIN_SCORE} & sent_align>0 (got score={round(total,2)}, sa={sa})')
    # Losing-streak guard (only tightens; never relaxes existing rules)
    if STREAK >= STREAK_ON and not reason:
        if r['sym'] in COOL_SYMS:
            reason.append(f'streak cool-off: {r["sym"]} SL within {STREAK_COOL_H:g}h')
        elif sa <= 0:
            reason.append(f'streak>={STREAK_ON}: need sentiment agree (sa={sa})')
        elif total < STREAK_MIN_SCORE:
            reason.append(f'streak>={STREAK_ON}: score {round(total,2)} < top-tier {STREAK_MIN_SCORE}')
    rows.append(dict(sym=r['sym'], play=r['play'], sig=r['sig'], px=float(r['px']), sl=float(r['sl']), tp=float(r['tp']),
                     sl_pips=r['sl_pips'], tp_pips=r['tp_pips'], sl_atr=r['sl_atr'],
                     _geo={k: r[k] for k in ('exp_fill', 'sl_dist', 'tp_dist', 'base_dist', 'reward_dist', 'level', 'e20', 'max_drift', 'atr', 'floor_pips', 'bar_ts')},
                     risk=round(full_risk, 2), tech_score=ts_, fund_ok=fok, event=fev,
                     sent_align='yes' if sa > 0 else 'no' if sa < 0 else 'neutral',
                     score=round(total, 2), decision='SKIP' if reason else 'TAKE',
                     reason='; '.join(reason) or r['note']))

rows.sort(key=lambda x: -x['score'])
seen, seen_ccy_dirs, takes = set(), set(), 0
for x in rows:
    if x['decision'] == 'TAKE':
        exps = ccy_exposures(x['sym'], x['sig'])
        if x['sym'] in seen or takes >= 2:
            x['decision'] = 'SKIP'; x['reason'] = 'lower-ranked (dup symbol or 2-slot cap)'
        elif exps & seen_ccy_dirs:
            x['decision'] = 'SKIP'; x['reason'] = f'currency correlation guard ({sorted(exps & seen_ccy_dirs)} already taken)'
        else:
            seen.add(x['sym']); takes += 1
            seen_ccy_dirs |= exps

print('UTC', NOW.strftime('%Y-%m-%d %H:%M'), '| NEWS_SRC', NEWS_SRC)
print('SENTIMENT', SENT)
for x in rows:
    print(x['decision'] + ':', {k: v for k, v in x.items() if k != '_geo'})
# STOPFIX: hand TAKE geometry to place_levels.py (live bid/ask -> fill-referenced SL/TP, staleness gate)
_takes = [dict({k: v for k, v in x.items() if k != '_geo'}, **x['_geo']) for x in rows if x['decision'] == 'TAKE']
with open(BOOM_ROOT / 'research' / 'decide_takes.json', 'w', encoding='utf-8') as _f:
    _json.dump({'utc': NOW.isoformat(timespec='seconds'), 'takes': _takes}, _f, indent=1)
for x in _takes:
    print(f"PLACE: python place_levels.py {x['sym']} <BID> <ASK>   "
          f"# then after fill: --fill <PRICE>; SL={x['sl_pips']}p TP={x['tp_pips']}p from fill")
print('---')
print(f'TAKE {takes}' if takes else 'NO TRADE')
