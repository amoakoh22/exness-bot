# How Exness Bot (Boom) runs today

Times below are **Africa/Accra (UTC+0)** unless a source timestamp is labelled otherwise.

> **Live since 7 Dec 2026:** Exness Bot runs **100% in the cloud** on GitHub Actions `windows-latest` (`.github/workflows/boom-windows-cloud-247.yml`), triggered via `cron-job.org` (`repository_dispatch: scheduled-boom`), executing `boom_runner.py` against cached Exness MT5 (`C:\MT5-Exness\terminal64.exe` with `cloud_algo.ini` enabling Algo Trading) and auto-publishing to https://amoakoh22.github.io/boom-terminal/. All local Windows PC tasks and the old Grok box routine are disabled. See `HANDOVER.md` for full operational details. The sections further down preserve the original strategy and historical Nov 2026 box reference.

## Account and mandate

- Broker account: Exness Real **#…4937**, nickname Boom (`Exness-MT5Real30`).
- The bot is the brain: it chooses direction, whether to take a setup, and sizing within the fixed 0.01-lot / ~$2 risk rules. Samuel only handles human tasks (sign-in, 2FA, deposits).
- Samuel's Nov 9 2026 words: "You are the brain, if you keep relying on me for some directions on trade, I won't be happy with you. You own the Capital and the Brain 🧠, I steer affairs that needs human intervention."
- Samuel's Nov 10 2026 words: "BG Prop Firm is running similar Strategy that you have killed because of account limit, resurrect yourself, and be genius about it. The re is no holy grail, stop researching, start manipulating and inventing on live market."
- Entry gate `research/ENTRY_GATE.json` is enabled from that Nov 10 order.

## Execution path (historical box reference — superseded by GitHub Actions cloud runner)

1. An hourly Grok Bot routine, "Boom 24/7 trading", wakes around :10.
2. A browser agent (computerUse) uses the already-open Exness web terminal at https://my.exness.com/webtrading/.
3. It reads balance, equity, open positions, and the Closed history tab, and reconciles history against `research/trade_journal.jsonl`.
4. New closes are appended with `journal_append.py` and `learn.py` refreshes `research/learn_weights.json`.
5. If a slot is free and the gate is on, `decide.py` runs the three-leg stack and writes TAKE geometries to `research/decide_takes.json`.
6. Live bid/ask are checked with `place_levels.py`. ABORT means skip. Otherwise the agent places **0.01 lots** with the printed SL/TP, then runs `--fill` and corrects SL/TP if needed.
7. Ticket, playbook, entry time, and original SL/TP go into `research/open_reasons.json`.
8. Samuel is messaged only on opens, closes, the ~07:10 daily summary, the $14 hard stop, or a human-needed sign-in. No-change runs stay quiet.
9. Daily summary must satisfy: previous summary balance + summed P&L of closes in that window = current balance.

If the web session expires, the bot must not use "Sign in with Google" or a vault login. Samuel signs in on the box himself. Open trades keep their fixed SL/TP.

## Schedule (Africa/Accra)

```
CRON_TZ=Africa/Accra
10 * * * 1-4      # Monday–Thursday, every hour at :10
10 0-21 * * 5     # Friday 00:10–21:10
10 21-23 * * 0    # Sunday 21:10–23:10
```

Flexible ±15 minutes. The ~07:10 run is the daily summary. The FX weekend gap is not traded.

## Decision stack

Scripts live at the box paths `/workspace/decide.py`, `/workspace/scan_multi.py`, `/workspace/place_levels.py`, `/workspace/learn.py`, `/workspace/journal_append.py`, `/workspace/vpa.py`, `/workspace/books_rules.py`. They hardcode `/workspace`. On the Windows project those paths must become `BOOM_ROOT`.

| Leg | What | Data |
| --- | --- | --- |
| Fundamentals | ±30-minute high-impact news block on **new entries only** (currency of the symbol, plus USD for gold). Open trades ride. A missing calendar does not block. | `https://nfs.faireconomy.media/ff_calendar_thisweek.json` (no API key) |
| Technical | Playbooks below, plus VPA | Yahoo Finance via `yfinance` (indicative 1H bars; skipped if the last bar is >130 minutes old) |
| Sentiment | USD-strong/weak and risk-on/off from 24h changes | Yahoo: DXY (`DX-Y.NYB`, fallback `UUP`), `^VIX`, `SPY`, `GC=F`, `EURUSD=X` |
| VPA volume | Tick-volume style activity (Yahoo FX volume is 0) | Dukascopy 1H BID candles via `dukascopy_python` (no API key) |
| Live quotes / orders | Bid, ask, fill, positions, history | Web terminal today; MT5 Python API on the PC |

Playbooks: trend pullback (4H trend, price on that side of 1H EMA20, RSI 30–70); breakout (close beyond prior 20-hour high/low with RSI confirm); mean reversion (RSI ≤30 / ≥70 stretched from EMA20, fade to EMA20); impulse (ATR expanding with clear 1H direction, FX and gold); VPA / book patterns in `vpa.py` and `books_rules.py` (many book patterns are coded but disabled; `c_stop_seq` is enabled and weak-tier).

Markets: EURUSD, GBPUSD, USDJPY, AUDUSD, NZDUSD, USDCAD, EURJPY, GBPJPY, XAUUSD.

Streak guard in `decide.py`: `STREAK_ON=3`, `STREAK_MIN_SCORE=4.0`, `STREAK_COOL_H=2.0`. When the losing streak is 3 or more, a new TAKE needs score ≥ 4.0 and sentiment agreement, and a symbol stopped out in the last 2 hours is blocked. The cool-off is off when the streak is under 3.

`place_levels.py` aborts on live spread above cap, mid drifted more than max(3 pips, 0.30×ATR) from the signal, breakout back inside its 20h level, trend pullback on the wrong side of EMA20, mean-reversion target too tight, or risk above $2. After the fill, `--fill` reprints SL/TP from the actual fill (see `research/stopfix/STOPFIX.md`).

Learn weights at copy time: trend pullback 23/43 wins (53.5%, +$0.18 average); breakout 9/20 (45%); impulse 2/4; mean reversion 0/1. AUDUSD and EURUSD have positive symbol adjustments; GBPUSD, USDCAD, USDJPY, and NZDUSD have negative ones.

## Risk (enforced)

- 0.01 lots only
- Max about $2 risk per trade including spread; never squeeze the stop to fit
- Hard stop: equity $14 — place nothing and notify Samuel
- Max 2 open positions, different symbols
- Skip spread > 3 pips FX or > $1.50 gold
- Fixed SL/TP only; no trailing; never move stops
- News block does not close or tighten open trades

## State at the 16 Nov 2026 07:27 Accra summary

From `research/last_boom_state.txt` and the journal (re-read MT5 after cutover):

- 11 Nov 07:23: balance $18.73
- 12 Nov 07:24: balance $23.86
- 13 Nov 07:24: balance $28.42 (a later correction used $27.44 as the post-summary starting point after a missed close)
- 16 Nov 07:27: balance **$29.08**, equity **$29.53**
- Journal: 68 trades, 34 wins, 34 losses, net **+$9.03**
- Last known opens (may already have closed):
  - EURUSD sell ticket …9763, entry 1.10212, SL 1.10313, TP 1.10072, ~00:34 16 Nov
  - USDCAD buy ticket …2092, entry 1.42765, SL 1.42624, TP 1.42952, ~06:37 16 Nov

## Intended operation on the Windows PC

See `antigravity-migration/SETUP_PROMPT.md` and `antigravity-migration/automations/boom-247-trading.md`. Attach `MetaTrader5` to the already-signed-in desktop terminal; do not hardcode the password; keep the same risk rules and journal/learn loop; stay quiet unless something is new. **Do not run the box web routine and the PC API routine at the same time on this account.** Cutover is a human decision.

## What this repo is not

- It is not a remote GitHub repository until Samuel creates `Catalpa-Automations/exness-bot` and pushes.
- It does not contain `.env` values, `accounts_config.json`, `ntfy_topic.txt`, author book binaries, or other bots that share the box.
