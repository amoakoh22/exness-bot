# Exness Bot (Boom)

Autonomous FX / gold trader for Samuel Amoakoh's Exness Real account **#223914937** ("Boom").

This repository is a **local staging copy** intended to become the private GitHub repo `Catalpa-Automations/exness-bot`. It was prepared on 16 Nov 2026. It is not a remote yet: do not add a remote or push until Samuel does that himself.

The bot still ran on the Grok Bot box (MT5 *web* terminal + hourly routine) when this copy was taken. The target is Google Antigravity on Samuel's Windows PC, placing orders through the **MetaTrader5 Python package** against the already-installed, already-signed-in MT5 desktop terminal.

## Start here

- Current operation: [docs/HOW_IT_RUNS.md](docs/HOW_IT_RUNS.md)
- Open work and ideas: [docs/PLANS.md](docs/PLANS.md) and [docs/ROADMAP.md](docs/ROADMAP.md)
- Proposed GitHub issues (not created): [ISSUES.md](ISSUES.md)
- Project rules (safety, risk, authorization): [AGENTS.md](AGENTS.md) (same text as [GEMINI.md](GEMINI.md))
- Antigravity setup package: [antigravity-migration/](antigravity-migration/)

## Standing risk rules (short form)

Full wording is in `AGENTS.md`. Do not weaken them.

- 0.01 lots; about $2 maximum risk per trade including spread; never squeeze the stop to fit
- Hard stop at equity $14 (place nothing, tell Samuel)
- At most 2 open positions, on different symbols
- Skip if spread is over 3 pips on FX or over $1.50 on gold
- ±30-minute high-impact news block on *new entries* only; open trades ride with fixed SL/TP
- Fixed SL/TP only — no trailing, never move stops
- Three legs every decision: Fundamentals, Technical, Sentiment

## Snapshot at copy time (16 Nov 2026 07:27 GMT / Africa/Accra)

Re-read the live account from MT5 after cutover. Do not assume these are still open.

- Balance about $29.08, equity about $29.53
- Journal: 68 closed trades, 34 wins / 34 losses, net +$9.03
- Last known opens: EURUSD sell 154379763 and USDCAD buy 154462092, both with fixed SL/TP

## Secrets

Never commit passwords, API keys, tokens, cookies, or card numbers. Environment variable *names* are listed in `antigravity-migration/README.md`. The live Boom scripts on the box do not read env vars; Yahoo Finance, the Faireconomy news calendar, and Dukascopy need no keys. Recreate `EXNESS_MT5_PASSWORD` (and related names) locally on the PC if needed — prefer attaching to an already-signed-in terminal so the password is unused.
