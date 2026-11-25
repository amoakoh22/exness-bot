# Plans — open to-dos and ideas

This is a working list, not a live change log. Research ideas stay off the live account until they are coded, backtested, and still fit the standing risk rules (0.01 lots, ~$2 risk, fixed SL/TP, $14 hard stop). Samuel's Nov 10 order was to keep trading live and adapt from results, not to pause for a research programme.

## Cutover (needs a human)

- [ ] Samuel confirms when the Grok Bot / box hourly routine should stop trading account #223914937.
- [ ] Before that, run `antigravity-migration/SETUP_PROMPT.md` on the Windows PC (install, path adaptation, read-only MT5 attach). Setup must not place trades.
- [ ] Run `antigravity-migration/TEST_RUN_PROMPT.md` and compare MT5 positions and history to `research/trade_journal.jsonl`.
- [ ] Enable the Africa/Accra hourly automation on the PC only after the box routine is no longer placing orders. Never double-trade the account.
- [ ] Re-read open tickets from MT5 at cutover. The 16 Nov 2026 snapshot (EURUSD 154379763, USDCAD 154462092) may already be closed.

## Execution

- [ ] Replace web-terminal clicking with the MetaTrader5 Python API (`order_send` with SL/TP attached, `--fill` modify if the broker dropped levels).
- [ ] Parameterize hardcoded `/workspace` paths to `BOOM_ROOT` / `Path(__file__).parent` in the *project copies only*.
- [ ] Prefer initialize-without-password against the already-open terminal. Document the Exness `terminal64.exe` path on this PC.
- [ ] Optional: use MT5 1H bars and live bid/ask for technicals so the stack is not tied to delayed yfinance (keep the 130-minute stale-bar idea if Yahoo stays in the mix).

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
