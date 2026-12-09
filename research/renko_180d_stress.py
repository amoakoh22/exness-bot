#!/usr/bin/env python3
"""180-day (6-month) 3-regime walk-forward stress test for Renko Wick-Sweep & FakeFlip Trap
on EURJPY & GBPJPY using real 1-minute Dukascopy OHLCV + real spread + $2.00 risk cap.
"""
from __future__ import annotations

import concurrent.futures
import datetime as dt
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import research.renko_breakthrough_backtest as rb

DAYS = 180
SYMBOLS = ["EURJPY", "GBPJPY"]
SPREADS = {"EURJPY": 0.020, "GBPJPY": 0.025}
SL_CAP = {"EURJPY": 0.26, "GBPJPY": 0.26}  # ~$1.68 + spread <= $1.85 (< $2.00 cap)


def main():
    print(f"Fetching {DAYS}d (~180k bars/symbol) of 1-minute Dukascopy OHLCV for {SYMBOLS}...")
    t0 = time.time()
    dfs: dict[str, pd.DataFrame] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        futs = {ex.submit(rb.fetch_1m, s, DAYS): s for s in SYMBOLS}
        for f in concurrent.futures.as_completed(futs):
            s = futs[f]
            dfs[s] = f.result()
            print(f"  {s:6s}: {len(dfs[s]):6d} 1M bars ({dfs[s].index[0].strftime('%Y-%m-%d')} -> {dfs[s].index[-1].strftime('%Y-%m-%d')})")
    print(f"Fetched in {time.time() - t0:.1f}s\n")

    configs = [
        ("EURJPY", 0.12, "S4_WickSweep_2R", "wicksweep", 0.65, 1.3, 1.8 * 0.12, 3.6 * 0.12),
        ("EURJPY", 0.15, "B5_WickSweep_3R", "wicksweep", 0.55, 1.2, min(1.5 * 0.15, 0.26), min(1.5 * 0.15, 0.26) * 3.0),
        ("EURJPY", 0.15, "B3_FakeFlip_2.5R", "fakeflip", 0.0, 0.0, min(1.5 * 0.15, 0.26), min(1.5 * 0.15, 0.26) * 2.5),
        ("EURJPY", 0.12, "B3_FakeFlip_2.5R", "fakeflip", 0.0, 0.0, 1.8 * 0.12, 1.8 * 0.12 * 2.5),
        ("GBPJPY", 0.15, "B1_WickSweep_2.2R", "wicksweep", 0.55, 1.2, min(1.5 * 0.15, 0.26), min(1.5 * 0.15, 0.26) * 2.2),
        ("GBPJPY", 0.15, "B3_FakeFlip_2.5R", "fakeflip", 0.0, 0.0, min(1.5 * 0.15, 0.26), min(1.5 * 0.15, 0.26) * 2.5),
        ("GBPJPY", 0.18, "B5_WickSweep_2.5R", "wicksweep", 0.55, 1.2, 0.26, 0.26 * 2.5),
        ("GBPJPY", 0.18, "B3_FakeFlip_2.5R", "fakeflip", 0.0, 0.0, 0.26, 0.26 * 2.5),
    ]

    print(f"{'SYM':6s} {'BRICK':5s} {'SETUP':18s} | {'ALL_N':5s} {'WR':6s} {'PF':5s} {'EXP':7s} {'NET':8s} {'DD':6s} | {'R1(Jun-Jul)':12s} {'R2(Aug-Sep)':12s} {'R3(Oct-Dec)':12s}")
    print("-" * 124)

    for sym, brick, name, kind, wick_r, vol_r, sl_d, tp_d in configs:
        df = dfs[sym]
        micro = rb.build_renko(df, brick)
        vols = np.array([b["vol"] for b in micro], dtype=float)
        sigs = []
        for k in range(30, len(micro)):
            b0, b1, b2 = micro[k], micro[k - 1], micro[k - 2]
            med_vol = float(np.median(vols[k - 30 : k]))
            if kind == "wicksweep":
                if b0["dir"] != b1["dir"] and b0["wick"] >= wick_r * brick and b0["vol"] >= vol_r * med_vol:
                    sigs.append((b0["idx"], b0["dir"], sl_d, tp_d))
            elif kind == "fakeflip":
                if b2["dir"] == b0["dir"] and b1["dir"] == -b0["dir"]:
                    sigs.append((b0["idx"], b0["dir"], sl_d, tp_d))

        trades = rb.simulate_trades(df, sigs, sym, SPREADS[sym], session_only=True)
        s_all = rb.summarize(trades)

        n_bars = len(df)
        r1 = rb.summarize([t for t in trades if t["bar"] < n_bars // 3])
        r2 = rb.summarize([t for t in trades if n_bars // 3 <= t["bar"] < 2 * n_bars // 3])
        r3 = rb.summarize([t for t in trades if t["bar"] >= 2 * n_bars // 3])

        fmt = lambda s: f"{s['net']:+6.1f}({s['pf']:.2f})"
        print(
            f"{sym:6s} {brick:<5.2f} {name:18s} | "
            f"{s_all['n']:5d} {s_all['wr']*100:5.1f}% {s_all['pf']:5.2f} {s_all['exp']:+7.3f} {s_all['net']:+8.2f} {s_all['dd']:6.2f} | "
            f"{fmt(r1):12s} {fmt(r2):12s} {fmt(r3):12s}"
        )


if __name__ == "__main__":
    main()
