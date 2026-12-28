#!/usr/bin/env python3
"""Dec 28 2026 Quantitative Simulation:
  H1: Daily (1D) Macro Trend Alignment (block counter-trend BUYs/SELLs)
  H2: Weekend / Holiday Gap Protection (Friday entry cutoff + pre-weekend close)
  H3: impulse Playbook Viability (cut vs 1D filter vs regime gate)
  H4: Volatility Regime Filter (skip dead/holiday liquidity when ATR20 < threshold)
Evaluated BOTH on:
  - Part 1: Our actual 169 live trades (Nov 5 -> Dec 28, 2026) using causal shifted 1D bars
  - Part 2: 180-day 3-regime 1-minute Dukascopy stream (EURUSD, AUDUSD, EURJPY, GBPJPY)
"""
from __future__ import annotations

import datetime as dt
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import research.quant_counterfactual_sim as q
import research.renko_breakthrough_backtest as rb

ALL_LIVE_SYMS = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "EURJPY", "GBPJPY", "XAUUSD"]
YF_MAP = {
    "EURUSD": "EURUSD=X",
    "GBPUSD": "GBPUSD=X",
    "USDJPY": "JPY=X",
    "AUDUSD": "AUDUSD=X",
    "NZDUSD": "NZDUSD=X",
    "USDCAD": "CAD=X",
    "EURJPY": "EURJPY=X",
    "GBPJPY": "GBPJPY=X",
    "XAUUSD": "GC=F",
}


def compute_daily_flags(df_1m: pd.DataFrame) -> pd.DataFrame:
    """Strictly causal daily trend flags (shifted 1 day so intraday never sees unclosed bar)."""
    d1 = df_1m.rename(columns={c: c.title() for c in df_1m.columns}).resample("1D").agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last"}
    ).dropna()
    c = d1["Close"]
    d1["d_e10"] = c.ewm(span=10, adjust=False).mean()
    d1["d_e20"] = c.ewm(span=20, adjust=False).mean()
    d1["d_e50"] = c.ewm(span=50, adjust=False).mean()
    d1["d_slope10"] = d1["d_e10"] - d1["d_e10"].shift(3)
    d1["d_close"] = c
    tr = pd.concat([d1["High"] - d1["Low"], (d1["High"] - c.shift()).abs(), (d1["Low"] - c.shift()).abs()], axis=1).max(axis=1)
    d1["d_atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    d1["d_atr_med"] = d1["d_atr"].rolling(40, min_periods=10).median()
    d1["d_atr_ratio"] = d1["d_atr"] / d1["d_atr_med"].replace(0, np.nan)
    # Shift by 1 completed day so bar t only uses data through yesterday close
    return d1[["d_close", "d_e10", "d_e20", "d_e50", "d_slope10", "d_atr_ratio"]].shift(1)


def align_1d(row, mode: str) -> bool:
    side = int(row["side"])
    dc = float(row["d_close"])
    e10 = float(row["d_e10"])
    e20 = float(row["d_e20"])
    e50 = float(row["d_e50"])
    sl10 = float(row["d_slope10"])
    if not all(math.isfinite(x) for x in (dc, e10, e20, e50, sl10)):
        return False
    if mode == "close_e20":
        return (side == 1 and dc > e20) or (side == -1 and dc < e20)
    if mode == "close_e50":
        return (side == 1 and dc > e50) or (side == -1 and dc < e50)
    if mode == "e20_e50":
        return (side == 1 and e20 > e50) or (side == -1 and e20 < e50)
    if mode == "slope10":
        return (side == 1 and sl10 > 0) or (side == -1 and sl10 < 0)
    if mode == "close_e20_and_e50":
        return (side == 1 and dc > e20 and dc > e50) or (side == -1 and dc < e20 and dc < e50)
    if mode == "e10_e20":
        return (side == 1 and e10 > e20) or (side == -1 and e10 < e20)
    return True


def part1_live_169_replay():
    print("=" * 80)
    print("PART 1: LIVE 169-TRADE COUNTERFACTUAL (Nov 5 -> Dec 28, 2026)")
    print("=" * 80)
    journal = [json.loads(l) for l in (ROOT / "research/trade_journal.jsonl").read_text().splitlines() if l.strip()]
    reasons_raw = json.loads((ROOT / "research/open_reasons.json").read_text()) if (ROOT / "research/open_reasons.json").exists() else {}
    r_list = list(reasons_raw.values()) if isinstance(reasons_raw, dict) else []

    # Use local cached 180d Dukascopy 1M pickles (covers Jun 10 -> Dec 6, instant & offline)
    d1_map: dict[str, pd.DataFrame] = {}
    for sym in q.SYMBOLS:
        try:
            d1_map[sym] = compute_daily_flags(pd.read_pickle(Path("/tmp/renko_1m_cache") / f"{sym}_180d_1m.pkl"))
        except Exception:
            pass
    print(f"Loaded cached Dukascopy 1D bars for {len(d1_map)}/4 whitelist symbols: {sorted(d1_map.keys())}")

    # Annotate live trades with entry_time (from open_reasons if available), weekday, and shifted 1D bar
    rows = []
    for t in journal:
        sym = t.get("sym", "")
        side = 1 if t.get("side") == "BUY" else -1
        play = t.get("play", "unknown")
        pnl = float(t["pnl"])
        ct = dt.datetime.fromisoformat(t["ts"].replace("Z", "+00:00"))
        et = ct
        for r in r_list:
            if r.get("sym") == sym and r.get("fill") is not None and t.get("open") is not None:
                if abs(float(r["fill"]) - float(t["open"])) < 1e-4 and r.get("entry_time"):
                    et = dt.datetime.fromisoformat(r["entry_time"].replace("Z", "+00:00"))
                    break
        is_weekend_hold = (ct - et).total_seconds() > 30 * 3600 and et.weekday() >= 3 and ct.weekday() in (6, 0)
        d1_row = None
        if sym in d1_map:
            sub = d1_map[sym].loc[:pd.Timestamp(et.date(), tz="UTC")]
            if not sub.empty and (et.date() - sub.index[-1].date()).days <= 4:
                d1_row = sub.iloc[-1]
        rec = {"ts": t["ts"], "et": et, "ct": ct, "sym": sym, "side": side, "play": play, "pnl": pnl, "wk_hold": is_weekend_hold}
        if d1_row is not None:
            for col in ("d_close", "d_e10", "d_e20", "d_e50", "d_slope10", "d_atr_ratio"):
                rec[col] = float(d1_row[col])
        else:
            for col in ("d_close", "d_e10", "d_e20", "d_e50", "d_slope10", "d_atr_ratio"):
                rec[col] = float("nan")
        rows.append(rec)

    def show(lbl: str, subset: list[dict]):
        st = q.stats_of([r["pnl"] for r in subset])
        print(f"  {lbl:36s}: n={st['n']:3d} | {st['w']:2d}W/{st['l']:2d}L ({st['wr']:4.1f}%) | PF={st['pf']:4.2f} | Net={st['net']:+6.2f} | DD=${st['dd']:5.2f} | Exp={st['exp']:+.3f}")

    show("Actual Live (all 169)", rows)
    show("Drop weekend-held trades only", [r for r in rows if not r["wk_hold"]])
    show("Drop impulse only", [r for r in rows if r["play"] != "impulse"])
    if d1_map:
        for mode in ("close_e20", "close_e50", "e20_e50", "e10_e20", "slope10", "close_e20_and_e50"):
            kept = [r for r in rows if math.isfinite(r["d_close"]) and align_1d(r, mode)]
            show(f"1D filter: {mode}", kept)
        # Combined on whitelist + 07-20Z
        wl = [r for r in rows if r["sym"] in {"EURUSD", "AUDUSD", "EURJPY", "GBPJPY"} and 7 <= r["et"].hour <= 20 and r["play"] != "mean_revert"]
        show("WL + 07-20Z (current baseline)", wl)
        for mode in ("close_e20", "e10_e20", "e20_e50", "close_e50", "slope10"):
            show(f"WL + 07-20Z + 1D {mode}", [r for r in wl if math.isfinite(r["d_close"]) and align_1d(r, mode)])
        show("WL + 07-20Z + 1D close_e20 - wknd", [r for r in wl if not r["wk_hold"] and math.isfinite(r["d_close"]) and align_1d(r, "close_e20")])
        show("WL + 07-20Z + 1D close_e20 - imp", [r for r in wl if r["play"] != "impulse" and math.isfinite(r["d_close"]) and align_1d(r, "close_e20")])
    print()


def part2_180d_dukascopy():
    print("=" * 80)
    print("PART 2: 180-DAY 3-REGIME WALK-FORWARD (733,770 1M bars, 4 Whitelist Pairs)")
    print("=" * 80)
    dfs_1m = {s: pd.read_pickle(Path("/tmp/renko_1m_cache") / f"{s}_180d_1m.pkl") for s in q.SYMBOLS}
    sig_df = q.generate_all_signals(dfs_1m)

    # Attach strictly causal shifted 1D flags to every signal
    d1_flags = {s: compute_daily_flags(dfs_1m[s]) for s in q.SYMBOLS}
    d_cols = {c: [] for c in ("d_close", "d_e10", "d_e20", "d_e50", "d_slope10", "d_atr_ratio")}
    for _, r in sig_df.iterrows():
        sym = r["sym"]
        day = pd.Timestamp(r["ts"].date(), tz="UTC")
        sub = d1_flags[sym].loc[:day]
        if sub.empty:
            for c in d_cols:
                d_cols[c].append(float("nan"))
        else:
            last = sub.iloc[-1]
            for c in d_cols:
                d_cols[c].append(float(last[c]))
    for c, vals in d_cols.items():
        sig_df[c] = vals
    sig_df["dow"] = sig_df["ts"].dt.weekday
    sig_df["exit_dow"] = sig_df["exit_ts"].dt.weekday
    sig_df["wk_hold"] = ((sig_df["exit_ts"] - sig_df["ts"]).dt.total_seconds() > 30 * 3600) & (sig_df["dow"] >= 3) & (sig_df["exit_dow"].isin([6, 0]))

    print(f"Total raw London/NY signals: {len(sig_df)} | Weekend-held signals: {int(sig_df['wk_hold'].sum())}")
    wk_pnls = sig_df[sig_df["wk_hold"]]["pnl"].tolist()
    wk_st = q.stats_of(wk_pnls)
    print(f"  Weekend-held stats (180d): n={wk_st['n']} | WR={wk_st['wr']:.1f}% | PF={wk_st['pf']:.2f} | Net={wk_st['net']:+.2f} | Exp={wk_st['exp']:+.3f}\n")

    print("--- A. 1D MACRO TREND FILTER ON ALL 3 PLAYBOOKS (RAW SIGNALS, 3 REGIMES) ---")
    for play in ("breakout", "impulse", "trend_pullback"):
        sub = sig_df[sig_df["play"] == play].copy()
        print(f"\n[{play}]")
        q.eval_by_regime(sub, "pnl", f"  {play} baseline")
        for mode in ("close_e20", "close_e50", "e10_e20", "e20_e50", "slope10", "close_e20_and_e50"):
            mask = sub.apply(lambda r: align_1d(r, mode), axis=1)
            q.eval_by_regime(sub[mask], "pnl", f"  {play} + 1D {mode}")
        # Check COUNTER-trend specifically (what we'd be cutting!)
        mask_ct = ~sub.apply(lambda r: align_1d(r, "close_e20"), axis=1)
        q.eval_by_regime(sub[mask_ct], "pnl", f"  {play} COUNTER-1D (e20)")

    print("\n--- B. SIDE ASYMMETRY CHECK (180D: BUY vs SELL — IS BUY STRUCTURALLY BAD?) ---")
    for side, sname in ((1, "BUY"), (-1, "SELL")):
        q.eval_by_regime(sig_df[sig_df["side"] == side], "pnl", f"All signals {sname}")
    for sym in q.SYMBOLS:
        for side, sname in ((1, "BUY"), (-1, "SELL")):
            q.eval_by_regime(sig_df[(sig_df["sym"] == sym) & (sig_df["side"] == side)], "pnl", f"  {sym} {sname}")

    print("\n--- C. REGIME-GATED trend_pullback + 1D MACRO ---")
    tp_rg = sig_df[(sig_df["play"] == "trend_pullback") & (sig_df["er10"] >= 0.30) & (sig_df["adx"] >= 22.0) & (sig_df["vr4"] >= 1.05)].copy()
    q.eval_by_regime(tp_rg, "pnl", "TP+ER/ADX/VR (current live)")
    for mode in ("close_e20", "e10_e20", "e20_e50", "slope10"):
        mask = tp_rg.apply(lambda r: align_1d(r, mode), axis=1)
        q.eval_by_regime(tp_rg[mask], "pnl", f"TP+ER/ADX/VR + 1D {mode}")

    print("\n--- D. IMPULSE PLAYBOOK VIABILITY (180D, WITH REGIME GATES) ---")
    imp = sig_df[sig_df["play"] == "impulse"].copy()
    q.eval_by_regime(imp, "pnl", "impulse baseline")
    q.eval_by_regime(imp[(imp["er10"] >= 0.30) & (imp["adx"] >= 22.0) & (imp["vr4"] >= 1.05)], "pnl", "impulse + ER10/ADX/VR4")
    imp_d = imp[imp.apply(lambda r: align_1d(r, "close_e20"), axis=1)]
    q.eval_by_regime(imp_d, "pnl", "impulse + 1D close_e20")
    q.eval_by_regime(imp_d[(imp_d["er10"] >= 0.30) & (imp_d["adx"] >= 22.0)], "pnl", "impulse + 1D e20 + ER/ADX")

    print("\n--- E. FRIDAY ENTRY CUTOFF (WEEKEND GAP RISK) ---")
    p_base = q.apply_portfolio_constraints(sig_df)
    q.eval_by_regime(p_base, "pnl", "No Friday cutoff")
    q.eval_by_regime(p_base[~((p_base["dow"] == 4) & (p_base["ts"].dt.hour >= 15))], "pnl", "Block Fri >= 15:00 UTC")
    q.eval_by_regime(p_base[~((p_base["dow"] == 4) & (p_base["ts"].dt.hour >= 12))], "pnl", "Block Fri >= 12:00 UTC")
    q.eval_by_regime(p_base[p_base["dow"] != 4], "pnl", "Block ALL Friday")
    q.eval_by_regime(p_base[~p_base["wk_hold"]], "pnl", "Exclude weekend holds (proxy)")

    print("\n--- F. DAILY VOLATILITY / LOW-LIQUIDITY FILTER ---")
    q.eval_by_regime(sig_df[sig_df["d_atr_ratio"] >= 0.75], "pnl", "d_atr_ratio >= 0.75")
    q.eval_by_regime(sig_df[sig_df["d_atr_ratio"] >= 0.90], "pnl", "d_atr_ratio >= 0.90")
    q.eval_by_regime(sig_df[sig_df["d_atr_ratio"] < 0.75], "pnl", "d_atr_ratio < 0.75 (dead vol)")

    print("\n--- G. FULL PORTFOLIO WITH BAYESIAN EWME + PH (CURRENT VS UPGRADED) ---")
    # Build current live baseline stream (TP already regime-gated)
    cur_pool = sig_df[
        (sig_df["play"] == "breakout")
        | (sig_df["play"] == "impulse")
        | ((sig_df["play"] == "trend_pullback") & (sig_df["er10"] >= 0.30) & (sig_df["adx"] >= 22.0) & (sig_df["vr4"] >= 1.05))
    ].copy()
    configs = [
        ("Current Live Pool", cur_pool),
        ("Cur - impulse", cur_pool[cur_pool["play"] != "impulse"]),
        ("Cur + 1D close_e20", cur_pool[cur_pool.apply(lambda r: align_1d(r, "close_e20"), axis=1)]),
        ("Cur + 1D e10_e20", cur_pool[cur_pool.apply(lambda r: align_1d(r, "e10_e20"), axis=1)]),
        ("Cur + 1D e20_e50", cur_pool[cur_pool.apply(lambda r: align_1d(r, "e20_e50"), axis=1)]),
        ("Cur + 1D close_e20 - Fri15Z", cur_pool[cur_pool.apply(lambda r: align_1d(r, "close_e20"), axis=1) & ~((cur_pool["dow"] == 4) & (cur_pool["ts"].dt.hour >= 15))]),
        ("Cur + 1D close_e20 - imp - Fri15Z", cur_pool[(cur_pool["play"] != "impulse") & cur_pool.apply(lambda r: align_1d(r, "close_e20"), axis=1) & ~((cur_pool["dow"] == 4) & (cur_pool["ts"].dt.hour >= 15))]),
        ("Cur + 1D e20_e50 - imp - Fri15Z", cur_pool[(cur_pool["play"] != "impulse") & cur_pool.apply(lambda r: align_1d(r, "e20_e50"), axis=1) & ~((cur_pool["dow"] == 4) & (cur_pool["ts"].dt.hour >= 15))]),
    ]
    print("\n  [Without BayesPH]")
    for name, pool in configs:
        port = q.apply_portfolio_constraints(pool)
        q.eval_by_regime(port, "pnl", name)
    print("\n  [With Causal BayesPH (half_life=10, lam=4.0)]")
    for name, pool in configs:
        port = q.apply_portfolio_constraints(pool)
        lp = q.BayesianDriftLearner(half_life=10.0, ph_lambda=4.0, quarantine_trades=6)
        ls = q.BayesianDriftLearner(half_life=10.0, ph_lambda=4.0, quarantine_trades=6)
        kept = []
        for idx, r in port.iterrows():
            if not lp.is_blocked(r["play"]) and not ls.is_blocked(r["sym"]):
                kept.append(idx)
            lp.update(r["play"], r["pnl"])
            ls.update(r["sym"], r["pnl"])
        q.eval_by_regime(port.loc[kept], "pnl", name + " +BPH")


if __name__ == "__main__":
    part1_live_169_replay()
    part2_180d_dukascopy()
