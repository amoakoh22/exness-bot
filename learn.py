#!/usr/bin/env python3
"""Online Bayesian EWME + Page-Hinkley Drift Quarantine Learner (learn.py v2).

Replaces static lifetime win-rate averaging with:
  1. Exponentially-Weighted Moving Expectancy (half-life = 10 trades) & EW Profit Factor.
  2. Bayesian Beta(2, 2) win-rate posterior (exponentially decayed).
  3. Page-Hinkley CUSUM downward drift detector -> automatic quarantine on regime decay.
  4. Expectancy/PF-based score adjustments (rewards high-PF setups even at ~50% WR).

Backwards-compatible JSON schema for dashboard_build.py and decide.py.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
from pathlib import Path

BOOM_ROOT = Path(os.environ.get('BOOM_ROOT') or Path(__file__).resolve().parent)
J = str(BOOM_ROOT / 'research' / 'trade_journal.jsonl')
W = str(BOOM_ROOT / 'research' / 'learn_weights.json')

HALF_LIFE = 10.0
DECAY = math.exp(-math.log(2.0) / HALF_LIFE)
PH_DELTA = 0.15
PH_LAMBDA = 4.0
QUARANTINE_MIN_TRADES = 6
QUARANTINE_MIN_EFF_N = 5.0
QUARANTINE_HOURS = 72.0


def score_from_expectancy(n: int, eff_n: float, ew_pf: float, ew_avg: float, wr_post: float) -> float:
    """Expectancy & Profit-Factor based score adjustment clamped to [-2.0, +2.0]."""
    a = 0.0
    if n >= 3 and ew_pf >= 1.45 and ew_avg >= 0.25:
        a = 1.0
    elif n >= 3 and ew_pf >= 1.20 and ew_avg >= 0.10:
        a = 0.5
    elif n >= 3 and wr_post <= 0.35 and ew_avg < 0:
        a = -1.5
    elif n >= 5 and (ew_pf < 0.85 or ew_avg < -0.15):
        a = -1.5
    elif n >= 5 and (ew_pf < 1.00 or ew_avg < 0.0):
        a = -1.0
    return max(-2.0, min(2.0, a))


def compute_bucket(trades: list[dict]) -> dict:
    """Run strictly chronological Bayesian EWME + Page-Hinkley state over a trade bucket."""
    n = 0
    wins = 0
    tot_pnl = 0.0
    w_sum = 0.0
    ew_pnl = 0.0
    ew_gw = 0.0
    ew_gl = 0.0
    alpha = 2.0
    beta = 2.0
    ph_cum = 0.0
    ph_max = 0.0
    quarantined = False
    last_ts = None

    for r in trades:
        pnl = float(r.get('pnl', 0.0))
        is_win = (r.get('result') == 'win') if 'result' in r else (pnl > 0)
        n += 1
        if is_win:
            wins += 1
        tot_pnl += pnl
        if r.get('ts'):
            last_ts = str(r['ts'])

        w_sum = w_sum * DECAY + 1.0
        ew_pnl = ew_pnl * DECAY + pnl
        ew_gw = ew_gw * DECAY + (pnl if pnl > 0 else 0.0)
        ew_gl = ew_gl * DECAY + (abs(pnl) if pnl < 0 else 0.0)
        alpha = 2.0 + (alpha - 2.0) * DECAY + (1.0 if pnl > 0 else 0.0)
        beta = 2.0 + (beta - 2.0) * DECAY + (0.0 if pnl > 0 else 1.0)

        # Page-Hinkley downward drift on standardized R (~pnl / $1.25)
        r_std = max(-2.5, min(2.5, pnl / 1.25))
        ph_cum += (r_std - PH_DELTA)
        if ph_cum > ph_max:
            ph_max = ph_cum
        ph_drop = ph_max - ph_cum

        ew_avg_now = ew_pnl / w_sum
        ew_pf_now = (ew_gw / ew_gl) if ew_gl > 1e-9 else (2.0 if ew_gw > 0 else 1.0)
        if n >= QUARANTINE_MIN_TRADES and (
            ph_drop >= PH_LAMBDA
            or (w_sum >= QUARANTINE_MIN_EFF_N and ew_pf_now < 0.78 and ew_avg_now < -0.15)
        ):
            quarantined = True
        elif quarantined and ew_pf_now >= 1.15 and ew_avg_now > 0.10:
            quarantined = False
            ph_max = ph_cum

    avg = (tot_pnl / n) if n else 0.0
    wr = (wins / n) if n else 0.0
    ew_avg = (ew_pnl / w_sum) if w_sum > 1e-9 else 0.0
    ew_pf = (ew_gw / ew_gl) if ew_gl > 1e-9 else (2.0 if ew_gw > 0 else 1.0)
    wr_post = alpha / (alpha + beta)
    ph_drop = ph_max - ph_cum

    return {
        'n': n,
        'wins': wins,
        'winrate': round(wr, 3),
        'avg_pnl': round(avg, 2),
        'ew_avg': round(ew_avg, 3),
        'ew_pf': round(min(ew_pf, 9.99), 2),
        'wr_post': round(wr_post, 3),
        'ph_drop': round(ph_drop, 2),
        'quarantined': quarantined,
        'quarantine_hours': QUARANTINE_HOURS,
        'last_ts': last_ts,
        'score_adj': score_from_expectancy(n, w_sum, ew_pf, ew_avg, wr_post),
    }


def agg(rows: list[dict], key: str) -> dict[str, dict]:
    g: dict[str, list[dict]] = {}
    for r in rows:
        k_ = str(r.get(key))
        g.setdefault(k_, []).append(r)
        if key == 'play' and k_.startswith('vpa_'):
            g.setdefault('vpa', []).append(r)  # pooled VPA family (all vpa_* patterns)
    return {k: compute_bucket(v) for k, v in g.items()}


def main() -> None:
    rows = []
    if os.path.exists(J):
        with open(J, encoding='utf-8') as _jf:
            for l in _jf:
                l = l.strip()
                if l:
                    try:
                        rows.append(json.loads(l))
                    except Exception:
                        pass
    res = {
        'play': agg(rows, 'play'),
        'sym': agg(rows, 'sym'),
        'version': 2,
        'updated': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
    }
    with open(W, 'w', encoding='utf-8') as _wf:
        json.dump(res, _wf, indent=1)
    tot = sum(float(r.get('pnl', 0)) for r in rows)
    wins = sum(1 for r in rows if r.get('result') == 'win')
    summary = ' '.join(
        f"{k}:n{v['n']},ewPF{v['ew_pf']},adj{v['score_adj']:+}{'[Q]' if v['quarantined'] else ''}"
        for k, v in res['play'].items()
    )
    print(f"LEARN v2 trades={len(rows)} wins={wins} net_pnl={tot:.2f} | {summary}")


if __name__ == '__main__':
    main()
