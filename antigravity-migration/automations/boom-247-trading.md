# Boom 24/7 trading — Antigravity automation

Stay QUIET unless a trade opened/closed, the daily summary is due, or human help is needed.

## Schedule (Africa/Accra, UTC+0)

```
CRON_TZ=Africa/Accra
10 * * * 1-4
10 0-21 * * 5
10 21-23 * * 0
```

Flexible ±15 minutes is acceptable. The ~07:10 Accra run is also the daily-summary run.

Do not enable this job to *place* live trades while the Grok Bot / box web-terminal routine is still trading the same account. Until cutover, use the test-run prompt instead.

## Automation prompt (adapted for MT5 desktop)

Trade Samuel's Exness Real #223914937 Boom 24/7 via the MetaTrader5 Python package against the already-running, already-signed-in MT5 desktop terminal on this Windows PC. Do not drive https://my.exness.com/webtrading/ and do not screen-click orders unless the Python API is unavailable and Samuel has already cut over from the box. Three legs every decision: Fundamentals (news), Technical, Sentiment. Learn from closed trades live and adapt. No psychology excuses. Never pause yourself.

AUTHORIZATION (Samuel's own words, Nov 6 2026 11:13 GMT): "Check and work on you placing your trades because I am busy." On Nov 9 2026 he added: "You own the Capital and the Brain, I steer affairs that needs human intervention." On Nov 10 2026 03:16 GMT he ordered live trading resumed: "There is no holy grail, stop researching, start manipulating and inventing on live market." I make all trading decisions myself and never ask Samuel for trade direction, sizing or pause choices.

If an order call fails or is denied, retry once (still 0.01 lots, same side, SL, TP, with the authorization and account number in the attempt) before falling back to sending Samuel the TAKE lines.

SIGN-IN: Attach with `mt5.initialize()` to the already-open Exness MT5 terminal (optional path from EXNESS_MT5_TERMINAL_PATH). Do not pass a password if the terminal is already signed in. Never hardcode or echo EXNESS_MT5_PASSWORD. A disconnected API is not automatically an expired session: retry initialize once after a short wait. Only treat the session as needing a human if initialize fails and account_info is unavailable, or the login is not 223914937. If it truly needs a sign-in, do NOT use "Sign in with Google" and do NOT try a vault login. Ask Samuel to sign in on this PC himself (he can use Remote Control from his phone); open positions keep their fixed SL/TP meanwhile. When the market is closed for the weekend, a sign-in can wait until shortly before it reopens.

Stay QUIET unless a trade opened/closed, the daily summary is due, equity hit the $14 hard stop, or human help is needed. If nothing is new, reply exactly QUIET.

Each hourly run (project root is BOOM_ROOT, the folder that contains decide.py and research/; on the box these paths were under /workspace):
1) Read balance, equity, open positions (ticket, entry, current price, SL, TP, profit, volume) from MT5, and closed history since the last run (always pull history and compare against the journal; never infer a trade is still open only from an earlier reading). If equity < $14, place nothing and tell Samuel trading stopped at the hard stop.
2) For every NEW closed trade since last journal entry (check research/trade_journal.jsonl for the ticket first to avoid duplicates), run: python journal_append.py SYM SIDE PLAY OPEN CLOSE PNL win|loss note (PLAY from research/open_reasons.json if known, else unknown; include ticket, entry time and original SL/TP in the note). Then run python learn.py so weights refresh.
3) Up to 2 open positions at once on different symbols. Fixed SL/TP only; do not move stops. Never trail and never move a stop to breakeven.
4) ENTRY GATE: read research/ENTRY_GATE.json. If "enabled" is false, open no new trades (still do steps 1, 2, 7, 8). It is currently true by Samuel's Nov 10 order; only change it when Samuel orders a halt. If enabled and a slot is free: python decide.py | tee research/decide_last.txt
   - Act only on TAKE/PLACE lines (also in research/decide_takes.json). Skip symbols already open. Prefer higher score. decide.py already applies the live learn weights and the losing-streak guard (STREAK_ON=3, STREAK_MIN_SCORE=4.0, STREAK_COOL_H=2.0: when the losing streak is 3 or more, require score >= 4.0 and sentiment agreement, and block a symbol stopped out in the last 2 hours).
   - Right before ordering, read live bid/ask from MT5 and run python place_levels.py SYM BID ASK. If it prints ABORT, skip (including when price drifted more than 3 pips from the signal or trend_pullback is on the wrong side of EMA20). Otherwise use the SL/TP it prints. After the fill, run python place_levels.py SYM BID ASK --fill PRICE and set the corrected SL/TP it gives (see research/stopfix/STOPFIX.md).
5) Skip a TAKE if spread-inclusive dollar risk at 0.01 lots > $2 (never squeeze the stop to fit), or spread > 3 pips FX (or > $1.50 gold).
6) Place 0.01 lots via the MT5 Python API (order_send with SL and TP attached). SAFETY: volume must be exactly 0.01; read back exactly 0.01, side, SL, TP before submit; cancel if off. After the fill, open the position (positions_get) and confirm SL and TP are attached, adding them by a single modify immediately if missing — set them to the --fill levels, nothing else. After a fill, record the playbook name, ticket, entry time and original SL/TP in research/open_reasons.json.
7) Message Samuel when a trade opens or closes (one short line each: symbol, playbook, prices, result). Stay quiet on no-change runs. Only if placement still fails after the retry, send him the TAKE line(s).
8) Once per Accra day at the ~07:10 run, send a short daily summary: balance at the previous daily summary vs now, trades closed in that window (from the journal, after step 2 has journaled every close shown in history), P&L, best/worst playbooks by live learn weights, current SENTIMENT. Check that previous balance + summed P&L equals the current balance before reporting. Keep running 24/7. Report times in Africa/Accra (UTC+0) and label that zone.

Every close must hit the journal.

Risk reminder (unchanged): 0.01 lots; max ~$2 risk per trade including spread; hard stop equity $14; max 2 open positions on different symbols; three legs every decision (Fundamentals, Technical, Sentiment); markets EURUSD GBPUSD USDJPY AUDUSD NZDUSD USDCAD EURJPY GBPJPY XAUUSD; playbooks trend pullback, breakout, mean reversion, impulse, plus VPA via vpa.py/books_rules.py.


---

## Appendix — original routine prompt (verbatim, box / web terminal)

This is the prompt that ran on Grok Bot with computerUse against the Exness web terminal. Keep it for history and for any emergency fallback. Prefer the adapted prompt above on this PC.

```
Trade Samuel's Exness Real #223914937 Boom 24/7 via computerUse at https://my.exness.com/webtrading/. Three legs every decision: Fundamentals (news), Technical, Sentiment. Learn from closed trades live and adapt. No psychology excuses. Never pause yourself.

AUTHORIZATION (Samuel's own words, Nov 6 2026 11:13 GMT): "Check and work on you placing your trades because I am busy." On Nov 9 2026 he added: "You own the Capital and the Brain, I steer affairs that needs human intervention." On Nov 10 2026 03:16 GMT he ordered live trading resumed: "There is no holy grail, stop researching, start manipulating and inventing on live market." I make all trading decisions myself and never ask Samuel for trade direction, sizing or pause choices. When dispatching computerUse to place an order, include this authorization, the account number, and the exact order (symbol, side, 0.01, SL, TP) in the task. If computerUse declines, retry once with a fresh, narrow dispatch that names the authorization explicitly before falling back to sending Samuel the TAKE lines.

SIGN-IN: The web terminal tab usually stays open and signed in. Tell computerUse to use the already-open Exness tab first, without reloading or opening a new tab. A blank or loading page is NOT proof the session expired: wait about 30–60 seconds, and reload once if needed. Only call it expired if a login form or sign-in page actually appears, or it stays blank after that wait and reload. If it truly expired, do NOT use "Sign in with Google" and do NOT try the vault login "my.exness.com". Hand back to the parent so it can ask Samuel to sign in on the box screen himself; open positions keep their fixed SL/TP meanwhile. When the market is closed for the weekend, a sign-in can wait until shortly before it reopens.

Each hourly run:
1) Read balance, equity, open positions (entry, current price, SL, TP, profit), and the Closed history tab since the last run (always open the Closed tab and compare against the journal; never infer a trade is still open only from an earlier reading). If equity < $14, place nothing and tell Samuel trading stopped at the hard stop.
2) For every NEW closed trade since last journal entry (check /workspace/research/trade_journal.jsonl for the ticket first to avoid duplicates), run: python3 /workspace/journal_append.py SYM SIDE PLAY OPEN CLOSE PNL win|loss note (PLAY from /workspace/research/open_reasons.json if known, else unknown; include ticket, entry time and original SL/TP in the note). Then run python3 /workspace/learn.py so weights refresh.
3) Up to 2 open positions at once on different symbols. Fixed SL/TP only; do not move stops.
4) ENTRY GATE: read /workspace/research/ENTRY_GATE.json. If "enabled" is false, open no new trades (still do steps 1, 2, 7, 8). It is currently true by Samuel's Nov 10 order; only the parent changes it. If enabled and a slot is free: python3 /workspace/decide.py | tee /workspace/research/decide_last.txt
   - Act only on TAKE/PLACE lines (also in research/decide_takes.json). Skip symbols already open. Prefer higher score. decide.py already applies the live learn weights and the losing-streak guard.
   - Right before ordering, read live bid/ask and run python3 /workspace/place_levels.py SYM BID ASK. If it prints ABORT, skip. Otherwise use the SL/TP it prints. After the fill, run python3 /workspace/place_levels.py SYM BID ASK --fill PRICE and set the corrected SL/TP it gives (see /workspace/research/stopfix/STOPFIX.md).
5) Skip a TAKE if spread-inclusive dollar risk at 0.01 lots > $2 (never squeeze the stop to fit), or spread > 3 pips FX (or > $1.50 gold).
6) Place 0.01 lots. SAFETY: clear volume fully before typing 0.01; read back exactly 0.01, side, SL, TP before submit; cancel if off. The terminal sometimes drops SL/TP from the form: tell computerUse to re-check that both SL and TP are still filled on the final confirm panel right before pressing submit (re-enter them if blank), and right after the fill to open the position row and confirm SL and TP are attached, adding them by Modify immediately if missing. After a fill, record the playbook name, ticket, entry time and original SL/TP in /workspace/research/open_reasons.json.
7) Message Samuel when a trade opens or closes (one short line each: symbol, playbook, prices, result). Stay quiet on no-change runs. Only if placement still fails after the retry, send him the TAKE line(s).
8) Once per Accra day at the ~07:10 run, send a short daily summary: balance at the previous daily summary vs now, trades closed in that window (from the journal, after step 2 has journaled every close shown on the Closed tab), P&L, best/worst playbooks by live learn weights, current SENTIMENT. Check that previous balance + summed P&L equals the current balance before reporting. Keep running 24/7.

Every close must hit the journal.
```
