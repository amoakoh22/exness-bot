#!/usr/bin/env python3
"""STOPFIX helper: turn a decide.py TAKE into broker SL/TP measured from the LIVE fill.

Pre-trade:  python3 place_levels.py SYM BID ASK
  -> PLACE (SL/TP prices from ask for BUY / bid for SELL) or ABORT with reason.
Post-fill:  python3 place_levels.py SYM BID ASK --fill PRICE
  -> SL/TP recomputed from the actual fill; MODIFY if the order's levels differ.
Gates (fail closed): live spread cap (3 pips FX / $1.50 gold); drift from signal px <=
max(3 pips, 0.30xATR); breakout still beyond its 20h level; trend_pullback still on the right
side of EMA20; mean_revert TP (EMA20) still >= 1.2x stop; SL from fill >= floor + live spread;
risk <= $2 at 0.01 lots. Fixed SL/TP only. No broker access; prints numbers only."""
import json, os, sys, math
from pathlib import Path
BOOM_ROOT = Path(os.environ.get('BOOM_ROOT') or Path(__file__).resolve().parent)
if str(BOOM_ROOT) not in sys.path:
    sys.path.insert(0, str(BOOM_ROOT))
import scan_multi as ns
SPREAD_CAP = {'XAUUSD': 1.50}  # price units; FX handled as 3 pips below


def levels(t, bid, ask, fill=None):
    sym, side, play = t['sym'], t['sig'], t['play']
    pip = ns.SY[sym][1]; sd = 1 if side == 'BUY' else -1
    why = []
    if not (math.isfinite(bid) and math.isfinite(ask) and ask >= bid > 0):
        return None, ['bad bid/ask']
    spr = ask - bid
    cap = SPREAD_CAP.get(sym, 3 * pip)
    if spr > cap + 1e-12: why.append(f'spread {spr/pip:.1f}p > cap {cap/pip:.1f}p')
    ref = (ask if side == 'BUY' else bid) if fill is None else fill
    mid = (bid + ask) / 2
    drift = abs(mid - t['px'])
    if fill is None and drift > t['max_drift'] + 1e-12:
        why.append(f"stale entry: live mid {mid:.5f} drifted {drift/pip:.1f}p from signal {t['px']} (max {t['max_drift']/pip:.1f}p)")
    if fill is None and play == 'breakout' and t.get('level') is not None:
        if (side == 'BUY' and bid <= t['level']) or (side == 'SELL' and ask >= t['level']):
            why.append(f"breakout no longer valid: price back inside 20h level {t['level']}")
    if fill is None and play == 'trend_pullback' and t.get('e20') is not None:
        if (side == 'BUY' and bid < t['e20']) or (side == 'SELL' and ask > t['e20']):
            why.append(f"trend_pullback invalid: price wrong side of EMA20 {t['e20']}")
    base = t['base_dist']
    sl_dist = base + max(spr, 0.0)          # bid-side room == playbook base stop
    floor = ns.floor_price(sym, play)
    assert sl_dist + 1e-12 >= floor + spr   # floor measured from fill incl. spread
    if play == 'mean_revert' and t.get('e20') is not None:
        tp_dist = max((t['e20'] - ref) * sd, 0)
        if tp_dist < 1.2 * sl_dist:
            if fill is None: why.append(f'mean_revert target EMA20 only {tp_dist/pip:.1f}p (<1.2x stop)')
            tp_dist = 1.2 * sl_dist
    else:
        tp_dist = max(t['reward_dist'], 1.2 * sl_dist)  # playbook R x base, from the fill; min 1.2x stop
    risk = ns.risk_from_dist(sym, ref, sl_dist)
    if risk > ns.MAX_RISK + 1e-9: why.append(f'risk ${risk:.2f} > $2')
    d = 3 if 'JPY' in sym else (2 if sym == 'XAUUSD' else 5)
    out = dict(sym=sym, side=side, play=play, ref=round(ref, d), spread_pips=round(spr / pip, 1),
               sl=round(ref - sd * sl_dist, d), tp=round(ref + sd * tp_dist, d),
               sl_pips=round(sl_dist / pip, 1), tp_pips=round(tp_dist / pip, 1),
               sl_atr=round(sl_dist / t['atr'], 2), risk_usd=round(risk, 2))
    return out, why


def main(a):
    if len(a) < 3:
        print(__doc__); return 2
    sym, bid, ask = a[0].upper(), float(a[1]), float(a[2])
    fill = float(a[a.index('--fill') + 1]) if '--fill' in a else None
    with open(BOOM_ROOT / 'research' / 'decide_takes.json', encoding='utf-8') as f:
        T = json.load(f)
    t = next((x for x in T['takes'] if x['sym'] == sym), None)
    if t is None:
        print(f'ABORT: {sym} not a TAKE in decide_takes.json ({T["utc"]})'); return 1
    out, why = levels(t, bid, ask, fill)
    if out is None or why:
        print('ABORT:', '; '.join(why), '|', out); return 1
    print(('MODIFY_TO:' if fill is not None else 'PLACE:'), out); return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
