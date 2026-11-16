# STOPFIX — 2026-11-09 (Accra/GMT)
Backups: decide.py.bak_stopfix, scan_multi.py.bak_stopfix, learn.py.bak_stopfix (unchanged), research/test_live_risk.py.bak_stopfix

## Root cause
scan_multi.mk() applied the 8-pip floor to the yfinance close `px` and emitted ABSOLUTE SL/TP prices.
The routine typed those absolute prices into MT5. Broker fill differed from px (AUDUSD px 0.69099 -> fill 0.69072,
EURUSD 1.12070 -> 1.12044, NZDUSD ~0.56123 -> 0.56101), so fill->SL shrank to 5.3/5.4/5.8 pips. Floor existed for
breakout (max(8 pips, 0.75 ATR)); pip sizes were correct. Second issue: in those same 3 breakouts the fill was already
BACK INSIDE the 20h range (fill < hi20), i.e. the breakout was gone by the time we entered.

## Fix
- mk(): base = max(technical stop, floor 8p / 10p mean_revert); sl_dist = base + spread allowance (2p FX, $0.30 gold),
  measured from the FILL (ask for BUY, bid for SELL); tp_dist = max(R x base, 1.2 x sl_dist) (mean_revert: EMA20).
  risk = sl_dist x USD/unit (numerically = the old (stop + spread) formula; $2 cap unchanged).
- decide.py: risk/floor check on sl_dist; skip if sl_dist < floor + spread; skip if newest yfinance 1H bar > 130 min old;
  writes research/decide_takes.json and prints a PLACE: line per TAKE.
- NEW place_levels.py SYM BID ASK [--fill PRICE]: SL/TP from live ask/bid (live spread), ABORT if spread > cap,
  mid drifted > max(3 pips, 0.30 ATR) from signal, breakout back inside its 20h level, trend_pullback on wrong side of
  EMA20, mean_revert target < 1.2x stop, risk > $2. --fill gives MODIFY_TO levels after the fill.
- Fixed SL/TP only. Stop multipliers (k) NOT changed (see backtest).

## Routine change needed (not applied to the routine prompt by this task)
Before submitting: read bid/ask -> `python3 /workspace/place_levels.py SYM BID ASK`; ABORT => skip.
After fill: `python3 /workspace/place_levels.py SYM BID ASK --fill FILL` and set SL/TP to MODIFY_TO if different.
Also: decide.py does not know open positions — skip TAKEs on symbols already open.

## Evidence
loss_table.csv / mfe_stale.csv (last 10 losses), bt_out_sp1.5.txt / bt_out_sp1.0.txt (2y 1H stop-width backtest).
