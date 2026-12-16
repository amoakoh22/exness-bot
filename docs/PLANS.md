# Plans — open to-dos and ideas

This is a working list, not a live change log. Research ideas stay off the live account until they are coded, backtested, and still fit the standing risk rules (0.01 lots, ~$2 risk, fixed SL/TP, $14 hard stop). Samuel's Nov 10 order was to keep trading live and adapt from results, not to pause for a research programme.

## Cutover (completed 7 Dec 2026 — 100% cloud)

- [x] Stopped old Grok Bot / box routine and disabled all local Windows PC Task Scheduler tasks (`Exness-Bot-Boom-247`, `Exness-Bot-MT5-Autostart`, `Exness-Bot-Watchdog`).
- [x] Deployed 100% free GitHub Actions `windows-latest` cloud runner (`.github/workflows/boom-windows-cloud-247.yml`) with cached Exness MT5 (`C:\MT5-Exness\terminal64.exe`) and `cloud_algo.ini` enabling Algo Trading.
- [x] Verified `--dry-run`, `--sync-only`, live `order_send`, journal/learn auto-commit, and live `boom-terminal` dashboard auto-publish.
- [x] Wired unattended `cron-job.org` `repository_dispatch` trigger (`scheduled-boom`) and verified consecutive unattended runs.
- [ ] Rotate `cronjob-dispatch-trigger` GitHub fine-grained PAT before **2027-03-07**.

## Execution

- [x] Replaced web-terminal clicking with the MetaTrader5 Python API (`boom_runner.py` with `order_send`, post-fill `--fill` STOPFIX modify, and `4 × 3s` history-sync retry).
- [x] Parameterized `/workspace` paths to `BOOM_ROOT` / `Path(__file__).parent` across all active scripts.
- [x] Added `--dry-run`, `--ignore-hours`, and `--sync-only` flags to `boom_runner.py`.
- [x] Built optional MetaApi REST cloud adapter (`boom_cloud_runner.py` + `tests/test_cloud_runner.py`) as a manual backup.
- [ ] Optional: use MT5 1H bars and live bid/ask for technicals so the stack is not tied to delayed yfinance (keep the 130-minute stale-bar idea if Yahoo stays in the mix).
- [ ] Optional: pass broker close timestamp (`dout.time`) to `journal_append.py` for exact close timestamps during multi-day catch-ups.

## Risk and portfolio

- [x] **Correlation guard (Dec 7–9):** Generalized `ccy_exposures` guard in `decide.py` + `boom_runner.py` blocks overlapping same-direction `USD` or `JPY` exposures across the 2 open slots.
- [x] **Profit-First Hard Guardrails (Dec 7–15):** Hard 4-pair whitelist (`EURUSD`, `AUDUSD`, `EURJPY`, `GBPJPY`), London/NY `07–20Z` session gate, `mean_revert` cut, universal `2h` post-close symbol cooldown, `-$1.50` UTC daily loss cap, and `15%` equity DD profit-lock (`1` slot + `score >= 4.5`).
- [ ] News-block tuning: the ±30-minute high-impact window is a starting point. Any change stays "new entries only".

## Research (verified vs rejected — see `HANDOVER.md`)

- [x] **Bayesian `learn.py` v2 (Dec 12–15):** Upgraded to Exponentially-Weighted Moving Expectancy (`half_life=10`), Beta(2,2) posterior, PF-based scoring, Page-Hinkley CUSUM drift quarantine (`72h` → probation), and global `MIN_TAKE_SCORE = 3.5` + `breakout sent_align > 0` in `decide.py`.
- [x] **Regime math on `trend_pullback` (Dec 12):** Added `4H EMA20/50` + `1H EMA20` slope + `Kaufman ER(10) >= 0.30` & `ADX(14) >= 22` & `VR(4) >= 1.05` in `scan_multi.py` (180d walk-forward verified).
- [x] **Renko FakeFlip (`EURJPY` 15p, Dec 9):** Deployed `renko_live.py` (`PF 2.03`, 3/3 regimes over 180d). `GBPJPY` Renko and `XAUUSD` Renko rejected.
- [x] **Rejected OOS (Dec 12):** Walk-Forward L2-Logistic Meta-Labeler (`PF 0.56–0.86`) and 1H 20-bar Liquidity Sweep (`PF 0.91–0.96`) failed 180d walk-forward and were not shipped.
- [ ] Trailing stop and breakeven research remains **pending backtests**. Live rule remains fixed SL/TP only; never move stops.

## Account growth

- [ ] Deposit milestones are Samuel's decision (he asked earlier how much to deposit; the bot must not nag). Ideas to present when he asks: keep 0.01 lots until equity is comfortably above a chosen multiple of the $14 hard stop; only then consider a documented step-up. Never raise size by tightening stops.
- [ ] After a deposit, update daily-summary reconciliation (previous balance + P&L will not equal current balance unless the deposit is listed).

## Hygiene

- [ ] Keep a ticket on every journal row (newer rows already do this in the note).
- [ ] Add a dry-run flag so `decide.py` / placement can be rehearsed without `order_send`.
- [ ] Create the GitHub issues in `ISSUES.md` only when Samuel wants them on `Catalpa-Automations/exness-bot`.
