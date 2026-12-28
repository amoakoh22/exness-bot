# Exness Bot (Boom) — Full Technical & Quant Handover

**Last updated:** 2026-12-28 18:35 UTC (Africa/Accra, UTC+0)
**Status:** Live, autonomous, 100% cloud-hosted (**$0/month**, zero local PC dependency)
**Repositories:**
- Bot, decision engine & research: `amoakoh22/exness-bot` (`main`)
- Live public KPI terminal: `amoakoh22/boom-terminal` → https://amoakoh22.github.io/boom-terminal/
- Companion prop-firm bot: `amoakoh22/bg-prop-firm-guru` → https://amoakoh22.github.io/bg-terminal/

> **If this VM dies tomorrow:** Clone `amoakoh22/exness-bot` (`main`), read `AGENTS.md` + this `HANDOVER.md`, and run `.agents/environment.json` setup. All live state (`research/trade_journal.jsonl`, `research/open_reasons.json`, `research/learn_weights.json`, `dashboard/data/data.json`, `dashboard/data/runs.json`) is committed directly on `main` after every cloud run.

---

## 1. Live Ledger Snapshot (as of 2026-12-28 17:17 UTC)

- **Account:** Exness Real `#…4937` ("Boom", server `Exness-MT5Real30`, hard stop equity `$14.00`, `0.01` lots fixed).
- **Lifetime Realized Net P&L (`169` trades):** **+$12.95** (`77W / 92L`, `45.6% WR`, **PF `1.13`**, expectancy **+$0.077/trade**, avg win `+$1.51`, avg loss `-$1.12`, max DD `$14.28`, streak: `8L`).
- **Peak Cumulative P&L:** **+$25.11** (Nov 23, 2026, trade #115 — `-$12.16` / `-48.4%` drawdown from peak).
- **Estimated Balance / Equity:** **~$33.00** (`~$20.05` starting baseline + `+$12.95` realized; `0/2` open positions).
- **Dec 28 Forensic Autopsy & Autonomous Fixes Shipped:**
  - `BUY` lost on **8/8 pairs** (`17W/37L`, `-$14.07`, PF `0.65`) while `SELL` earned `+$27.02` (`52.2% WR`, PF `1.43`) during Jun–Dec's 6-month downtrend (`EURUSD -6.2%`, `AUDUSD -6.2%`, `EURJPY -6.0%`, `GBPJPY -2.7%`).
  - Two weekend/holiday holds (`GBPJPY -$1.85`, `AUDUSD -$2.39` with `$1.50` gap slippage past `$0.89` SL) cost `-$4.24` (35% of drawdown).
  - **Shipped (offline 180d + live verified, `research/dec28_macro_weekend_sim.py`):**
    1. Strictly causal completed-day **`1D` Macro Trend Gate** (`scan_multi.py` + `decide.py`): blocks counter-`1D EMA20` entries on `breakout`, `impulse`, `trend_pullback` (and counter-`1D EMA20/50` on `trend_pullback`). Live counterfactual: `PF 1.13 → 1.57`, `+$12.95 → +$25.64`; 180d regime-gated `TP`: `PF 1.22 (+$4.13) → PF 2.02 (+$10.77, 60.0% WR, DD $3.52)`; cuts counter-trend `breakout` losses by 65% and `impulse` by 56%.
    2. **Friday `>= 12:00 UTC` entry cutoff** (`decide.py`): 180d `PF 0.88 → 0.92`, `DD $103.35 → $76.05`, `0/3 → 2/3` regimes.
    3. **Friday `>= 20:00 UTC` pre-weekend flatten** (`boom_runner.py`): closes open trades cleanly before market close to kill weekend gap slippage past `$2.00`.
    4. **Kept `impulse` (NOT blindly cut):** Removing `impulse` hurt 180d portfolio (`-$44.33 → -$54.03`; with BayesPH `+$10.12 → -$2.58`); `1D` macro filter + BayesPH handles it cleanly.

---

## 2. Where Our Verified Edge IS (Live + 180-Day Walk-Forward)

Every active filter below was validated on **our own live journal** and/or **180-day (733,770 1-minute Dukascopy bars) 3-regime walk-forward simulation** (`research/quant_counterfactual_sim.py`, `research/renko_180d_stress.py`):

| Component | File(s) | Live / OOS Proof | Status |
|---|---|---|---|
| **Sentiment-Aligned `breakout`** (`score >= 4.0` AND `sent_align > 0`) | `scan_multi.py`, `decide.py` | **#1 live edge:** `27` lifetime trades, `59.3% WR`, `+$0.52` avg, **`ew_pf 3.84`**, **`7W / 0L` (+$12.69)** since Dec 10. | **ACTIVE (`adj +1.0`)** |
| **Bayesian EWME + Page-Hinkley Drift Quarantine** (`half_life=10`, `Beta(2,2)`, `ph_lambda=4.0`, 72h quarantine → probation) | `learn.py` v2, `decide.py` | Causal replay on our 156 live trades: **PF `1.23 → 2.02`**, **MaxDD `$14.28 → $6.50`**, **Exp `+$0.134 → +$0.455`** (`52` trades, `+$23.66`). On 180d 1M stream: turned `-$61.95` (`DD $103`) into `+$9.84` (`PF 1.41`, `DD $7.11`). Live proof: auto-quarantined `trend_pullback` (`ew_pf 0.62`, `ph_drop 12.98`) & auto-penalized `impulse` (`-1.5`) after Dec 16 loss. | **ACTIVE** |
| **Global Score Floor (`MIN_TAKE_SCORE = 3.5`) + Probation Pre-Penalty Check** | `decide.py` | Blocks low-conviction `score = 1.0/2.0/2.5` trades and gives `learn.py` penalties real blocking power. Probation after 72h checks pre-penalty `raw_score >= 4.0 & sa > 0` to prevent double-penalty deadlock. | **ACTIVE** |
| **Regime-Gated `trend_pullback`** (`4H EMA20/50` + `1H EMA20` slope + `Kaufman ER(10) >= 0.30` + `ADX(14) >= 22` + `VR(4) >= 1.05`) | `scan_multi.py` | 180d 3-regime walk-forward swung `trend_pullback` from `PF 0.87 / -$95.13` (`951` trades) to **`PF 1.22 / +$4.13` (`27` trades, `DD $5.45`, 2/3 regimes positive)**. Currently in Bayesian quarantine until `2026-12-17 07:12 UTC`, then probation. | **QUARANTINED → PROBATION** |
| **`EURJPY` 15p `renko_fakeflip`** (`22.5p` base SL, `2.5R` TP, `35m` max age, `tech = 3.5`) | `renko_live.py`, `decide.py` | 180d 3-regime stress test: `47` trades, `51.1% WR`, **`PF 2.03`**, **+$37.42**, `DD $7.76`, **3/3 regimes positive** (`Jun–Jul +$5.1`, `Aug–Sep +$13.7`, `Oct–Dec +$18.6`). Deployed Dec 9; awaiting first live trigger (~1.3/week). | **ACTIVE** |
| **VPA (Anna Coulling) Layer** | `vpa.py`, `books_rules.py`, `decide.py` | `1W / 0L` (+$2.16 on `vpa_upthrust`); pooled `vpa` family weighting until 3 own trades. | **ACTIVE** |
| **Hard Profit-First Guardrails** | `decide.py`, `boom_runner.py` | Whitelist (`EURUSD`, `AUDUSD`, `EURJPY`, `GBPJPY`), London+NY `07:00–20:59 UTC` only, `USD + JPY` currency-direction correlation guard, universal `2h` post-close symbol cooldown, `-$1.50` UTC daily loss cap, `15%` equity DD profit-lock (`1` slot + `score >= 4.5`). | **ACTIVE** |

### Current Live `learn_weights.json` (v2, as of 2026-12-16 20:12 UTC)
- **Playbooks:** `breakout` (`n=27, WR 59.3%, ewPF 3.84, adj +1.0`), `vpa_upthrust` (`n=1, WR 100%, adj 0.0`), `impulse` (`n=8, WR 37.5%, ewPF 0.82, adj -1.5`), `trend_pullback` (`n=63, WR 44.4%, ewPF 0.62, ph_drop 12.98, QUARANTINED, adj -1.5`), `mean_revert` (`CUT`).
- **Whitelist Symbols:** `EURJPY` (`ewPF 1.59, adj +1.0`), `AUDUSD` (`ewPF 1.42, adj +0.5`), `EURUSD` (`ewPF 1.38, adj +0.5`), `GBPJPY` (`ewPF 1.00, adj 0.0`).

---

## 3. What Does NOT Work / Was Tested & Rejected (Do NOT Re-Try Blindly)

Future agents must **not** waste time re-introducing these proven losers:

1. **Cut Symbols (`GBPUSD`, `NZDUSD`, `USDCAD`, `USDJPY`, `XAUUSD`):** Caused `49.4%` of gross losses (`-$10.06` net) in the Dec 7 forensic audit (`research/PROFIT_FIRST_AUDIT_2026_12_07.md`).
2. **`XAUUSD` (Gold) under `$2.00` Risk Cap:** Failed **every** Renko brick size (`$0.50–$5.00`, OOS PF `0.40–0.84`) in `research/renko_breakthrough_backtest.py` because a `$1.65` stop sits inside Gold's `$2–$4` 1-minute noise floor. Keep cut until account equity supports `$6–$10` stops.
3. **Asia (`00–06Z`) & Rollover (`21–23Z`) Entries:** Lost `-$4.12` (`40% WR`, `29.6%` of gross losses) in live history.
4. **`mean_revert` Playbook:** Hard-cut (`0% WR`, `-$1.29`).
5. **Unfiltered 1H `breakout` (without `sent_align > 0`):** Lost `-$144.57` (`PF 0.76`, `0/3` regimes) over 180d. Macro sentiment alignment is mandatory.
6. **Unfiltered `trend_pullback` & Old `4H EMA50 vs EMA200` Lag:** `EMA200` (45-day lag) kept the bot stuck `SELL` through a 3-day rally (6 straight losses Dec 7–9); raw `trend_pullback` lost `-$95.13` (`PF 0.87`) over 180d.
7. **`GBPJPY` Renko:** Failed 180d 3-regime test (`PF 0.90–1.06`, negative Jun–Sep).
8. **Walk-Forward L2-Logistic Meta-Labeler (López de Prado):** Failed OOS (`PF 0.56–0.86`, `-$2` to `-$25`) across probability thresholds `0.45 / 0.48 / 0.52`.
9. **1H 20-Bar Liquidity Sweep (False Breakout Fade):** Failed 180d across all 4 pairs (`PF 0.91–0.96`, `-$17` to `-$34`).
10. **Static `learn.py` without `MIN_TAKE_SCORE`:** Toothless — only reordered >2 concurrent candidates and never blocked `score = 1.0/2.0` trades.
11. **Exness Web Terminal Browser Automation:** Blocked by Cloudflare Turnstile; native MT5 Python API on `windows-latest` is permanent.
12. **GitHub Actions built-in `schedule:` alone:** Silently delays/drops runs; external `cron-job.org` `repository_dispatch` is primary.

---

## 4. Cloud Architecture ($0/month, Zero Local PC Dependency)

1. **Scheduler (`cron-job.org`, free tier):**
   - Fires `POST https://api.github.com/repos/amoakoh22/exness-bot/dispatches` with `{"event_type":"scheduled-boom"}` (`Africa/Accra` UTC+0).
   - Off-peak GitHub `schedule:` (`13 * * * 1-4`, `13 0-21 * * 5`, `13 21-23 * * 0`) kept as secondary backup.
2. **Cloud Runner (`.github/workflows/boom-windows-cloud-247.yml` on `windows-latest`):**
   - Public repo → unlimited free GitHub Actions minutes.
   - Restores Exness MT5 (`C:\MT5-Exness\terminal64.exe`, official CDN `exness5setup.exe`) from `actions/cache@v4` (`mt5-Windows-v1`).
   - Restores gitignored `research/daily_summary_state.json` from private rolling `actions/cache@v4` (`daily-state-*`, tracks `peak_equity` & daily summary baseline).
   - Writes temporary ASCII `C:\MT5-Exness\config\cloud_algo.ini` (`[Experts] Enabled=1`, `AllowLiveTrading=1`, `Account=0`, `Profile=0`), starts `terminal64.exe /portable /config:cloud_algo.ini` (prevents `retcode=10027`), runs `python boom_runner.py`, then deletes `cloud_algo.ini` and kills `terminal64.exe`.
   - `sync_journal()` uses a `4 × 3s` `mt5.history_deals_get()` retry + `+1 day` server-TZ buffer.
3. **State & Dashboard Auto-Sync:**
   - Commits `research/trade_journal.jsonl`, `research/open_reasons.json`, `research/learn_weights.json`, `dashboard/data/data.json`, and `dashboard/data/runs.json` back to `main` (`[skip ci]`, rebase-safe).
   - Mirrors scrubbed `dashboard/` + `.nojekyll` to `amoakoh22/boom-terminal` `main` via `BOOM_TERMINAL_TOKEN`.
4. **Local Windows PC Cutover (Completed 6 Dec 2026):**
   - Local Task Scheduler tasks (`Exness-Bot-Boom-247`, `Exness-Bot-MT5-Autostart`, `Exness-Bot-Watchdog`) are **Disabled**.

---

## 5. Secrets & Token Rotation (Names Only — Never Commit Values)

### GitHub Repository Secrets (`amoakoh22/exness-bot → Settings → Secrets and variables → Actions`)
| Secret Name | Purpose |
|---|---|
| `EXNESS_MT5_LOGIN` | Exness Real `#…4937` MT5 login ID (masked in all logs) |
| `EXNESS_MT5_PASSWORD` | Exness Real `#…4937` MT5 trading password (wiped from env right after `attach_mt5()`) |
| `BOOM_TERMINAL_TOKEN` | Fine-grained GitHub PAT (`Contents: Read and write` scoped only to `amoakoh22/boom-terminal`) |
| `NTFY_TOPIC` *(optional)* | Not set (Samuel receives automatic Exness notifications) |
| `HC_PING_URL` *(optional)* | Optional dead-man switch URL |

### External `cron-job.org` Token
- Fine-grained GitHub PAT `cronjob-dispatch-trigger` (`Contents: Read and write` on `amoakoh22/exness-bot` and `amoakoh22/bg-prop-firm-guru`).
- **Rotation due:** **2027-03-07** (90-day expiry). Regenerate on GitHub and update `Authorization: Bearer ...` in `cron-job.org` before that date.

---

## 6. Verification & Manual Operations

### Local / CI Verification Suite (36 Offline Unit Tests + Security)
```bash
python3 -m py_compile learn.py decide.py scan_multi.py boom_runner.py renko_live.py place_levels.py dashboard_build.py
python3 -m unittest discover -s tests -v
python3 research/test_live_risk.py
bandit -ll -q learn.py decide.py scan_multi.py boom_runner.py renko_live.py
```

### Manual Cloud Triggers
- **Dry-run (no orders, no commits):**
  `gh workflow run boom-windows-cloud-247.yml --repo amoakoh22/exness-bot --ref main -f dry_run=true -f ignore_hours=true`
- **Sync journal + dashboard only:**
  `gh workflow run boom-windows-cloud-247.yml --repo amoakoh22/exness-bot --ref main -f dry_run=false -f ignore_hours=true -f sync_only=true`
- **Live run right now:**
  `gh workflow run boom-windows-cloud-247.yml --repo amoakoh22/exness-bot --ref main -f dry_run=false -f ignore_hours=false -f sync_only=false`

### Next Priorities for Any Incoming Agent
1. **Monitor `renko_fakeflip` (`EURJPY` 15p)** first live trades in `research/trade_journal.jsonl`.
2. **Monitor `trend_pullback` probation** after `2026-12-17 07:12 UTC` (requires `raw_score >= 4.0 & sa > 0` + `ER10 >= 0.30 & ADX >= 22 & VR4 >= 1.05`).
3. **Monitor `impulse`** (currently penalized `-1.5` by `learn.py` v2 at `ewPF 0.82`; will auto-quarantine if it drops further).
4. **Optional polish:** Pass MT5 broker close timestamp (`dout.time`) to `journal_append.py` for exact close timestamps during catch-ups.
5. **Rotate `cronjob-dispatch-trigger` PAT before `2027-03-07`.**
