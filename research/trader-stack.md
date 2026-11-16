# Boom trader stack (adopted 2026-11-05)
Sources: quants.md (QuantJourney open library, Apache-2.0, 50 backtested strategies); repo cloned at research/quantjourney-bt; ForexFactory calendar via faireconomy JSON mirror; yfinance proxies.

## Technical (decide.py reuses scan_multi playbooks)
- trend_pullback, breakout (Donchian 20h, cf. quants.md Donchian futures), mean_revert (RSI<=30/>=70, cf. O02/O13 RSI reversion: high win rate, low CAGR -> use small TP to EMA20), impulse (ATR expansion).
- Added from quantjourney example_orders_19_fx_momentum_lots: momentum lookback (126 bars; we use 126h) as +1 tech score when aligned; ATR-based stops. Note: quants.md shows FX momentum on daily was NEGATIVE (-14%) -> momentum only as a tiebreaker, not an entry.
- Lesson from library: simple SMA/RSI rules have Sharpe <0.5; edge comes from filtering + risk control, not one rule.
## Fundamentals
- Block a pair within +-30 min of HIGH-impact events on either currency (gold = USD). Spreads widen and stops slip on 0.01 lots.
- Rate differentials (carry) slow-moving; not automated (no reliable free live feed). Manual note: USD/JPY carry favors long USD/JPY holds.
## Sentiment
- USD bias: DXY 24h% minus 0.6*EURUSD 24h% (+-0.15 thresholds).
- Risk: SPY 24h%, VIX change and level vs 20. risk_on favors AUD/NZD longs, JPY/gold shorts; risk_off reverse.
- Score = tech + 1.5*alignment. Skip on double conflict, or single conflict with weak tech (<3).
## Hard filters
risk<=$2 after clip, SL>=0.25 ATR, max 2 slots, distinct symbols, equity stop $14.
