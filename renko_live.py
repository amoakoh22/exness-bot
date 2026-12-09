#!/usr/bin/env python3
"""Live Renko Breakthrough Scanner — EURJPY FakeFlip Trap (180-day 3-regime validated).

Backtest proof (research/renko_180d_stress.py, 183,615 1M Dukascopy bars, Jun-Dec 2026):
- EURJPY brick=0.15 (15p) B3_FakeFlip_2.5R: 47 trades, 51.1% WR, PF 2.03, +$0.796/trade,
  Net +$37.42, Max DD $7.76 — positive in ALL 3 regimes:
  Jun-Jul (+$5.1, PF 1.65), Aug-Sep (+$13.7, PF 2.08), Oct-Dec (+$18.6, PF 2.18).
- GBPJPY Renko failed 180d stress test (PF 0.90-1.06) and is excluded.
- XAUUSD Renko failed under $2 risk cap (noise floor > $1.65) and is excluded.

Non-repainting: builds Renko bricks from completed Dukascopy 1-minute BID bars (10d lookback),
emits a candidate only if the latest brick completed within MAX_SIGNAL_AGE_MIN minutes.
"""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import numpy as np
import pandas as pd

BOOM_ROOT = Path(__file__).resolve().parent
if str(BOOM_ROOT) not in sys.path:
    sys.path.insert(0, str(BOOM_ROOT))

import vpa

BRICK = 0.15          # 15 pips on EURJPY
SL_BASE = 0.225       # 1.5 x brick (22.5 pips ~= $1.45 + 2p spread ~= $1.58 < $2.00 cap)
TP_MULT = 2.5         # 2.5R target (56.25 pips ~= $3.63)
MAX_SIGNAL_AGE_MIN = 35
LOOKBACK_DAYS = 10


def build_renko_1m(df: pd.DataFrame, brick: float = BRICK) -> list[dict]:
    """Build exact 1M-driven Renko bricks (identical to research/renko_breakthrough_backtest.py)."""
    if df.empty:
        return []
    closes = df["close"].to_numpy(dtype=float)
    highs = df["high"].to_numpy(dtype=float)
    lows = df["low"].to_numpy(dtype=float)
    vols = df["volume"].to_numpy(dtype=float)
    times = df.index.asi8 // 10**9

    bricks: list[dict] = []
    ref = round(closes[0] / brick) * brick
    last_dir = 0
    acc_vol = 0.0
    start_t = times[0]
    min_low = lows[0]
    max_high = highs[0]

    for i in range(len(closes)):
        c, h, l, t = closes[i], highs[i], lows[i], times[i]
        acc_vol += vols[i]
        if l < min_low:
            min_low = l
        if h > max_high:
            max_high = h

        while True:
            thresh_up = ref + (brick if last_dir >= 0 else 2.0 * brick)
            thresh_dn = ref - (brick if last_dir <= 0 else 2.0 * brick)
            if c >= thresh_up:
                open_px = ref if last_dir >= 0 else ref + brick
                close_px = open_px + brick
                bricks.append(
                    {
                        "idx": i,
                        "ts": int(t),
                        "dir": 1,
                        "open": open_px,
                        "close": close_px,
                        "vol": acc_vol,
                        "dur": max(1.0, (t - start_t) / 60.0),
                        "wick": max(0.0, open_px - min_low),
                    }
                )
                ref, last_dir, acc_vol, start_t, min_low, max_high = close_px, 1, 0.0, t, c, c
            elif c <= thresh_dn:
                open_px = ref if last_dir <= 0 else ref - brick
                close_px = open_px - brick
                bricks.append(
                    {
                        "idx": i,
                        "ts": int(t),
                        "dir": -1,
                        "open": open_px,
                        "close": close_px,
                        "vol": acc_vol,
                        "dur": max(1.0, (t - start_t) / 60.0),
                        "wick": max(0.0, max_high - open_px),
                    }
                )
                ref, last_dir, acc_vol, start_t, min_low, max_high = close_px, -1, 0.0, t, c, c
            else:
                break
    return bricks


def fetch_eurjpy_1m(days: int = LOOKBACK_DAYS, now: dt.datetime | None = None) -> pd.DataFrame:
    d, m = vpa._duka()
    now = (now or dt.datetime.now(dt.timezone.utc)).replace(tzinfo=None)
    c = d.fetch_candles(getattr(m, vpa.DUKA["EURJPY"]), 1, d.TimeUnit.MINUTE, d.OfferSide.BID, now - dt.timedelta(days=days), now)
    df = d.to_dataframe(c)
    if df.empty:
        return df
    df = df[["open", "high", "low", "close", "volume"]]
    df.index = pd.to_datetime(df.index, utc=True)
    df = df[~df.index.duplicated()].sort_index()
    return df


def scan_renko_fakeflip(mk_fn, sy_map, df: pd.DataFrame | None = None, now: dt.datetime | None = None) -> list[dict]:
    """Return EURJPY renko_fakeflip candidate(s) compatible with decide.py + place_levels.py."""
    now_utc = now or dt.datetime.now(dt.timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=dt.timezone.utc)
    if df is None:
        df = fetch_eurjpy_1m(LOOKBACK_DAYS, now_utc)
    if df is None or len(df) < 500:
        return []

    bricks = build_renko_1m(df, BRICK)
    if len(bricks) < 5:
        return []

    b0, b1, b2 = bricks[-1], bricks[-2], bricks[-3]
    age_min = (now_utc.timestamp() - b0["ts"]) / 60.0
    if age_min < 0 or age_min > MAX_SIGNAL_AGE_MIN:
        return []

    # FakeFlip Trap: b2 was dir d0, b1 flipped against (-d0), b0 snapped back to d0
    if not (b2["dir"] == b0["dir"] and b1["dir"] == -b0["dir"]):
        return []

    side = "BUY" if b0["dir"] == 1 else "SELL"
    px = float(df["close"].iloc[-1])
    pip = sy_map["EURJPY"][1]
    # Approximate 1H ATR for metadata/drift checks using 60-bar rolling range
    atr_est = float((df["high"].tail(60 * 14).max() - df["low"].tail(60 * 14).min()) / 14.0)
    atr_est = max(atr_est, BRICK)
    bar_ts = df.index[-1].isoformat()

    cand = mk_fn(
        "EURJPY",
        "renko_fakeflip",
        side,
        px,
        SL_BASE,
        SL_BASE * TP_MULT,
        atr_est,
        pip,
        f"EURJPY 15p Renko FakeFlip Trap (age {age_min:.0f}m, brick {b0['open']:.3f}->{b0['close']:.3f})",
        bar_ts=bar_ts,
    )
    cand["rsi"] = 50.0
    cand["renko_score"] = 3.5
    return [cand]
