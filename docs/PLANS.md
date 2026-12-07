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

- [ ] **Correlation guard:** AUDUSD and NZDUSD sells have been allowed together as two slots, which is a correlated bet on a strong dollar (~$2 combined risk). Decide and implement a rule (for example: block a second same-direction USD-risk pair when the first is open, or haircut combined risk). Do not add this live until the rule is explicit.
- [ ] News-block tuning: the ±30-minute high-impact window is a starting point. Study misses (for example an EURUSD stop around a PPI release when the trade was opened earlier — the block correctly does not touch open trades) vs skipped good entries. Any change stays "new entries only".
- [ ] Confirm live broker spread is what `place_levels.py` sees, and that `scan_multi.py`'s 2-pip / $0.30 *allowance* is only an estimate.

## Research (not live until evidence)

- [ ] Trailing stop and breakeven research is **pending backtests**. Live rule remains fixed SL/TP only; never move stops. Older trailing files on the box were not promoted.
- [ ] Playbook weight tuning: `learn.py` steps are coarse (thresholds at 3 and 5 trades). Ideas: decay older trades, cap symbol penalties so one pair is not frozen, or require a minimum sample before a large negative adjustment. Keep changes small and journaled.
- [ ] VPA integration: many Samuel/book patterns are coded but disabled or weak-tier after the 2018–26 backtests (`research/vpa/`, `research/books/`). Use live `learn.py` once a pattern has 3+ trades; do not blindly re-enable parked patterns.
- [ ] Impulse and mean reversion still have tiny live samples (4 and 1 trades at copy time). Do not declare them proven.

## Account growth

- [ ] Deposit milestones are Samuel's decision (he asked earlier how much to deposit; the bot must not nag). Ideas to present when he asks: keep 0.01 lots until equity is comfortably above a chosen multiple of the $14 hard stop; only then consider a documented step-up. Never raise size by tightening stops.
- [ ] After a deposit, update daily-summary reconciliation (previous balance + P&L will not equal current balance unless the deposit is listed).

## Hygiene

- [ ] Keep a ticket on every journal row (newer rows already do this in the note).
- [ ] Add a dry-run flag so `decide.py` / placement can be rehearsed without `order_send`.
- [ ] Create the GitHub issues in `ISSUES.md` only when Samuel wants them on `Catalpa-Automations/exness-bot`.
