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

## Milestone C — Risk hardening & Profit-First architecture (COMPLETED Dec 7–15 2026)

- [x] Generalized `USD + JPY` currency-direction correlation guard (`decide.py` + `boom_runner.py`), universal `2h` post-close cooldown, `-$1.50` UTC daily loss cap, and `15%` trailing equity DD profit-lock.
- [x] Hard 4-pair whitelist (`EURUSD`, `AUDUSD`, `EURJPY`, `GBPJPY`) and London/NY `07:00–20:59 UTC` session gate.
- [x] 36 offline unit tests (`research/test_live_risk.py`, `tests/test_security.py`, `tests/test_cloud_runner.py`, `tests/test_bayesian_learn.py`) + Bandit SAST + Gitleaks CI.

## Milestone D — Quantitative edge & online learning (IN PROGRESS)

- [x] Upgraded `learn.py` to v2 (Bayesian EWME + Page-Hinkley CUSUM drift quarantine + 72h probation) + global `MIN_TAKE_SCORE = 3.5` + `breakout sent_align > 0`.
- [x] Deployed `EURJPY` 15p `renko_fakeflip` (`renko_live.py`, 180d PF `2.03`, 3/3 regimes) and `ER10/ADX/VR4` regime gate on `trend_pullback`.
- [ ] Monitor live `renko_fakeflip` and `trend_pullback` probation performance; evaluate `impulse` under `learn.py` v2.
- [ ] Trailing / breakeven: backtest first; **default remains fixed SL/TP**. Promote only with clear OOS evidence.

## Milestone E — Account growth (human-paced)

- Samuel decides deposits. The bot can show capacity (risk per trade vs equity, distance to the $14 hard stop) when asked.
- Document a size-step policy only when equity supports it; size changes are not made by shrinking stops.
- Summary and journal handling for deposits and withdrawals.

## Out of scope unless Samuel asks

- Trading a second Exness account or a prop-firm account from this same project without a separate rules review.
- Rebuilding a trailing system just because an older backtest folder exists on the box.
- Connecting MCP connectors; none are required for this bot.
- Note: `amoakoh22/exness-bot` is intentionally **public** to unlock unlimited $0/month GitHub Actions `windows-latest` minutes, protected by CI Gitleaks, Bandit SAST, encrypted GitHub Secrets, and strict log/balance masking.
