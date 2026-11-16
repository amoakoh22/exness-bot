# SETUP_PROMPT.md — paste this into a new Antigravity project

Copy everything between the lines into a new Google Antigravity project named **exness-bot** on Samuel's Windows PC. This prompt is for setup only. It must not place, modify, or close any trade.

---

You are setting up the Exness Bot (Boom) project on this Windows PC. Samuel is moving this bot off Grok Bot. This PC already has MetaTrader 5 desktop installed, usually already signed into Exness Real account #223914937 (Boom). He controls the PC from his phone via Remote Control.

Goal of this session: install dependencies, copy the bot files into this project, adapt hardcoded Linux paths, switch execution from the Exness web terminal to the MetaTrader5 Python API, and verify read-only access. **Do not place, modify, or close any orders during setup. Do not stop any routine that may still be running on the old box. Do not push, upload, or message anyone except to report setup results to Samuel if he is watching this session.**

## 1. Unpack files

- The migration package lives with `README.md`, `AGENTS.md`, `GEMINI.md`, and `exness-bot-files.tar.gz`.
- Copy `AGENTS.md` and `GEMINI.md` into the project root (same content; project rules).
- Extract `exness-bot-files.tar.gz` into the project root so that `decide.py`, `scan_multi.py`, `place_levels.py`, `learn.py`, `journal_append.py`, `vpa.py`, `books_rules.py`, and the `research/` folder sit together. Keep the relative layout: scripts at the project root, data under `research/`.
- If you also copy `books/vpa_agent_micro/`, it is reference only. Do not run it during setup. It must not contain `accounts_config.json` or a `.env` with values. If those files appear, delete them from the project copy and do not open them in chat.

## 2. Python environment

- Use a Python 3.10–3.12 64-bit Windows interpreter (the official `MetaTrader5` wheel is Windows-only and typically wants 64-bit CPython).
- Create a virtual environment inside the project (for example `.venv`) and gitignore it.
- Install from `requirements.txt`:
  - `yfinance`, `pandas`, `numpy`, `dukascopy_python` (decision stack; same as the box)
  - `MetaTrader5` (Windows MT5 API)
- Confirm: `python -c "import yfinance,pandas,numpy,dukascopy_python,MetaTrader5; print('ok')"`
- If `MetaTrader5` fails to import, stop and report; do not fall back to placing trades by clicking the web terminal during setup.

## 3. Adapt paths (`/workspace` → this project)

The box scripts hardcode Linux paths. On this PC, introduce a single root and change only the **project copies**, never files on the box.

- Set environment variable `BOOM_ROOT` to this project's root directory (the folder that contains `decide.py` and `research/`).
- In the project copies of `decide.py`, `place_levels.py`, `learn.py`, `journal_append.py`, and `vpa.py`, replace `/workspace` with `BOOM_ROOT` (or `Path(__file__).resolve().parent`) so that:
  - `scan_multi.py` and `vpa.py` / `books_rules.py` are imported or exec'd from the project root
  - `research/learn_weights.json`, `research/trade_journal.jsonl`, `research/decide_takes.json`, `research/ENTRY_GATE.json`, and `research/open_reasons.json` resolve under this project
- Leave playbook math, risk caps, streak constants, and SL/TP rules unchanged.
- After editing, grep the project copies for `/workspace` and fix any remaining references in those scripts. Docs may still mention the box paths.

## 4. MT5 connection (read-only in this session)

- MetaTrader 5 desktop should already be running and signed into Exness Real #223914937. Prefer `mt5.initialize()` with an optional `path` to `terminal64.exe` (try `EXNESS_MT5_TERMINAL_PATH`, or `C:\Program Files\MetaTrader 5 EXNESS\terminal64.exe`, or the standard `C:\Program Files\MetaTrader 5\terminal64.exe`) and **no login/password arguments**, so you attach to the already-signed-in terminal.
- **Never hardcode the account password.** Do not read, print, or paste `EXNESS_MT5_PASSWORD`. If initialize fails because no terminal session is open, tell Samuel he needs to sign in on this PC himself. Do not use Exness Google sign-in or a vault login from the agent.
- If and only if initialize-without-password fails and Samuel has already put values in environment variables, you may call initialize with login from `EXNESS_MT5_LOGIN`, password from `EXNESS_MT5_PASSWORD`, and server from `EXNESS_MT5_SERVER` — reading them from the environment, never echoing the password.
- Then, read-only:
  - `account_info()`: login must be 223914937; record balance, equity, margin free, currency, server, trade_allowed
  - `positions_get()`: ticket, symbol, type, volume, price_open, sl, tp, profit
  - recent deals / closed history, enough to compare against `research/trade_journal.jsonl`
- Confirm equity is above $14. If it is not, say so and place nothing (you were already placing nothing).
- Compare open tickets to the last-known pair from the migration notes (EURUSD sell 154379763, USDCAD buy 154462092). Those may already have closed. Trust MT5, not the notes.
- Do not call `order_send`, `order_check` for a live fill, or any modify/close.

## 5. Verify the decision stack (still no orders)

- Run `python decide.py` and let it write `research/decide_takes.json` and print TAKE/SKIP lines. This hits Yahoo Finance, the Faireconomy news calendar, and Dukascopy (VPA). Network must be allowed.
- If there is a TAKE and MT5 gave a live bid/ask for that symbol, run `python place_levels.py SYM BID ASK` and show PLACE or ABORT. Do not submit.
- Run `python learn.py` and confirm it prints the journal trade count (68 closed trades at the time the package was built; the number may have grown) without error.
- If `ENTRY_GATE.json` is missing or unreadable, stop and report. Do not invent a new gate.

## 6. Automations

- Install the hourly job from `automations/boom-247-trading.md` with `CRON_TZ=Africa/Accra` (UTC+0):
  - `10 * * * 1-4`
  - `10 0-21 * * 5`
  - `10 21-23 * * 0`
  - Flexible ±15 minutes is acceptable.
- The job must stay QUIET unless a trade opened or closed, the daily summary is due at ~07:10 Accra, equity hit the $14 hard stop, or a human is needed.
- **Do not enable the automation to place live trades until Samuel has confirmed that the box web-terminal routine is no longer trading this account.** You may register the schedule in a disabled/draft state, or enable it in dry-run mode only.
- Copy `TEST_RUN_PROMPT.md` so a later dry-run session can be pasted as-is.

## 7. Report back (setup result only)

Tell Samuel (or leave in the project log):

- Python version and that `MetaTrader5` imported
- Whether initialize attached to the already-open terminal (yes/no; no secrets)
- Account login number, balance, equity, and open positions as read from MT5
- Whether `decide.py` and `learn.py` ran, and whether any TAKE was only printed
- Any path still hardcoded to `/workspace`
- Confirmation that **no orders were placed or modified**
- Blockers (terminal not signed in, wrong account, package missing, network blocked)

Then stop.
