# Exness Bot (Boom) — Cloud Operations Handover

**Last updated:** 2026-12-07 04:15 UTC (Africa/Accra, UTC+0)
**Status:** Live, autonomous, 100% cloud-hosted (**$0/month**, zero local PC dependency)
**Repositories:**
- Bot & decision engine: `amoakoh22/exness-bot` (`main`)
- Live public dashboard: `amoakoh22/boom-terminal` → https://amoakoh22.github.io/boom-terminal/

---

## 1. Current Architecture (Live since 7 Dec 2026)

1. **Scheduler (`cron-job.org`, free tier, no credit card)**:
   - Fires HTTP `POST https://api.github.com/repos/amoakoh22/exness-bot/dispatches` with body `{"event_type":"scheduled-boom"}` in `Africa/Accra` (UTC+0).
   - *Why external trigger?* GitHub Actions' built-in `schedule:` cron silently delayed/dropped hourly slots; `repository_dispatch` executes within ~3 seconds every time. Off-peak `schedule:` (`13 * * * 1-4`, `13 0-21 * * 5`, `13 21-23 * * 0`) remains in the workflow as a secondary backup.
2. **Cloud Runner (`.github/workflows/boom-windows-cloud-247.yml` on `windows-latest`)**:
   - `amoakoh22/exness-bot` is public → unlimited free GitHub Actions minutes ($0/month).
   - Restores Exness MetaTrader 5 (`C:\MT5-Exness\terminal64.exe`, installed silently from MetaQuotes CDN `exness5setup.exe`) from `actions/cache@v4` (`mt5-Windows-v1`).
   - Restores gitignored `research/daily_summary_state.json` from private rolling `actions/cache@v4` (`daily-state-*`, never committed to git).
   - Writes temporary ASCII `C:\MT5-Exness\config\cloud_algo.ini` with `[Experts] Enabled=1`, `AllowLiveTrading=1`, `Account=0`, `Profile=0` and pre-starts `terminal64.exe /portable /config:cloud_algo.ini` so `mt5.order_send()` never hits `retcode=10027 (AutoTrading disabled by client)`.
   - Runs `python boom_runner.py` with `EXNESS_MT5_TERMINAL_PATH=C:\MT5-Exness\terminal64.exe`, `EXNESS_MT5_PORTABLE=1`, `EXNESS_MT5_SERVER=Exness-MT5Real30`.
   - Stops `terminal64.exe` and deletes `cloud_algo.ini` on exit.
3. **State & Dashboard Sync**:
   - Commits updated `research/trade_journal.jsonl`, `research/open_reasons.json`, `research/learn_weights.json`, `dashboard/data/data.json`, and `dashboard/data/runs.json` back to `amoakoh22/exness-bot` `main` (`[skip ci]`, rebase-safe push).
   - Mirrors scrubbed `dashboard/` + `.nojekyll` to `amoakoh22/boom-terminal` `main` via `BOOM_TERMINAL_TOKEN` so https://amoakoh22.github.io/boom-terminal/ stays live.
4. **Local Windows PC Cutover (Completed 6 Dec 2026)**:
   - All local Task Scheduler jobs are **Disabled**: `Exness-Bot-Boom-247`, `Exness-Bot-MT5-Autostart`, `Exness-Bot-Watchdog`. Only the cloud runner trades `#…4937`.

---

## 2. Secrets & Token Rotation (Names Only — Never Commit Values)

### GitHub Repository Secrets (`amoakoh22/exness-bot → Settings → Secrets and variables → Actions`)
| Secret Name | Purpose |
| --- | --- |
| `EXNESS_MT5_LOGIN` | Exness Real `#…4937` MT5 login ID (masked in all logs) |
| `EXNESS_MT5_PASSWORD` | Exness Real `#…4937` MT5 trading password (wiped from env right after `attach_mt5()`) |
| `BOOM_TERMINAL_TOKEN` | Fine-grained GitHub PAT (`Contents: Read and write` scoped only to `amoakoh22/boom-terminal`) |
| `NTFY_TOPIC` *(optional)* | Not set (Samuel receives automatic Exness notifications) |
| `HC_PING_URL` *(optional)* | Optional dead-man switch URL |

### External `cron-job.org` Token
- Fine-grained GitHub PAT `cronjob-dispatch-trigger` (`Contents: Read and write` on `amoakoh22/exness-bot` and `amoakoh22/bg-prop-firm-guru`).
- **Rotation due:** **2027-03-07** (90-day expiration). Regenerate on GitHub and update the `Authorization: Bearer ...` header in `cron-job.org` before that date.

---

## 3. Verified Live Milestones (as of 2026-12-07 04:15 UTC)

- **Cloud MT5 login & history sync**: `sync_journal()` includes a `4 × 3s` retry loop + `+1 day` server-TZ buffer; caught up all missed closes into `research/trade_journal.jsonl` (132 trades, 65W/67L, 49.24% WR, net +$21.42) and refreshed `research/learn_weights.json`.
- **Live cloud order execution**:
  - `2026-12-07T01:35Z` (`run 47729782748`): `OPEN EURUSD SELL trend_pullback 0.01 fill=1.08205 sl=1.08316 tp=1.08047`
  - `2026-12-07T03:35Z` (`run 47743159644`): `OPEN AUDUSD SELL trend_pullback 0.01 fill=0.65817 sl=0.65911 tp=0.65690`
- **Unattended scheduled runs**: `cron-job.org` fired `repository_dispatch` automatically with `conclusion: success` at `03:45:05Z`, `04:00:03Z`, and `04:10:02Z`.
- **CI & security**: Gitleaks secret scan, Bandit SAST (0 Medium/High), and 32 offline unit tests (`research/test_live_risk.py`, `tests/test_security.py`, `tests/test_cloud_runner.py`) all pass on `main`.
- **Cloud dev environment**: `.agents/environment.json` auto-installs Linux dependencies (`yfinance`, `pandas`, `numpy`, `dukascopy_python`, `bandit`) and exports `BOOM_ROOT` in new cloud agent sessions.

---

## 4. Standing Risk & Safety Rules (Unchanged — See `AGENTS.md`)

- `0.01` lots only; max `~$2.00` spread-inclusive risk (never squeeze stops).
- Hard stop equity `$14.00` (place nothing, notify Samuel).
- Max `2` open positions on different symbols; fixed SL/TP only (no trailing, never move stops except one-time post-fill STOPFIX correction).
- Skip spread `> 3 pips` FX or `> $1.50` gold; `±30 min` high-impact news block on new entries only.
- Streak guard (`STREAK_ON=3`, `STREAK_MIN_SCORE=4.0`, `STREAK_COOL_H=2.0`).
- Every close must hit `research/trade_journal.jsonl` and refresh `learn.py`.
- Public log safety: `security_utils.mask_text(..., mask_balance=True)` redacts logins, passwords, tokens, tickets, balances, and URLs before printing.

---

## 5. Manual Operations & Troubleshooting

Trigger manual runs from GitHub Actions (**Actions → Exness Bot (Boom) Free Cloud 24/7 → Run workflow**) or CLI:

- **Dry-run (no orders, no commits)**:
  `gh workflow run boom-windows-cloud-247.yml --repo amoakoh22/exness-bot --ref main -f dry_run=true -f ignore_hours=true`
- **Sync journal + dashboard only (no new orders)**:
  `gh workflow run boom-windows-cloud-247.yml --repo amoakoh22/exness-bot --ref main -f dry_run=false -f ignore_hours=true -f sync_only=true`
- **Live run right now**:
  `gh workflow run boom-windows-cloud-247.yml --repo amoakoh22/exness-bot --ref main -f dry_run=false -f ignore_hours=false -f sync_only=false`
- **Alternative MetaApi REST runner**: `boom_cloud_runner.py` + `.github/workflows/boom-cloud-247.yml` are preserved in the repo as a manual-only backup if a REST bridge is ever preferred over Windows MT5.
