#!/usr/bin/env python3
"""Quantitative Counterfactual Replay (156 live trades) + 180-Day 3-Regime Walk-Forward Simulator.

Strictly causal (zero lookahead):
  Part 1: Replays our actual 156 live trades in research/trade_journal.jsonl under
          Bayesian Exponentially-Weighted Expectancy (EWME) + Page-Hinkley Drift Quarantine.
  Part 2: Runs a 180-day (3 x 60-day regimes) 1-minute-resolved simulation on real Dukascopy
          OHLCV for EURUSD, AUDUSD, EURJPY, GBPJPY with realistic spreads, $2.00 risk cap,
          and tests mathematical regime filters (Kaufman ER, ADX, Variance Ratio / Hurst proxy),
          Walk-Forward L2-Logistic Meta-Labeling (Lopez de Prado), R:R geometry, and online
          Bayesian learning.
"""
from __future__ import annotations

import concurrent.futures
import json
import math
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import research.renko_breakthrough_backtest as rb

SYMBOLS = ["EURUSD", "AUDUSD", "EURJPY", "GBPJPY"]
PIP = {"EURUSD": 1e-4, "AUDUSD": 1e-4, "EURJPY": 1e-2, "GBPJPY": 1e-2}
SPREAD = {"EURUSD": 0.00014, "AUDUSD": 0.00016, "EURJPY": 0.020, "GBPJPY": 0.025}
USD_PER_UNIT = {"EURUSD": 1000.0, "AUDUSD": 1000.0, "EURJPY": 1000.0 / 155.0, "GBPJPY": 1000.0 / 155.0}
MAX_RISK = 2.0
DAYS = 180


# ---------------------------------------------------------------------------
# Online Bayesian EWME + Page-Hinkley Drift Detector (strictly causal)
# ---------------------------------------------------------------------------
class BayesianDriftLearner:
    """Exponentially weighted expectancy + Beta-Binomial posterior + Page-Hinkley drift."""

    def __init__(self, half_life: float = 10.0, ph_delta: float = 0.15, ph_lambda: float = 4.5,
                 quarantine_trades: int = 8, min_eff_n: float = 5.0):
        self.decay = math.exp(-math.log(2.0) / half_life)
        self.ph_delta = ph_delta
        self.ph_lambda = ph_lambda
        self.quarantine_trades = quarantine_trades
        self.min_eff_n = min_eff_n
        self.state: dict[str, dict] = {}

    def _get(self, key: str) -> dict:
        if key not in self.state:
            # Weakly informative Beta(2, 2) prior (50% WR)
            self.state[key] = {
                "n": 0, "w_sum": 0.0, "ew_pnl": 0.0, "ew_gw": 0.0, "ew_gl": 0.0,
                "alpha": 2.0, "beta": 2.0,
                "ph_cum": 0.0, "ph_max": 0.0, "quarantined": False, "q_cool": 0,
            }
        return self.state[key]

    def metrics(self, key: str) -> dict:
        s = self._get(key)
        w = s["w_sum"]
        ew_avg = (s["ew_pnl"] / w) if w > 1e-9 else 0.0
        ew_pf = (s["ew_gw"] / s["ew_gl"]) if s["ew_gl"] > 1e-9 else (2.0 if s["ew_gw"] > 0 else 1.0)
        wr_post = s["alpha"] / (s["alpha"] + s["beta"])
        return {
            "n": s["n"], "eff_n": w, "ew_avg": ew_avg, "ew_pf": ew_pf,
            "wr_post": wr_post, "quarantined": s["quarantined"],
            "ph_drop": s["ph_max"] - s["ph_cum"],
        }

    def is_blocked(self, key: str) -> bool:
        return self._get(key)["quarantined"]

    def update(self, key: str, pnl: float) -> None:
        s = self._get(key)
        d = self.decay
        s["n"] += 1
        s["w_sum"] = s["w_sum"] * d + 1.0
        s["ew_pnl"] = s["ew_pnl"] * d + pnl
        s["ew_gw"] = s["ew_gw"] * d + (pnl if pnl > 0 else 0.0)
        s["ew_gl"] = s["ew_gl"] * d + (abs(pnl) if pnl < 0 else 0.0)
        # Exponentially decayed Beta posterior (retains prior floor)
        s["alpha"] = 2.0 + (s["alpha"] - 2.0) * d + (1.0 if pnl > 0 else 0.0)
        s["beta"] = 2.0 + (s["beta"] - 2.0) * d + (0.0 if pnl > 0 else 1.0)
        # Page-Hinkley downward drift on standardized R (~pnl / 1.25)
        r_std = max(-2.5, min(2.5, pnl / 1.25))
        s["ph_cum"] += (r_std - self.ph_delta)
        if s["ph_cum"] > s["ph_max"]:
            s["ph_max"] = s["ph_cum"]
        ph_drop = s["ph_max"] - s["ph_cum"]
        ew_avg = s["ew_pnl"] / s["w_sum"]
        ew_pf = (s["ew_gw"] / s["ew_gl"]) if s["ew_gl"] > 1e-9 else 2.0
        if s["n"] >= self.quarantine_trades and (
            ph_drop >= self.ph_lambda or (s["w_sum"] >= self.min_eff_n and ew_pf < 0.78 and ew_avg < -0.15)
        ):
            s["quarantined"] = True
        elif s["quarantined"] and ew_pf >= 1.15 and ew_avg > 0.10:
            s["quarantined"] = False
            s["ph_max"] = s["ph_cum"]


def stats_of(pnls: list[float]) -> dict:
    if not pnls:
        return {"n": 0, "w": 0, "l": 0, "wr": 0.0, "net": 0.0, "pf": 0.0, "dd": 0.0, "exp": 0.0}
    arr = np.array(pnls, dtype=float)
    w = int((arr > 0).sum())
    l = int((arr <= 0).sum())
    gw = float(arr[arr > 0].sum())
    gl = float(np.abs(arr[arr <= 0]).sum())
    cum = np.cumsum(arr)
    peak = np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    dd = float((peak - cum).max()) if len(cum) else 0.0
    return {
        "n": len(arr), "w": w, "l": l, "wr": w / len(arr) * 100.0,
        "net": float(arr.sum()), "pf": (gw / gl) if gl > 0 else float("inf"),
        "dd": dd, "exp": float(arr.mean()),
    }


def part1_live_counterfactual():
    print("=" * 78)
    print("PART 1: EXACT COUNTERFACTUAL REPLAY OF OUR 156 LIVE TRADES (Nov 5 -> Dec 11)")
    print("=" * 78)
    journal = [json.loads(l) for l in (ROOT / "research/trade_journal.jsonl").read_text().splitlines() if l.strip()]

    # Actual
    actual_pnls = [float(t["pnl"]) for t in journal]
    s_act = stats_of(actual_pnls)
    print(f"Actual Live (all 156)     : n={s_act['n']:3d} | WR={s_act['wr']:4.1f}% | Net={s_act['net']:+6.2f} | PF={s_act['pf']:.2f} | MaxDD=${s_act['dd']:.2f} | Exp={s_act['exp']:+.3f}")

    # Replay 1: Causal Bayesian Drift Quarantine (sym + play) on all 156 trades
    for ph_lam in (3.5, 4.5, 5.5):
        learner_p = BayesianDriftLearner(half_life=10.0, ph_lambda=ph_lam, quarantine_trades=6)
        learner_s = BayesianDriftLearner(half_life=10.0, ph_lambda=ph_lam, quarantine_trades=6)
        kept = []
        blocked_count = 0
        for t in journal:
            p_key = str(t.get("play", "unknown"))
            s_key = str(t.get("sym", "unknown"))
            pnl = float(t["pnl"])
            if learner_p.is_blocked(p_key) or learner_s.is_blocked(s_key):
                blocked_count += 1
            else:
                kept.append(pnl)
            # Shadow-update always so learner can also observe if regime recovers
            learner_p.update(p_key, pnl)
            learner_s.update(s_key, pnl)
        st = stats_of(kept)
        print(f"Causal Bayes+PH(lam={ph_lam:.1f}) : n={st['n']:3d} (blk {blocked_count:2d}) | WR={st['wr']:4.1f}% | Net={st['net']:+6.2f} | PF={st['pf']:.2f} | MaxDD=${st['dd']:.2f} | Exp={st['exp']:+.3f}")

    # Replay 2: Whitelist + London/NY (07-20Z) + Causal Bayes+PH
    allowed = {"EURUSD", "AUDUSD", "EURJPY", "GBPJPY"}
    learner_p = BayesianDriftLearner(half_life=10.0, ph_lambda=4.0, quarantine_trades=6)
    kept_wl, kept_wl_bayes = [], []
    for t in journal:
        sym = str(t.get("sym", ""))
        play = str(t.get("play", "unknown"))
        hr = int(t["ts"][11:13])
        pnl = float(t["pnl"])
        if sym in allowed and 7 <= hr <= 20 and play != "mean_revert":
            kept_wl.append(pnl)
            if not learner_p.is_blocked(play):
                kept_wl_bayes.append(pnl)
            learner_p.update(play, pnl)
    s_wl = stats_of(kept_wl)
    s_wb = stats_of(kept_wl_bayes)
    print(f"Whitelist+07-20Z only     : n={s_wl['n']:3d} | WR={s_wl['wr']:4.1f}% | Net={s_wl['net']:+6.2f} | PF={s_wl['pf']:.2f} | MaxDD=${s_wl['dd']:.2f} | Exp={s_wl['exp']:+.3f}")
    print(f"Whitelist+07-20Z+BayesPH  : n={s_wb['n']:3d} | WR={s_wb['wr']:4.1f}% | Net={s_wb['net']:+6.2f} | PF={s_wb['pf']:.2f} | MaxDD=${s_wb['dd']:.2f} | Exp={s_wb['exp']:+.3f}")
    print()


# ---------------------------------------------------------------------------
# Feature Engineering on 1H & 4H Bars (Strictly Causal)
# ---------------------------------------------------------------------------
def compute_features(df_1m: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    df_1m = df_1m.rename(columns={c: c.title() for c in df_1m.columns})
    agg_map = {"Open": "first", "High": "max", "Low": "min", "Close": "last"}
    if "Volume" in df_1m.columns:
        agg_map["Volume"] = "sum"
    h1 = df_1m.resample("1h").agg(agg_map).dropna()
    h4 = df_1m.resample("4h").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()

    c = h1["Close"]
    h = h1["High"]
    l = h1["Low"]
    dl = c.diff()
    g = dl.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    ls = (-dl.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    h1["rsi"] = 100.0 - 100.0 / (1.0 + g / ls.replace(0, np.nan))
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    h1["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    h1["atr_ma20"] = h1["atr"].rolling(20).mean()
    h1["atr_ma50"] = h1["atr"].rolling(50).mean()
    h1["atr_ratio"] = h1["atr"] / h1["atr_ma50"].replace(0, np.nan)
    h1["e20"] = c.ewm(span=20, adjust=False).mean()
    h1["e20_slope"] = h1["e20"] - h1["e20"].shift(3)
    h1["hi20"] = h.rolling(20).max().shift(1)
    h1["lo20"] = l.rolling(20).min().shift(1)

    # Kaufman Efficiency Ratio (ER) on 1H (10-bar & 20-bar): 0 = pure chop, 1 = pure trend
    abs_chg = c.diff().abs()
    h1["er10"] = (c - c.shift(10)).abs() / abs_chg.rolling(10).sum().replace(0, np.nan)
    h1["er20"] = (c - c.shift(20)).abs() / abs_chg.rolling(20).sum().replace(0, np.nan)

    # Variance Ratio VR(4) over 40-bar window (Hurst persistence proxy: >1.0 trending, <1.0 mean-reverting)
    r1 = c.pct_change()
    r4 = c.pct_change(4)
    v1 = r1.rolling(40).var()
    v4 = r4.rolling(40).var()
    h1["vr4"] = v4 / (4.0 * v1.replace(0, np.nan))

    # ADX(14) on 1H
    up = h.diff()
    dn = -l.diff()
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    pdi = 100.0 * pd.Series(pdm, index=h1.index).ewm(alpha=1 / 14, adjust=False).mean() / h1["atr"].replace(0, np.nan)
    mdi = 100.0 * pd.Series(mdm, index=h1.index).ewm(alpha=1 / 14, adjust=False).mean() / h1["atr"].replace(0, np.nan)
    dx = 100.0 * (pdi - mdi).abs() / (pdi + mdi).replace(0, np.nan)
    h1["adx"] = dx.ewm(alpha=1 / 14, adjust=False).mean()

    # 4H features mapped causally (only completed 4H bar strictly before or at 1H timestamp)
    h4["e20"] = h4["Close"].ewm(span=20, adjust=False).mean()
    h4["e50"] = h4["Close"].ewm(span=50, adjust=False).mean()
    h4_abs = h4["Close"].diff().abs()
    h4["er10"] = (h4["Close"] - h4["Close"].shift(10)).abs() / h4_abs.rolling(10).sum().replace(0, np.nan)
    # Shift 4H by 1 bar so 1H never peeks into an unclosed 4H bar
    h4_shifted = h4[["e20", "e50", "er10"]].shift(1)
    h1 = h1.join(h4_shifted.rename(columns={"e20": "h4_e20", "e50": "h4_e50", "er10": "h4_er10"}), how="left")
    h1[["h4_e20", "h4_e50", "h4_er10"]] = h1[["h4_e20", "h4_e50", "h4_er10"]].ffill()

    return h1, h4


def simulate_exit_1m(m1_high: np.ndarray, m1_low: np.ndarray, m1_ts: np.ndarray,
                     start_idx: int, side: int, sl: float, tp: float, max_bars: int = 2880) -> tuple[int, float, int]:
    """Resolve exact 1-minute SL/TP hit. Conservative tie-break: SL wins if both hit in same 1m bar."""
    end_idx = min(len(m1_high), start_idx + max_bars)
    if side == 1:
        for i in range(start_idx, end_idx):
            if m1_low[i] <= sl:
                return -1, sl, i
            if m1_high[i] >= tp:
                return 1, tp, i
    else:
        for i in range(start_idx, end_idx):
            if m1_high[i] >= sl:
                return -1, sl, i
            if m1_low[i] <= tp:
                return 1, tp, i
    return 0, 0.0, end_idx - 1


def generate_all_signals(dfs_1m: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Generate every London/NY candidate signal across all 4 whitelist pairs for 180 days."""
    records = []
    for sym in SYMBOLS:
        df1m = dfs_1m[sym].rename(columns={c: c.title() for c in dfs_1m[sym].columns})
        h1, _ = compute_features(df1m)
        m1_ts = df1m.index.asi8
        m1_high = df1m["High"].to_numpy()
        m1_low = df1m["Low"].to_numpy()
        m1_close = df1m["Close"].to_numpy()
        pip = PIP[sym]
        spr = SPREAD[sym]
        upu = USD_PER_UNIT[sym]

        h1_idx = h1.index
        for i in range(60, len(h1) - 1):
            ts = h1_idx[i]
            hr = ts.hour
            if hr < 7 or hr > 20:
                continue
            row = h1.iloc[i]
            px = float(row["Close"])
            rsi = float(row["rsi"])
            atr = float(row["atr"])
            e20 = float(row["e20"])
            if not all(math.isfinite(x) and x > 0 for x in (px, rsi, atr, e20)):
                continue
            h4_e20 = float(row["h4_e20"])
            h4_e50 = float(row["h4_e50"])
            slope = float(row["e20_slope"])
            if not (math.isfinite(h4_e20) and math.isfinite(h4_e50) and math.isfinite(slope)):
                continue
            trend = "UP" if (h4_e20 > h4_e50 and slope > 0) else ("DOWN" if (h4_e20 < h4_e50 and slope < 0) else "NEUTRAL")
            dist = abs(px - e20)
            hi20 = float(row["hi20"])
            lo20 = float(row["lo20"])
            atr_expand = atr > float(row["atr_ma20"]) * 1.1 if math.isfinite(row["atr_ma20"]) else False

            cands = []
            # 1. trend_pullback
            if trend == "UP" and px >= e20 and dist <= 0.65 * atr and 35 <= rsi <= 68:
                cands.append(("trend_pullback", 1, max(8 * pip, atr), 1.5))
            if trend == "DOWN" and px <= e20 and dist <= 0.65 * atr and 32 <= rsi <= 65:
                cands.append(("trend_pullback", -1, max(8 * pip, atr), 1.5))
            # 2. breakout
            if math.isfinite(hi20) and px > hi20 and rsi >= 52:
                cands.append(("breakout", 1, max(8 * pip, 0.75 * atr), 1.8))
            if math.isfinite(lo20) and px < lo20 and rsi <= 48:
                cands.append(("breakout", -1, max(8 * pip, 0.75 * atr), 1.8))
            # 3. impulse
            last_chg = px - float(h1.iloc[i - 1]["Close"])
            if atr_expand and last_chg > 0 and rsi >= 48:
                cands.append(("impulse", 1, max(8 * pip, 0.7 * atr), 1.6))
            if atr_expand and last_chg < 0 and rsi <= 52:
                cands.append(("impulse", -1, max(8 * pip, 0.7 * atr), 1.6))

            if not cands:
                continue

            # Entry happens at next 1M bar after 1H close (ts + 1h)
            pos = int(df1m.index.searchsorted(ts + pd.Timedelta(hours=1)))
            if pos >= len(m1_ts) - 5:
                continue

            for play, side, base, r_mult in cands:
                sl_dist = base + spr
                risk = sl_dist * upu
                if risk > MAX_RISK or sl_dist < 0.25 * atr:
                    continue
                fill = px + side * spr / 2.0
                sl = fill - side * sl_dist
                tp = fill + side * max(r_mult * base, 1.2 * sl_dist)
                # Also compute alt 2.2R TP outcome for geometry testing
                tp_22 = fill + side * (2.2 * sl_dist)

                res, _, exit_i = simulate_exit_1m(m1_high, m1_low, m1_ts, pos, side, sl, tp)
                if res == 0:
                    exit_px = float(m1_close[exit_i])
                    pnl = (exit_px - fill) * side * upu - spr * upu * 0.5
                elif res == 1:
                    pnl = abs(tp - fill) * upu
                else:
                    pnl = -abs(fill - sl) * upu

                res22, _, _ = simulate_exit_1m(m1_high, m1_low, m1_ts, pos, side, sl, tp_22)
                pnl22 = (abs(tp_22 - fill) * upu) if res22 == 1 else ((-abs(fill - sl) * upu) if res22 == -1 else pnl)

                records.append({
                    "ts": ts + pd.Timedelta(hours=1),
                    "exit_ts": df1m.index[exit_i],
                    "sym": sym, "play": play, "side": side,
                    "risk": risk, "pnl": pnl, "pnl_22r": pnl22, "win": 1 if pnl > 0 else 0,
                    "er10": float(row["er10"]) if math.isfinite(row["er10"]) else 0.0,
                    "er20": float(row["er20"]) if math.isfinite(row["er20"]) else 0.0,
                    "h4_er10": float(row["h4_er10"]) if math.isfinite(row["h4_er10"]) else 0.0,
                    "adx": float(row["adx"]) if math.isfinite(row["adx"]) else 0.0,
                    "vr4": float(row["vr4"]) if math.isfinite(row["vr4"]) else 1.0,
                    "atr_ratio": float(row["atr_ratio"]) if math.isfinite(row["atr_ratio"]) else 1.0,
                    "dist_atr": dist / atr,
                    "slope_atr": abs(slope) / atr,
                    "rsi_dev": abs(rsi - 50.0) / 50.0,
                    "hr": hr,
                })
    df = pd.DataFrame(records).sort_values("ts").reset_index(drop=True)
    return df


def eval_by_regime(df: pd.DataFrame, col: str = "pnl", label: str = "") -> None:
    if df.empty:
        print(f"  {label:38s}: 0 trades")
        return
    t0, t1 = df["ts"].min(), df["ts"].max()
    span = (t1 - t0) / 3
    r1 = df[df["ts"] < t0 + span][col].tolist()
    r2 = df[(df["ts"] >= t0 + span) & (df["ts"] < t0 + 2 * span)][col].tolist()
    r3 = df[df["ts"] >= t0 + 2 * span][col].tolist()
    s_all = stats_of(df[col].tolist())
    s1, s2, s3 = stats_of(r1), stats_of(r2), stats_of(r3)
    pos_reg = sum(1 for s in (s1, s2, s3) if s["net"] > 0)
    print(
        f"  {label:38s}: n={s_all['n']:4d} | WR={s_all['wr']:4.1f}% | PF={s_all['pf']:4.2f} | "
        f"Net={s_all['net']:+7.2f} | DD=${s_all['dd']:5.2f} | "
        f"R1={s1['net']:+6.2f} R2={s2['net']:+6.2f} R3={s3['net']:+6.2f} ({pos_reg}/3)"
    )


def apply_portfolio_constraints(df: pd.DataFrame, max_slots: int = 2, cool_h: float = 2.0) -> pd.DataFrame:
    """Enforce live execution constraints: 2 slots, no dup sym, USD+JPY corr guard, 2h cooldown."""
    open_pos = []  # list of (exit_ts, sym, side)
    last_close: dict[str, pd.Timestamp] = {}
    kept_idx = []
    for idx, r in df.iterrows():
        ts = r["ts"]
        open_pos = [p for p in open_pos if p[0] > ts]
        if len(open_pos) >= max_slots:
            continue
        sym = r["sym"]
        if any(p[1] == sym for p in open_pos):
            continue
        if sym in last_close and (ts - last_close[sym]).total_seconds() < cool_h * 3600:
            continue
        # USD + JPY correlation guard
        exps = set()
        if sym.endswith("USD"):
            exps.add(("USD", -r["side"]))
        if sym.endswith("JPY"):
            exps.add(("JPY", -r["side"]))
        conflict = False
        for _, osym, oside in open_pos:
            oexps = set()
            if osym.endswith("USD"):
                oexps.add(("USD", -oside))
            if osym.endswith("JPY"):
                oexps.add(("JPY", -oside))
            if exps & oexps:
                conflict = True
                break
        if conflict:
            continue
        open_pos.append((r["exit_ts"], sym, r["side"]))
        last_close[sym] = max(last_close.get(sym, r["exit_ts"]), r["exit_ts"])
        kept_idx.append(idx)
    return df.loc[kept_idx].copy()


# ---------------------------------------------------------------------------
# Pure-Numpy Walk-Forward L2-Logistic Regression Meta-Labeler (Lopez de Prado)
# ---------------------------------------------------------------------------
def fit_logistic_l2(X: np.ndarray, y: np.ndarray, l2: float = 1.0, steps: int = 250, lr: float = 0.1) -> np.ndarray:
    n, d = X.shape
    w = np.zeros(d, dtype=float)
    for _ in range(steps):
        z = np.clip(X @ w, -20.0, 20.0)
        p = 1.0 / (1.0 + np.exp(-z))
        grad = (X.T @ (p - y)) / n + l2 * np.r_[0.0, w[1:]] / n
        w -= lr * grad
    return w


def walk_forward_meta_label(df: pd.DataFrame, min_train: int = 80, refit_every: int = 25, prob_thresh: float = 0.48) -> pd.DataFrame:
    """Strictly causal expanding-window L2 logistic meta-labeler predicting P(win | regime features)."""
    feat_cols = ["er10", "er20", "h4_er10", "adx", "vr4", "atr_ratio", "dist_atr", "slope_atr", "rsi_dev"]
    X_raw = df[feat_cols].to_numpy(dtype=float)
    play_tp = (df["play"] == "trend_pullback").to_numpy(dtype=float)[:, None]
    play_bo = (df["play"] == "breakout").to_numpy(dtype=float)[:, None]
    X_all = np.hstack([X_raw, play_tp, play_bo])
    y_all = df["win"].to_numpy(dtype=float)
    ts_all = df["ts"].to_numpy()
    exit_all = df["exit_ts"].to_numpy()

    kept = []
    w = None
    mu = None
    sd = None
    last_fit = -999
    for i in range(len(df)):
        # Only train on trades that ALREADY CLOSED before signal i's timestamp!
        closed_mask = (np.arange(len(df)) < i) & (exit_all <= ts_all[i])
        n_closed = int(closed_mask.sum())
        if n_closed < min_train:
            continue
        if w is None or (i - last_fit) >= refit_every:
            X_tr = X_all[closed_mask]
            y_tr = y_all[closed_mask]
            mu = X_tr.mean(axis=0)
            sd = X_tr.std(axis=0) + 1e-6
            X_tr_n = np.hstack([np.ones((len(X_tr), 1)), (X_tr - mu) / sd])
            w = fit_logistic_l2(X_tr_n, y_tr, l2=5.0)
            last_fit = i
        x_i = np.r_[1.0, (X_all[i] - mu) / sd]
        prob = 1.0 / (1.0 + math.exp(-float(np.clip(x_i @ w, -20.0, 20.0))))
        if prob >= prob_thresh:
            kept.append(i)
    return df.iloc[kept].copy()


def main():
    part1_live_counterfactual()

    print("=" * 78)
    print(f"PART 2: 180-DAY 3-REGIME WALK-FORWARD SIMULATION ({SYMBOLS})")
    print("=" * 78)
    t0 = time.time()
    dfs_1m: dict[str, pd.DataFrame] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(rb.fetch_1m, s, DAYS): s for s in SYMBOLS}
        for f in concurrent.futures.as_completed(futs):
            s = futs[f]
            dfs_1m[s] = f.result()
            print(f"  Loaded {s:6s}: {len(dfs_1m[s]):6d} 1M bars ({dfs_1m[s].index[0].strftime('%Y-%m-%d')} -> {dfs_1m[s].index[-1].strftime('%Y-%m-%d')})")
    print(f"Data ready in {time.time() - t0:.1f}s\n")

    sig_df = generate_all_signals(dfs_1m)
    print(f"Total raw London/NY signals (180d, 4 pairs): {len(sig_df)}\n")

    print("--- A. PER-PLAYBOOK RAW 180D (3 x 60D REGIMES) ---")
    for play in ("trend_pullback", "breakout", "impulse"):
        sub = sig_df[sig_df["play"] == play]
        eval_by_regime(sub, "pnl", f"{play} (current R:R)")
        eval_by_regime(sub, "pnl_22r", f"{play} (2.2R TP)")

    print("\n--- B. CAN REGIME MATH SAVE trend_pullback? (180D, 3 REGIMES) ---")
    tp = sig_df[sig_df["play"] == "trend_pullback"]
    eval_by_regime(tp, "pnl", "TP Baseline (all)")
    eval_by_regime(tp[tp["er10"] >= 0.35], "pnl", "TP + Kaufman ER10 >= 0.35")
    eval_by_regime(tp[tp["er20"] >= 0.30], "pnl", "TP + Kaufman ER20 >= 0.30")
    eval_by_regime(tp[tp["h4_er10"] >= 0.35], "pnl", "TP + 4H ER10 >= 0.35")
    eval_by_regime(tp[tp["adx"] >= 25.0], "pnl", "TP + ADX(14) >= 25")
    eval_by_regime(tp[tp["vr4"] >= 1.10], "pnl", "TP + VarianceRatio(4) >= 1.10 (Hurst)")
    eval_by_regime(tp[tp["atr_ratio"] >= 1.05], "pnl", "TP + Expanding Vol (ATR/MA50 >= 1.05)")
    eval_by_regime(tp[(tp["er10"] >= 0.30) & (tp["adx"] >= 22.0) & (tp["vr4"] >= 1.05)], "pnl", "TP + ER10>=0.30 & ADX>=22 & VR4>=1.05")
    eval_by_regime(tp[(tp["adx"] >= 25.0) & (tp["h4_er10"] >= 0.30)], "pnl_22r", "TP + ADX>=25 & 4H_ER>=0.30 (2.2R)")

    print("\n--- C. REGIME MATH ON breakout & impulse (180D, 3 REGIMES) ---")
    bo = sig_df[sig_df["play"] == "breakout"]
    imp = sig_df[sig_df["play"] == "impulse"]
    eval_by_regime(bo[bo["adx"] >= 22.0], "pnl", "breakout + ADX >= 22")
    eval_by_regime(bo[bo["er10"] >= 0.30], "pnl", "breakout + ER10 >= 0.30")
    eval_by_regime(bo[bo["vr4"] >= 1.05], "pnl", "breakout + VR4 >= 1.05")
    eval_by_regime(bo[bo["atr_ratio"] >= 1.0], "pnl", "breakout + ATR_ratio >= 1.0")
    eval_by_regime(imp[imp["adx"] >= 22.0], "pnl", "impulse + ADX >= 22")
    eval_by_regime(imp[imp["er10"] >= 0.35], "pnl", "impulse + ER10 >= 0.35")
    eval_by_regime(imp[imp["vr4"] >= 1.05], "pnl", "impulse + VR4 >= 1.05")

    print("\n--- D. PORTFOLIO-CONSTRAINED (2-SLOT + CORR GUARD + 2H COOL) ---")
    p_all = apply_portfolio_constraints(sig_df)
    p_no_tp = apply_portfolio_constraints(sig_df[sig_df["play"] != "trend_pullback"])
    p_bo_only = apply_portfolio_constraints(sig_df[sig_df["play"] == "breakout"])
    p_regime = apply_portfolio_constraints(
        sig_df[
            ((sig_df["play"] == "breakout") & (sig_df["er10"] >= 0.25)) |
            ((sig_df["play"] == "impulse") & (sig_df["er10"] >= 0.30)) |
            ((sig_df["play"] == "trend_pullback") & (sig_df["adx"] >= 25.0) & (sig_df["er10"] >= 0.35))
        ]
    )
    eval_by_regime(p_all, "pnl", "Portfolio H0: All 3 Playbooks")
    eval_by_regime(p_no_tp, "pnl", "Portfolio H1: Kill trend_pullback")
    eval_by_regime(p_bo_only, "pnl", "Portfolio H1b: Breakout Only")
    eval_by_regime(p_regime, "pnl", "Portfolio H2: Regime-Gated All 3")

    print("\n--- E. WALK-FORWARD L2-LOGISTIC META-LABELER (LOPEZ DE PRADO, OOS ONLY) ---")
    for p_th in (0.45, 0.48, 0.52):
        ml_df = walk_forward_meta_label(sig_df, min_train=80, refit_every=25, prob_thresh=p_th)
        ml_port = apply_portfolio_constraints(ml_df)
        eval_by_regime(ml_port, "pnl", f"WF L2-Logistic Meta-Label (p>={p_th:.2f})")

    print("\n--- F. ONLINE BAYESIAN EWME + PAGE-HINKLEY LEARNER ON 180D STREAM ---")
    for name, base_df in [("All 3 + BayesPH", p_all), ("No-TP + BayesPH", p_no_tp)]:
        lp = BayesianDriftLearner(half_life=10.0, ph_lambda=4.0, quarantine_trades=8)
        ls = BayesianDriftLearner(half_life=10.0, ph_lambda=4.0, quarantine_trades=8)
        kept = []
        for idx, r in base_df.iterrows():
            if not lp.is_blocked(r["play"]) and not ls.is_blocked(r["sym"]):
                kept.append(idx)
            lp.update(r["play"], r["pnl"])
            ls.update(r["sym"], r["pnl"])
        eval_by_regime(base_df.loc[kept], "pnl", name)


if __name__ == "__main__":
    main()
