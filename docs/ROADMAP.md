# Roadmap

A suggested order of work after this repo exists on the PC. Dates are not commitments. Africa/Accra time.

## Milestone A — Safe cutover (COMPLETED 7 Dec 2026)

- [x] Migrated to 100% free GitHub Actions `windows-latest` cloud runner (`.github/workflows/boom-windows-cloud-247.yml`) triggered via `cron-job.org` (`repository_dispatch: scheduled-boom`).
- [x] Passed `--dry-run`, `--sync-only`, live `order_send`, and consecutive unattended scheduled runs.
- [x] Disabled all local Windows PC Task Scheduler tasks (`Exness-Bot-Boom-247`, `Exness-Bot-MT5-Autostart`, `Exness-Bot-Watchdog`) so only the cloud runner trades `#…4937`.
- [x] Auto-publishes scrubbed live dashboard to https://amoakoh22.github.io/boom-terminal/.

## Milestone B — Native MT5 execution quality (COMPLETED)

- [x] Orders and post-fill STOPFIX SL/TP modifications go through the MetaTrader5 Python API (`boom_runner.py`, with `cloud_algo.ini` enabling Algo Trading and `4 × 3s` history-sync retry).
- [x] Path and env cleanup (`BOOM_ROOT`, all credentials in encrypted GitHub Secrets, log masking via `security_utils.py`).
- [ ] Optional: pull technical bars from MT5 instead of (or as a check on) yfinance, still gating stale data.

## Milestone C — Risk hardening on the same strategy

- Correlation guard for same-dollar exposures (for example AUDUSD + NZDUSD).
- Review of the news window using the live journal, without changing the "block new entries only" principle.
- [x] Offline unit tests for the $2 cap, 0.01 lots, spread caps, secret masking, and cloud runner (`research/test_live_risk.py`, `tests/test_security.py`, `tests/test_cloud_runner.py`).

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
- Note: `amoakoh22/exness-bot` is intentionally **public** to unlock unlimited $0/month GitHub Actions `windows-latest` minutes, protected by CI Gitleaks, Bandit SAST, encrypted GitHub Secrets, and strict log/balance masking.
