# Exness Bot (Boom) — Antigravity migration package

This package moves **Exness Bot** from Grok Bot on the shared Linux box to a **Google Antigravity** project on Samuel's Windows PC, where MetaTrader 5 desktop is already installed and is controlled from his phone via Remote Control. One Antigravity project per bot. This folder is the Exness Bot project.

**Do not treat this package as live.** The box still runs the live hourly routine against the Exness web terminal. Nothing in this folder was used to change, stop, or delete live scripts, journals, or routines.

## What this bot does

Exness Bot autonomously trades Samuel's **Exness Real account #…4937**, nickname **Boom**, 24/7 during FX market hours. It owns trade direction, sizing within the fixed risk rules, and whether to take or skip a setup. Samuel steers only what needs a human: sign-in, 2FA, deposits, and similar.

Every decision uses three legs:

1. **Fundamentals** — high-impact news from the Forex Factory calendar (public Faireconomy JSON mirror). A ±30-minute window blocks *new entries* only. Open trades ride through news with their fixed stop-loss and take-profit.
2. **Technical** — playbooks in `scan_multi.py` plus a Volume Price Analysis (VPA, Anna Coulling) layer in `vpa.py` / `books_rules.py`.
3. **Sentiment** — 24-hour changes in DXY (or UUP), VIX, SPY, gold, and EURUSD from Yahoo Finance, scored as USD-strong/weak and risk-on/off.

It learns from every closed trade. `journal_append.py` writes the journal; `learn.py` refreshes live playbook and symbol weights that `decide.py` applies on the next scan.

**Execution today (box):** the MT5 *web* terminal at https://my.exness.com/webtrading/, driven by a browser agent (computerUse) that types 0.01-lot orders with fixed SL/TP.

**Execution on the PC (target):** the already-installed **MT5 desktop** terminal, ideally via the Windows-only `MetaTrader5` Python package, so orders are placed by code rather than screen-clicking. Login should attach to the already-running, already-signed-in terminal. Never hardcode the account password.

## Deployment status (100% Cloud, live since 7 Dec 2026)

The bot now runs **100% in the cloud ($0/month, zero local PC dependency)** against Exness MT5 (`Exness-MT5Real30`, account `#…4937`). See `HANDOVER.md` for full operational details.

- **Cloud Runner**: `.github/workflows/boom-windows-cloud-247.yml` (`windows-latest`) runs `boom_runner.py` against cached Exness MT5 (`C:\MT5-Exness\terminal64.exe`, `/portable` mode with `cloud_algo.ini` enabling Algo Trading).
- **Unattended Schedule**: Triggered reliably via `cron-job.org` (`repository_dispatch: scheduled-boom`, `Africa/Accra` UTC+0), with off-peak GitHub `schedule:` (`:13`) as secondary backup.
- **State & Live Dashboard**: Journal (`research/trade_journal.jsonl`), `open_reasons.json`, `learn_weights.json`, and `dashboard/data/{data,runs}.json` auto-commit back to `main`; scrubbed dashboard auto-publishes to https://amoakoh22.github.io/boom-terminal/ via `BOOM_TERMINAL_TOKEN`. Daily summary balance state is persisted in GitHub's private rolling cache (never committed to public git).
- **Credentials**: Stored only in encrypted GitHub Repository Secrets (`EXNESS_MT5_LOGIN`, `EXNESS_MT5_PASSWORD`, `BOOM_TERMINAL_TOKEN`). All logs mask account IDs, tickets, tokens, and balances via `security_utils.mask_text`.
- **Local Windows PC**: All local Task Scheduler tasks (`Exness-Bot-Boom-247`, `Exness-Bot-MT5-Autostart`, `Exness-Bot-Watchdog`) are **Disabled** so only the cloud runner trades `#…4937`.
- **Live numbers** are NOT hardcoded in this README. Read them from https://amoakoh22.github.io/boom-terminal/, GitHub Actions logs, and `research/trade_journal.jsonl`.

## Historical snapshot (16 Nov 2026 07:27 GMT, Grok Bot era; outdated)

- Balance was about $29.08, equity about $29.53.
- Journal then: 68 closed trades, 34 wins and 34 losses, net +$9.03. (After the 25 Nov catch-up from MT5 history the journal has 122 trades, 60 wins, net +$19.87.)
- Entry gate (`research/ENTRY_GATE.json`) is **enabled** (Samuel's 10 Nov 2026 order to trade live).
- Last known open positions (tickets and levels must be confirmed in MT5):
  - EURUSD sell **…9763**, entry 1.10212, SL 1.10313, TP 1.10072, opened 16 Nov 2026 00:34 GMT, trend pullback, risk about $1.01.
  - USDCAD buy **…2092**, entry 1.42765, SL 1.42624, TP 1.42952, opened 16 Nov 2026 06:37 GMT, trend pullback, risk about $0.99.
- What's working: trend pullback is the best live playbook (23 wins in 43 trades, 53.5%, average +$0.18). Breakout is 9/20 (45%). Impulse 2/4. Mean reversion 0/1. AUDUSD and EURUSD have positive learn adjustments; GBPUSD, USDCAD, USDJPY, and NZDUSD have negative ones.
- Hard stop is equity **$14**. The account is above it.

## Routines (schedules in Africa/Accra, which is UTC+0)

Routine name: **Boom 24/7 trading**. Flexible about ±15 minutes around each tick.

| When (CRON_TZ=Africa/Accra) | Cron | Purpose |
| --- | --- | --- |
| Monday–Thursday, every hour at :10 | `10 * * * 1-4` | Hourly scan, journal closes, maybe enter |
| Friday 00:10–21:10 | `10 0-21 * * 5` | Hourly through the Friday session |
| Sunday 21:10–23:10 | `10 21-23 * * 0` | Hourly from the Sunday reopen |
| The ~07:10 run each Accra day | same hourly cron, when the clock is ~07:10 | Short daily summary, after journaling every close |

Stay **QUIET** unless a trade opened or closed, the daily summary is due, equity hit the $14 hard stop, or a human is needed (sign-in, 2FA, deposit). Full prompt: `automations/boom-247-trading.md`.

## Connectors and accounts

- **Trading account:** Exness Real #…4937 (Boom). On the box this is the web terminal in the box browser, usually already signed in. On the PC it is the signed-in MT5 desktop terminal.
- **MCP connectors:** none are required for trading or for the decision stack.
- **Do not** use Exness "Sign in with Google" or a vault login. If the session expires, ask Samuel to sign in himself. Open positions keep their fixed SL/TP meanwhile.

## Data sources (no API keys in the live Boom scripts)

The live decision scripts do **not** read environment variables. They call public data:

| Leg | Source | Used by | Auth |
| --- | --- | --- | --- |
| Technical prices | Yahoo Finance via `yfinance` (`EURUSD=X`, `GBPUSD=X`, `JPY=X`, `AUDUSD=X`, `NZDUSD=X`, `CAD=X`, `EURJPY=X`, `GBPJPY=X`, `GC=F` / `XAUUSD=X`) | `scan_multi.py`, `decide.py` | none |
| Sentiment | Yahoo Finance: `DX-Y.NYB` (fallback `UUP`), `^VIX`, `SPY`, `GC=F`, `EURUSD=X` | `decide.py` | none |
| Fundamentals / news | `https://nfs.faireconomy.media/ff_calendar_thisweek.json` (Forex Factory weekly calendar mirror) | `decide.py` | none (User-Agent required) |
| VPA volume | Dukascopy 1H BID candles including tick-volume, via `dukascopy_python` (Yahoo FX volume is always 0) | `vpa.py` | none |
| Live bid/ask, fill, positions, history | Exness web terminal today; MT5 desktop Python API on the PC | routine + `place_levels.py` | signed-in terminal; never hardcode the password |

Yahoo / yfinance prices are indicative, not broker-executable. That is why `place_levels.py` recomputes SL/TP from the *live* bid/ask (and again from the fill). `decide.py` also skips a signal if the newest yfinance 1H bar is more than 130 minutes old.

Python packages used live: `yfinance`, `pandas`, `numpy`, `dukascopy_python`. On Windows, add `MetaTrader5`. See `requirements.txt`.

## Secret environment variable names only

Live Boom scripts on the box **do not read any env vars**. Recreate these **names** on the PC if you wire MT5 login or optional alerts. **Never put values in this package, in git, or in chat.**

Recommended for the Windows project (create manually; values stay in the OS env or a local `.env` that is gitignored):

- `EXNESS_MT5_LOGIN` — account login (…4937), only if initialize cannot attach to the already-open terminal
- `EXNESS_MT5_PASSWORD` — account password; never hardcode; prefer attaching to the already-signed-in terminal so this is unused
- `EXNESS_MT5_SERVER` — Exness MT5 server name
- `EXNESS_MT5_TERMINAL_PATH` — optional path to `terminal64.exe` (often `C:\Program Files\MetaTrader 5 EXNESS\terminal64.exe`)
- `BOOM_ROOT` — project root on the PC (replaces hardcoded `/workspace` paths)
- `NTFY_TOPIC` — optional; only if you want phone pushes. Not used by the live Boom scripts today (ntfy on the box was for another bot)

From Samuel's **VPA Agent Micro** project (`books/vpa_agent_micro/`), which is *not* called by the live Boom routine but is included as reference. Recreate only if you run that project:

- `GOOGLE_API_KEY`
- `OPENROUTER_API_KEY`
- `AWS_BEDROCK_REGION`
- `DASHBOARD_TOKEN`
- `DASHBOARD_ALLOWED_ORIGINS`
- `MAX_SL_ATR_MULTIPLE`
- `MAX_SL_PRICE_FRACTION`
- `TRADE_SYMBOL`
- `TRADE_LOT`
- `TRADE_STOP_PIPS`
- `TRADE_TP_PIPS`
- `TRADE_MAGIC`
- (also referenced in VPA Agent Micro code, names only) `GROQ_API_KEY`, `CEREBRAS_API_KEY`, `SAMBANOVA_API_KEY`, `MISTRAL_API_KEY`, `WORLD_MONITOR_API_KEY`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`, `AWS_DEFAULT_REGION`, `AWS_REGION`
- Config field names in `accounts_config.json` (file itself is **excluded**; recreate manually): `mt5_login`, `mt5_password`, `mt5_server`, plus risk caps and `symbol_map`

## Package contents

| File | Purpose |
| --- | --- |
| `README.md` | This overview |
| `AGENTS.md` / `GEMINI.md` | Project rules (same text). Paste or copy into the Antigravity project |
| `SETUP_PROMPT.md` | Prompt to paste into a new Antigravity project for install and path/MT5 adaptation. Setup must not place trades |
| `automations/boom-247-trading.md` | Cron + MT5-adapted routine prompt, plus the original web-terminal prompt as an appendix |
| `TEST_RUN_PROMPT.md` | Dry-run: read account and journal, run `decide.py` / `place_levels.py`, print what it *would* do, place nothing |
| `FILES_TO_COPY.md` | Inventory, exclusions, and the tar command |
| `requirements.txt` | Python dependencies |
| `exness-bot-files.tar.gz` | Copy of allowed code and data (no `.env`, no password-bearing configs, no book binaries) |

## Caveats (read before going live on the PC)

- Scripts hardcode Linux paths under `/workspace/...`. They must be pointed at the Windows project folder (`BOOM_ROOT`) before a live run. Do not edit the live box copies to do this.
- `MetaTrader5` is Windows-only. It will not import on the Linux box.
- `dukascopy_python` and `yfinance` need outbound HTTPS.
- Faireconomy / Yahoo can fail; `decide.py` already treats a missing calendar as non-blocking and skips stale Yahoo bars.
- The web-terminal sign-in / computerUse steps in the original routine do not apply on the PC. Use the adapted prompt in `automations/boom-247-trading.md`.
- Open positions at cutover may still be managed by the box routine until that routine is stopped. Stopping the box routine is a human decision; this package does not stop it.
- Copyrighted author PDFs/EPUBs under `/workspace/books/fxaicontext/` are **not** in the tarball. The derived rules markdown under `research/books/` are included.
