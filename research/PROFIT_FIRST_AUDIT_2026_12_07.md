# Profit-First Forensic Self-Reflection (2026-12-07)

**Mandate:** Realized Net Profit (after spread, commission, and swap) is the **ONLY** KPI. Uptime, green pipelines, and trade volume are NOT progress.

## 1. Net Equity Reality Check (135 Closed Trades: 2026-11-05 → 2026-12-07)
- **Starting balance:** ~$20.05
- **Peak cumulative P&L:** **+$25.11** (~$45.16 balance, trade #115 on 2026-11-23)
- **Current cumulative P&L:** **+$18.32** (~$38.37 balance) — gave back **-$6.79 (-27% of peak profit)** over the last 20 trades
- **Max historical drawdown:** **-$13.94** (from +$11.15 down to -$2.79, **-44.7%** peak-to-trough)
- **Regime drift (brutal truth):**
  - Trades #1–50: 50.0% WR, +$5.97, PF 1.20
  - Trades #51–100: 50.0% WR, +$9.90, PF 1.40
  - **Last 20 trades (#116–135):** **30.0% WR (6W/14L)**, **-$6.79 net**, **-$0.340/trade expectancy**, **PF 0.52**
  - **Today (2026-12-07):** 3 consecutive losses (-$3.10) before noon UTC.

## 2. Where Was the Leak? (Raw Forensic Breakdown)
1. **5 Bleeding / Dead-Weight Pairs (41.5% of trades, 49.4% of gross losses, -$10.06 net):**
   - `GBPUSD`: 8 trades (1W/7L, 12.5% WR), **-$4.85**, PF 0.34
   - `NZDUSD`: 18 trades (8W/10L, 44.4% WR), **-$3.57**, PF 0.71 (also duplicates `AUDUSD` USD exposure)
   - `USDCAD`: 9 trades (3W/6L, 33.3% WR), **-$1.46**, PF 0.74
   - `USDJPY`: 20 trades (9W/11L, 45.0% WR), **+$0.21** (+$0.01/trade = pure spread churn)
   - `XAUUSD`: 1 trade (0W/1L), **-$0.39**
   - **Proven Winners (79 trades, +$28.38 net):** `AUDUSD` (+$11.04, 56.8% WR, PF 1.70), `EURUSD` (+$9.92, 53.3% WR, PF 1.68), `EURJPY` (+$6.27, 62.5% WR, PF 2.49), `GBPJPY` (+$1.15, 50.0% WR, PF 1.37).
2. **Asia Session Bleed (00:00–06:59 UTC):**
   - **35 trades (14W/21L, 40.0% WR), -$4.12 net, -$0.118/trade, PF 0.81, 29.6% of all gross losses.**
   - Contrast: **London (07–12 UTC)** = 39 trades, 51.3% WR, **+$12.76**, **PF 1.74**; **NY (13–20 UTC)** = 54 trades, 50.0% WR, **+$6.66**, PF 1.21.
   - Today's `EURUSD` (01:35Z) and `AUDUSD` (03:35Z) were both Asia entries stopped out at London open.
3. **Playbooks:** `mean_revert` = 0W/1L (-$1.29); `breakout` = 9W/11L (45% WR, +$1.38 over 20 trades, PF 1.14). Core earners are `trend_pullback` (+$7.52, PF 1.25) and `impulse` (+$1.03, PF 1.52).

## 3. Expectancy & Edge Audit
- **Overall (135 trades):** WR **48.15%** | Avg Win **$1.43** | Avg Loss **-$1.07** | Win/Loss **1.34R** | Expectancy **+$0.136/trade** (+0.127R) | PF **1.25**.
- **Recent 20 trades:** WR **30.0%** | Avg Win **$1.24** | Avg Loss **-$1.02** | Expectancy **-$0.340/trade** | PF **0.52** (negative edge when unfiltered).

## 4. Automation Bias Identified
- Firing every 15 minutes with no daily loss cap caused immediate re-entry (`EURJPY` at 08:01Z right after `AUDUSD` stopped at 07:45Z) and a 4th trade (`GBPJPY`) after already losing -$3.10 in one morning.
- Opening `EURUSD SELL` + `AUDUSD SELL` simultaneously doubled single-factor USD risk.

## 5. Hard Profit-Lock & Risk Architecture (Enforced in Code 2026-12-07)
1. **Symbol Whitelist (`decide.py`):** `ALLOWED_SYMS = {'EURUSD', 'AUDUSD', 'EURJPY', 'GBPJPY'}` — all 5 negative/flat pairs cut immediately.
2. **Session Gate (`decide.py`):** `ACTIVE_UTC_HOURS = range(7, 21)` — London + NY only; Asia (00–06Z) & rollover (21–23Z) hard-blocked for new entries.
3. **Playbook Gate (`decide.py`):** `mean_revert` killed; `breakout` requires `score >= 4.0`.
4. **USD Correlation Guard (`decide.py` + `boom_runner.py`):** Never hold two same-direction USD bets simultaneously.
5. **Hard Daily Loss Cap (`boom_runner.py`):** `DAILY_LOSS_CAP = -$2.00` realized UTC-day P&L → zero new entries until `00:00 UTC` next day.
6. **Trailing Equity Profit-Lock (`boom_runner.py`):** Track `peak_equity` high-water mark; if `equity < 0.85 * peak_equity` (15% drawdown from peak), throttle to **max 1 open slot** and require **`score >= 4.5`** until equity recovers above `90%` of peak.
