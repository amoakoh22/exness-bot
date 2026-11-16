# TEST_RUN_PROMPT.md — dry-run only, place no orders

Paste this into the Exness Bot Antigravity project on Samuel's Windows PC when you want a safe rehearsal. Africa/Accra time (UTC+0). Label times as such.

---

This is a dry-run of Exness Bot (Boom) against Exness Real #223914937. **Place no orders. Do not modify or close any position. Do not change ENTRY_GATE.json. Do not write to the trade journal except in a temp preview if you must; prefer read-only.** Follow AGENTS.md risk rules when you *describe* what you would have done.

## 1. Attach to MT5 (read-only)

- MetaTrader 5 desktop should already be running and signed in. Call `mt5.initialize()` against the open terminal (optional path from `EXNESS_MT5_TERMINAL_PATH` or the Exness `terminal64.exe`). Do not pass a password if the terminal is already signed in. Never print `EXNESS_MT5_PASSWORD` or any other secret.
- If you cannot attach, stop and say that Samuel needs to sign in on this PC. Do not use Exness Google sign-in.

## 2. Read the account

Print:

- login (must be 223914937), server, balance, equity, margin free, currency, trade_allowed
- If equity < $14: say the hard stop would fire; you would place nothing and notify Samuel. Continue the rest of the dry-run as read-only.
- Every open position: ticket, symbol, side, volume (expect 0.01), entry, current price, SL, TP, profit
- Confirm SL and TP are attached on each open position. If a level is missing, say you *would* add it by modify using the stored original levels in `research/open_reasons.json` if known — but do not modify now.

## 3. Closed history vs journal

- Pull closed deals / history since the last journal timestamp (and a little overlap).
- Open `research/trade_journal.jsonl` and check tickets (and symbol/side/time if a ticket is missing from an old row).
- List any close that is in MT5 but not in the journal. For each, print the exact `journal_append.py` command you *would* run, including playbook from `research/open_reasons.json` if known, else `unknown`, and ticket, entry time, and original SL/TP in the note. Do not run it unless Samuel later asks to catch the journal up.
- After a real catch-up, `learn.py` would be run. You may run `python learn.py` now; it only rereads the existing journal and rewrites `research/learn_weights.json`.

## 4. Decision stack

- Read `research/ENTRY_GATE.json`. If `"enabled"` is false, say you would open no new trades.
- Count open positions. Slots: at most 2, on different symbols. If both slots are full, you would still run decide for information but would not enter.
- Run: `python decide.py` (tee or copy the output). This uses Yahoo Finance, the Faireconomy news calendar, and Dukascopy VPA volume. It may update `research/decide_last.txt` and `research/decide_takes.json`.
- For each TAKE, skip it in the would-do list if that symbol is already open.
- For each remaining TAKE, read live bid/ask from MT5 for that symbol and run: `python place_levels.py SYM BID ASK`
  - If ABORT, record the reason; you would skip.
  - If PLACE, record the SL/TP, spread, and risk in USD. You would still skip if risk > $2 at 0.01 lots or spread > 3 pips FX / > $1.50 gold (place_levels should already abort on those).
- Do not run `--fill` unless you are clearly computing a hypothetical from a pretend fill; never send that to MT5.

## 5. Print the would-do plan

End with a short plan, clearly labelled **WOULD DO — NOT PLACED**:

- Closes that need journaling (commands only)
- New entries you would submit (symbol, playbook, side, 0.01, SL, TP, risk), or "no new trade" with the top skip reasons
- Messages you would send Samuel (open, close, daily summary if this were the ~07:10 Accra run, hard stop, or human help). If nothing is new, the line is exactly: QUIET
- If this were the ~07:10 Accra run, draft the daily summary and show the reconciliation: previous summary balance + summed journal P&L in that window = current balance. If it does not reconcile, say so and do not invent a number.

Then stop. No `order_send`. No modify. No close.
