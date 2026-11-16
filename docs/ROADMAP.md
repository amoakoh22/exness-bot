# Roadmap

A suggested order of work after this repo exists on the PC. Dates are not commitments. Africa/Accra time.

## Milestone A — Safe cutover (first)

Goal: the same bot, same rules, running on Antigravity + MT5 desktop, with one execution path only.

- Set up the Windows project from `antigravity-migration/SETUP_PROMPT.md` (no orders).
- Pass the dry-run in `TEST_RUN_PROMPT.md`.
- Human cutover: stop the box web-terminal routine, then enable the PC hourly cron (`10 * * * 1-4`, Friday `00–21`, Sunday `21–23`, `CRON_TZ=Africa/Accra`).
- First live week: message only on opens, closes, the ~07:10 summary, hard stop, or sign-in; daily summary must reconcile.

## Milestone B — Native MT5 execution quality

- Orders and SL/TP modifications go only through the MetaTrader5 Python API.
- Optional: pull technical bars from MT5 instead of (or as a check on) yfinance, still gating stale data.
- Path and env cleanup (`BOOM_ROOT`, no passwords in source).

## Milestone C — Risk hardening on the same strategy

- Correlation guard for same-dollar exposures (for example AUDUSD + NZDUSD).
- Review of the news window using the live journal, without changing the "block new entries only" principle.
- Tests for the $2 cap, 0.01 lots, two-slot cap, and $14 hard stop.

## Milestone D — Research that may or may not graduate

- Trailing / breakeven: backtest first; **default remains fixed SL/TP**. Promote only with clear evidence and Samuel's awareness that this would change a standing rule.
- `learn.py` refinements and playbook weight tuning from the growing journal.
- VPA / book-pattern re-enablement only where live or out-of-sample evidence supports it.
- Impulse and mean-reversion sample growth; no premature conclusions.

## Milestone E — Account growth (human-paced)

- Samuel decides deposits. The bot can show capacity (risk per trade vs equity, distance to the $14 hard stop) when asked.
- Document a size-step policy only when equity supports it; size changes are not made by shrinking stops.
- Summary and journal handling for deposits and withdrawals.

## Out of scope unless Samuel asks

- Trading a second Exness account or a prop-firm account from this same project without a separate rules review.
- Rebuilding a trailing system just because an older backtest folder exists on the box.
- Connecting MCP connectors; none are required for this bot.
- Publishing this repo as public (it should stay private).
