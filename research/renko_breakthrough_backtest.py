#!/usr/bin/env python3
"""Breakthrough Non-Traditional Renko Research Engine (1-Minute Dukascopy OHLCV + Spread).

Tests 6 Renko architectures (1 traditional baseline + 5 non-traditional breakthroughs)
on XAUUSD + Whitelist (EURUSD, AUDUSD, EURJPY, GBPJPY) with:
- Real 1-minute Dukascopy BID candles with tick volume (60 days = ~60,000 bars/symbol)
- Exact 1-minute bar-by-bar SL/TP execution (worst-case SL-first on ties, real spread included)
- Strict $2.00 spread-inclusive risk cap at 0.01 lots (never squeezes stops)
- Strict chronological 60% In-Sample (IS) / 40% Out-of-Sample (OOS) walk-forward validation.
"""
from __future__ import annotations

import concurrent.futures
import datetime as dt
import math
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import vpa

CACHE_DIR = Path("/tmp/renko_1m_cache")  # nosec B108
CACHE_DIR.mkdir(parents=True, exist_ok=True)

SYMBOLS = ["XAUUSD", "EURUSD", "AUDUSD", "EURJPY", "GBPJPY"]
DAYS = 60

# Conservative Exness Standard spreads & pip sizes
META = {
    "XAUUSD": {"pip": 0.10, "spread": 0.30, "bricks": [0.50, 0.70, 0.90]},
    "EURUSD": {"pip": 0.0001, "spread": 0.00015, "bricks": [0.0005, 0.0007, 0.0010]},
    "AUDUSD": {"pip": 0.0001, "spread": 0.00016, "bricks": [0.0004, 0.0006, 0.0008]},
    "EURJPY": {"pip": 0.01, "spread": 0.020, "bricks": [0.06, 0.09, 0.12]},
    "GBPJPY": {"pip": 0.01, "spread": 0.025, "bricks": [0.08, 0.12, 0.16]},
}

# Approximate USD value per 1.0 price unit at 0.01 lots
def usd_per_unit(sym: str, px: float) -> float:
    if sym == "XAUUSD":
        return 1.0  # 0.01 lots = 1 oz -> $1 per $1 move
    if sym.endswith("USD"):
        return 1000.0  # 1,000 base units -> $1 per 0.0010 (10 pips)
    if sym.endswith("JPY"):
        # USDJPY ~ 155 -> 1,000 JPY / 155 ~= $6.45 per 1.00 move
        return 1000.0 / 155.0
    return 1000.0


def fetch_1m(sym: str, days: int = DAYS) -> pd.DataFrame:
    cache_file = CACHE_DIR / f"{sym}_{days}d_1m.pkl"
    if cache_file.exists() and (time.time() - cache_file.stat().st_mtime) < 12 * 3600:
        return pd.read_pickle(cache_file)

    d, m = vpa._duka()
    end = dt.datetime(2026, 12, 7, 0, 0, tzinfo=dt.timezone.utc).replace(tzinfo=None)
    start = end - dt.timedelta(days=days)
    # Fetch in 15-day chunks for speed & reliability
    chunks = []
    cur = start
    while cur < end:
        nxt = min(cur + dt.timedelta(days=15), end)
        c = d.fetch_candles(getattr(m, vpa.DUKA[sym]), 1, d.TimeUnit.MINUTE, d.OfferSide.BID, cur, nxt)
        df_c = d.to_dataframe(c)
        if not df_c.empty:
            chunks.append(df_c[["open", "high", "low", "close", "volume"]])
        cur = nxt
    df = pd.concat(chunks)
    df.index = pd.to_datetime(df.index, utc=True)
    df = df[~df.index.duplicated()].sort_index()
    df.to_pickle(cache_file)
    return df


def build_renko(df: pd.DataFrame, brick: float) -> list[dict]:
    """Build exact 1M-driven Renko bricks with duration (min), tick volume, and adverse wick."""
    closes = df["close"].to_numpy(dtype=float)
    highs = df["high"].to_numpy(dtype=float)
    lows = df["low"].to_numpy(dtype=float)
    vols = df["volume"].to_numpy(dtype=float)
    times = df.index.asi8 // 10**9  # unix seconds

    bricks: list[dict] = []
    if len(closes) == 0:
        return bricks

    ref = round(closes[0] / brick) * brick
    last_dir = 0
    acc_vol = 0.0
    start_t = times[0]
    min_low = lows[0]
    max_high = highs[0]

    for i in range(len(closes)):
        c = closes[i]
        h = highs[i]
        l = lows[i]
        t = times[i]
        acc_vol += vols[i]
        if l < min_low:
            min_low = l
        if h > max_high:
            max_high = h

        # Up bricks
        while True:
            thresh_up = ref + (brick if last_dir >= 0 else 2.0 * brick)
            thresh_dn = ref - (brick if last_dir <= 0 else 2.0 * brick)
            if c >= thresh_up:
                open_px = ref if last_dir >= 0 else ref + brick
                close_px = open_px + brick
                wick = max(0.0, open_px - min_low)
                dur_min = max(1.0, (t - start_t) / 60.0)
                bricks.append(
                    {
                        "idx": i,
                        "ts": t,
                        "dir": 1,
                        "open": open_px,
                        "close": close_px,
                        "vol": acc_vol,
                        "dur": dur_min,
                        "wick": wick,
                    }
                )
                ref = close_px
                last_dir = 1
                acc_vol = 0.0
                start_t = t
                min_low = c
                max_high = c
            elif c <= thresh_dn:
                open_px = ref if last_dir <= 0 else ref - brick
                close_px = open_px - brick
                wick = max(0.0, max_high - open_px)
                dur_min = max(1.0, (t - start_t) / 60.0)
                bricks.append(
                    {
                        "idx": i,
                        "ts": t,
                        "dir": -1,
                        "open": open_px,
                        "close": close_px,
                        "vol": acc_vol,
                        "dur": dur_min,
                        "wick": wick,
                    }
                )
                ref = close_px
                last_dir = -1
                acc_vol = 0.0
                start_t = t
                min_low = c
                max_high = c
            else:
                break
    return bricks


def simulate_trades(
    df: pd.DataFrame,
    signals: list[tuple[int, int, float, float]],  # (bar_idx, dir, sl_dist, tp_dist)
    sym: str,
    spread: float,
    session_only: bool = True,
) -> list[dict]:
    """Execute signals on real 1M OHLC bars after signal bar; worst-case SL-first on same-bar hit."""
    highs = df["high"].to_numpy(dtype=float)
    lows = df["low"].to_numpy(dtype=float)
    closes = df["close"].to_numpy(dtype=float)
    hours = df.index.hour.to_numpy()
    times = df.index.asi8 // 10**9
    n_bars = len(closes)

    trades = []
    busy_until = -1

    for bar_idx, side, sl_dist, tp_dist in signals:
        if bar_idx <= busy_until or bar_idx >= n_bars - 2:
            continue
        if session_only and not (7 <= hours[bar_idx] <= 20):
            continue

        entry_bid = closes[bar_idx]
        # Spread-inclusive SL/TP from fill
        fill = entry_bid + spread if side == 1 else entry_bid
        risk_usd = (sl_dist + spread) * usd_per_unit(sym, fill)
        if risk_usd > 2.00 + 1e-9 or risk_usd <= 0.15:
            continue

        if side == 1:
            sl_px = fill - (sl_dist + spread)  # bid must hit sl_px
            tp_px = fill + tp_dist             # bid must hit tp_px
        else:
            # For SELL, exit is on ASK = BID + spread, so BID hitting sl_px - spread hits SL
            sl_px = fill + sl_dist
            tp_px = fill - (tp_dist + spread)

        exit_idx = None
        pnl_price = 0.0
        for j in range(bar_idx + 1, min(n_bars, bar_idx + 24 * 60)):
            if side == 1:
                if lows[j] <= sl_px:
                    pnl_price = -(sl_dist + spread)
                    exit_idx = j
                    break
                if highs[j] >= tp_px:
                    pnl_price = tp_dist
                    exit_idx = j
                    break
            else:
                if highs[j] >= sl_px:
                    pnl_price = -(sl_dist + spread)
                    exit_idx = j
                    break
                if lows[j] <= tp_px:
                    pnl_price = tp_dist
                    exit_idx = j
                    break
        if exit_idx is None:
            exit_idx = min(n_bars - 1, bar_idx + 24 * 60 - 1)
            raw_diff = (closes[exit_idx] - fill) if side == 1 else (fill - (closes[exit_idx] + spread))
            pnl_price = raw_diff

        pnl_usd = round(pnl_price * usd_per_unit(sym, fill), 3)
        trades.append({"bar": bar_idx, "ts": times[bar_idx], "pnl": pnl_usd, "risk": round(risk_usd, 3)})
        busy_until = exit_idx

    return trades


def summarize(trades: list[dict]) -> dict:
    n = len(trades)
    if n == 0:
        return {"n": 0, "wr": 0.0, "net": 0.0, "exp": 0.0, "pf": 0.0, "dd": 0.0}
    pnls = [t["pnl"] for t in trades]
    w = [p for p in pnls if p > 0]
    l = [p for p in pnls if p <= 0]
    gw, gl = sum(w), abs(sum(l))
    cum, peak, dd = 0.0, 0.0, 0.0
    for p in pnls:
        cum += p
        if cum > peak:
            peak = cum
        if peak - cum > dd:
            dd = peak - cum
    return {
        "n": n,
        "wr": len(w) / n,
        "net": sum(pnls),
        "exp": sum(pnls) / n,
        "pf": (gw / gl) if gl > 0 else float("inf"),
        "dd": dd,
    }


def generate_strategies(df: pd.DataFrame, brick: float) -> dict[str, list[tuple[int, int, float, float]]]:
    micro = build_renko(df, brick)
    macro = build_renko(df, brick * 3.0)

    # Pre-index macro direction at each 1M bar (non-repainting: only completed macro bricks!)
    macro_dir_at_bar = np.zeros(len(df), dtype=int)
    macro_streak_at_bar = np.zeros(len(df), dtype=int)
    m_ptr = 0
    cur_m_dir = 0
    cur_m_streak = 0
    for b_idx in range(len(df)):
        while m_ptr < len(macro) and macro[m_ptr]["idx"] <= b_idx:
            d = macro[m_ptr]["dir"]
            if d == cur_m_dir:
                cur_m_streak += 1
            else:
                cur_m_dir = d
                cur_m_streak = 1
            m_ptr += 1
        macro_dir_at_bar[b_idx] = cur_m_dir
        macro_streak_at_bar[b_idx] = cur_m_streak

    out: dict[str, list[tuple[int, int, float, float]]] = {
        "S0_Trad_Flip": [],
        "S1_Velocity_Ignite": [],
        "S2_VPA_Thrust": [],
        "S3_DualScale_FractalPB": [],
        "S4_Wick_Sweep": [],
        "S5_Hyper_Fractal": [],
    }

    if len(micro) < 40:
        return out

    durs = np.array([b["dur"] for b in micro], dtype=float)
    vols = np.array([b["vol"] for b in micro], dtype=float)

    for k in range(30, len(micro)):
        b0 = micro[k]
        b1 = micro[k - 1]
        b2 = micro[k - 2]
        med_dur = float(np.median(durs[k - 30 : k]))
        med_vol = float(np.median(vols[k - 30 : k]))
        idx = b0["idx"]
        d0 = b0["dir"]
        mdir = int(macro_dir_at_bar[idx])
        mstr = int(macro_streak_at_bar[idx])

        # S0: Traditional Renko reversal (color flip)
        if d0 != b1["dir"]:
            out["S0_Trad_Flip"].append((idx, d0, 2.0 * brick, 3.0 * brick))

        # S1: Velocity Ignition (2 consecutive same-dir bricks + fast formation < 0.40x median)
        if d0 == b1["dir"] and b1["dir"] != b2["dir"] and b0["dur"] <= 0.40 * med_dur:
            out["S1_Velocity_Ignite"].append((idx, d0, 1.8 * brick, 3.6 * brick))

        # S2: VPA-Renko Thrust (2nd continuation brick + high tick volume + fast formation)
        if d0 == b1["dir"] and b1["dir"] != b2["dir"] and b0["vol"] >= 1.4 * med_vol and b0["dur"] <= 0.70 * med_dur:
            out["S2_VPA_Thrust"].append((idx, d0, 1.8 * brick, 3.6 * brick))

        # S3: Dual-Scale Fractal Pullback (Macro >= 2 bricks trend, Micro 1-brick PB, then continuation)
        if mdir == d0 and mstr >= 2 and b1["dir"] == -d0 and b2["dir"] == d0:
            out["S3_DualScale_FractalPB"].append((idx, d0, 1.6 * brick, 3.5 * brick))

        # S4: Wick-Rejection Liquidity Sweep (reversal brick with deep adverse wick >= 0.65x brick + volume)
        if d0 != b1["dir"] and b0["wick"] >= 0.65 * brick and b0["vol"] >= 1.3 * med_vol:
            out["S4_Wick_Sweep"].append((idx, d0, 1.8 * brick, 3.6 * brick))

        # S5: Hyper-Fractal (Macro trend + Micro PB + clean body wick < 0.30x brick + fast velocity)
        if (
            mdir == d0
            and mstr >= 1
            and b1["dir"] == -d0
            and b0["wick"] <= 0.30 * brick
            and b0["dur"] <= 0.75 * med_dur
        ):
            out["S5_Hyper_Fractal"].append((idx, d0, 1.6 * brick, 3.8 * brick))

    return out


def main():
    print(f"Fetching {DAYS}d of 1-minute Dukascopy OHLCV for {SYMBOLS}...")
    t0 = time.time()
    dfs: dict[str, pd.DataFrame] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        futs = {ex.submit(fetch_1m, s, DAYS): s for s in SYMBOLS}
        for f in concurrent.futures.as_completed(futs):
            s = futs[f]
            dfs[s] = f.result()
            print(f"  {s:6s}: {len(dfs[s]):6d} 1M bars ({dfs[s].index[0].strftime('%Y-%m-%d')} -> {dfs[s].index[-1].strftime('%Y-%m-%d')})")
    print(f"Data ready in {time.time() - t0:.1f}s\n")

    winners = []
    print(f"{'SYM':6s} {'BRICK':7s} {'STRATEGY':24s} | {'IS_N':4s} {'IS_WR':6s} {'IS_PF':5s} {'IS_NET':8s} | {'OOS_N':5s} {'OOS_WR':6s} {'OOS_PF':6s} {'OOS_EXP':8s} {'OOS_NET':8s} {'OOS_DD':6s}")
    print("-" * 124)

    for sym in SYMBOLS:
        df = dfs[sym]
        split_idx = int(len(df) * 0.60)
        spread = META[sym]["spread"]
        for brick in META[sym]["bricks"]:
            strat_sigs = generate_strategies(df, brick)
            for sname, sigs in strat_sigs.items():
                all_trades = simulate_trades(df, sigs, sym, spread, session_only=True)
                is_t = [t for t in all_trades if t["bar"] < split_idx]
                oos_t = [t for t in all_trades if t["bar"] >= split_idx]
                si, so = summarize(is_t), summarize(oos_t)
                if si["n"] >= 8 and so["n"] >= 5 and si["pf"] >= 1.15 and so["pf"] >= 1.25 and so["net"] > 0:
                    winners.append((so["net"], so["pf"], sym, brick, sname, si, so))
                if sname == "S0_Trad_Flip" or (so["n"] >= 5 and so["pf"] >= 1.20):
                    print(
                        f"{sym:6s} {brick:<7g} {sname:24s} | "
                        f"{si['n']:4d} {si['wr']*100:5.1f}% {si['pf']:5.2f} {si['net']:+8.2f} | "
                        f"{so['n']:5d} {so['wr']*100:5.1f}% {so['pf']:6.2f} {so['exp']:+8.3f} {so['net']:+8.2f} {so['dd']:6.2f}"
                    )

    print("\n=== TOP WALK-FORWARD VALIDATED BREAKTHROUGHS (IS PF >= 1.15 AND OOS PF >= 1.25, OOS N >= 5) ===")
    winners.sort(reverse=True)
    if not winners:
        print("NONE passed strict walk-forward validation.")
    for _, _, sym, brick, sname, si, so in winners[:15]:
        print(
            f"  WINNER: {sym:6s} brick={brick:<6g} {sname:24s} | "
            f"IS: n={si['n']:3d} WR={si['wr']*100:4.1f}% PF={si['pf']:.2f} Net=${si['net']:+.2f} | "
            f"OOS: n={so['n']:3d} WR={so['wr']*100:4.1f}% PF={so['pf']:.2f} Exp=${so['exp']:+.3f} Net=${so['net']:+.2f} DD=${so['dd']:.2f}"
        )


if __name__ == "__main__":
    main()
