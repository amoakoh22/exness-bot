# Proposed GitHub issues

These are **proposals only**. They have not been created on GitHub. Do not open them until Samuel wants issues on the private repo `Catalpa-Automations/exness-bot`.

Suggested milestones: `A-Cutover`, `B-MT5-API`, `C-Risk`, `D-Research`, `E-Growth`.

---

## Issue 1 — Cutover checklist: one live execution path

- **Title:** Cutover from box web terminal to Windows MT5 without double-trading
- **Labels:** `cutover`, `ops`, `priority:high`
- **Milestone:** A-Cutover
- **Body:**

The box still runs the hourly Grok Bot routine against the Exness web terminal. The PC should use the MetaTrader5 Python API. Both must not place orders on account 223914937 at the same time.

Acceptance: SETUP_PROMPT completed with no orders; TEST_RUN_PROMPT compared MT5 history to `research/trade_journal.jsonl`; Samuel has stopped the box routine; PC cron is enabled with `CRON_TZ=Africa/Accra`; open positions re-read from MT5 (do not trust the 16 Nov 2026 snapshot).

---

## Issue 2 — Attach to the signed-in MT5 terminal (no hardcoded password)

- **Title:** Initialize MetaTrader5 against the already-open Exness terminal
- **Labels:** `mt5`, `security`, `priority:high`
- **Milestone:** B-MT5-API
- **Body:**

Use `mt5.initialize()` with an optional `EXNESS_MT5_TERMINAL_PATH` and no password when the desktop terminal is already signed into account 223914937. Never hardcode or log `EXNESS_MT5_PASSWORD`. If the session is down, ask Samuel to sign in (Remote Control is fine). Do not use Exness Google sign-in or a vault login.

Acceptance: read-only `account_info` / `positions_get` works on the PC; password does not appear in the repo, logs, or chat.

---

## Issue 3 — Place and repair orders via the MT5 Python API

- **Title:** Replace web-terminal clicking with order_send and post-fill SL/TP repair
- **Labels:** `mt5`, `execution`, `priority:high`
- **Milestone:** B-MT5-API
- **Body:**

Port routine step 6: volume exactly 0.01, SL and TP from `place_levels.py`, abort on ABORT. After fill, run `place_levels.py SYM BID ASK --fill PRICE` and modify if the ticket is missing levels or they differ (STOPFIX). Record ticket and originals in `research/open_reasons.json`.

Acceptance: a dry-run prints a would-do order and does not call `order_send`; a later live test on 0.01 lots attaches SL/TP; no trailing or stop moves except the one-time fill correction.

---

## Issue 4 — Remove hardcoded /workspace paths

- **Title:** Parameterize box paths with BOOM_ROOT
- **Labels:** `tech-debt`, `windows`
- **Milestone:** B-MT5-API
- **Body:**

`decide.py`, `place_levels.py`, `learn.py`, `journal_append.py`, and `vpa.py` open `/workspace/...`. Project copies should use `BOOM_ROOT` or `Path(__file__).resolve().parent`. Do not edit the live box originals as part of this issue.

Acceptance: grep of the Windows project scripts finds no `/workspace`; `decide.py` and `learn.py` still write under the project's `research/`.

---

## Issue 5 — Correlation guard for same-dollar trades

- **Title:** Guard correlated USD bets (e.g. AUDUSD + NZDUSD) across the two slots
- **Labels:** `risk`, `enhancement`
- **Milestone:** C-Risk
- **Body:**

Two slots on different symbols can still be the same dollar view (AUDUSD sell + NZDUSD sell). Combined risk can approach $2+$2 in spirit even when each trade is under $2. Design an explicit rule (block, or cap combined risk) and add it to `decide.py` without relaxing other caps.

Acceptance: documented rule; unit tests on recent journal/open_reasons examples; no live enablement until tests pass.

---

## Issue 6 — News-block review (new entries only)

- **Title:** Review the ±30-minute high-impact news window using the live journal
- **Labels:** `research`, `risk`
- **Milestone:** C-Risk
- **Body:**

The calendar comes from the Faireconomy Forex Factory JSON. The block applies to new entries only; open trades ride with fixed SL/TP (e.g. an EURUSD stop during PPI after an earlier entry is consistent with the rule). Measure skipped TAKEs vs stops that occurred near events. Propose a change only if evidence supports it. Do not start closing or tightening through news.

---

## Issue 7 — Trailing stop and breakeven research (do not enable live)

- **Title:** Backtest trailing / breakeven; keep fixed SL/TP live until evidence
- **Labels:** `research`, `do-not-enable`
- **Milestone:** D-Research
- **Body:**

Standing rule: fixed SL/TP only, never move stops. Older trailing research exists on the box but was not promoted. Any new work is backtest-only. Promoting a trail or breakeven would be a deliberate rule change and needs clear evidence plus a human-visible decision.

Acceptance: written backtest results; live code paths remain fixed SL/TP.

---

## Issue 8 — Playbook weight tuning in learn.py

- **Title:** Refine learn.py weight updates without overfitting
- **Labels:** `learning`, `research`
- **Milestone:** D-Research
- **Body:**

`learn.py` applies stepwise score adjustments from win rate and average P&L (sample thresholds at 3 and 5). Trend pullback is the only playbook with a meaningful live sample (43 trades at copy time). Ideas: time decay, calmer symbol penalties, or a larger minimum sample. Keep the learn loop running on every close.

---

## Issue 9 — VPA live integration review

- **Title:** Review which VPA / book patterns may run live
- **Labels:** `vpa`, `research`
- **Milestone:** D-Research
- **Body:**

`vpa.py` / `books_rules.py` implement Coulling-style VPA and other book patterns. Many are disabled or weak-tier after 2018–26 backtests (`research/vpa/`, `research/books/`). `c_stop_seq` is enabled but weak-tier. Re-enable parked patterns only with evidence. After 3 live trades a pattern uses its own learn weight; until then it may borrow the pooled `vpa` family score.

---

## Issue 10 — Optional MT5 bars instead of yfinance

- **Title:** Optionally drive technicals from MT5 rates instead of Yahoo
- **Labels:** `data`, `enhancement`
- **Milestone:** B-MT5-API
- **Body:**

Yahoo 1H bars are indicative and can go stale (decide.py already skips bars older than 130 minutes). Once the MT5 API is in use, consider broker bars for `scan_multi.py` while keeping Dukascopy for VPA volume and Faireconomy for news. Sentiment proxies (DXY, VIX, SPY) may still need Yahoo.

---

## Issue 11 — Deposit and daily-summary reconciliation

- **Title:** Handle deposits in the daily summary reconciliation
- **Labels:** `ops`, `accounting`
- **Milestone:** E-Growth
- **Body:**

The ~07:10 Accra summary must check: previous summary balance + summed P&L = current balance. A deposit or withdrawal breaks that identity unless it is listed as a line item. When Samuel deposits, record the amount and time so the summary still reconciles. Do not nag him to deposit.

---

## Issue 12 — Account growth and size-step policy

- **Title:** Document when (if ever) size may step up from 0.01 lots
- **Labels:** `risk`, `growth`
- **Milestone:** E-Growth
- **Body:**

Current rule is 0.01 lots and ~$2 risk including spread, with a $14 equity hard stop. Any later step-up must be written down (equity multiple of the hard stop, still no squeezing stops to keep risk at $2). Until that policy exists, size stays 0.01.

---

## Issue 13 — Dry-run mode for decide and placement

- **Title:** Add an official dry-run path that cannot order_send
- **Labels:** `testing`, `safety`
- **Milestone:** A-Cutover
- **Body:**

TEST_RUN_PROMPT.md describes a manual dry-run. Add a flag or wrapper that reads the account, runs `decide.py` and `place_levels.py`, prints WOULD DO, and has no code path to `order_send` / modify / close.

---

## Issue 14 — Journal ticket field on every row

- **Title:** Store ticket as a first-class journal field
- **Labels:** `tech-debt`, `journal`
- **Milestone:** C-Risk
- **Body:**

Newer closes include the ticket in the note; older rows may not have a structured ticket field. Add an optional `ticket` key to `journal_append.py` and use it for duplicate checks so history reconciliation is reliable.

---

## Issue 15 — Hourly automation stays quiet unless something is new

- **Title:** Enforce QUIET on no-change hourly runs
- **Labels:** `ops`, `automation`
- **Milestone:** A-Cutover
- **Body:**

The Antigravity job must stay quiet unless a trade opened or closed, the ~07:10 daily summary is due, equity hit $14, or a human is needed. If nothing is new, the run should reply exactly `QUIET` (and not send a notification).
