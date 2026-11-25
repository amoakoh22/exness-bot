# Live risk-conversion verification
Verified 2026-11-05 21:54:49 Africa/Accra (GMT). Public Yahoo 1H indicative latest closes, not broker executable quotes.

0.01 lots; same 20-pip technical stop before/after; after includes a full 2-pip spread allowance.
|Pair|Current quote|Before $/pip|Correct $/pip|Before risk $|After risk $|
|---|---:|---:|---:|---:|---:|
|USDJPY|157.71400|0.063406|0.063406|1.268118|1.394930|
|EURJPY|176.89600|0.056530|0.063406|1.130608|1.394930|
|GBPJPY|212.07800|0.047152|0.063406|0.943049|1.394930|
|USDCAD|1.40190|0.100000|0.071332|2.000000|1.569299|

## Actual contemporaneous technical proposals
|Version|Pair|Playbook|Unchanged technical SL|True spread-inclusive risk $|Emitted risk $ / skipped|
|---|---|---|---:|---:|---:|
|before|EURJPY|breakout|177.06351|1.18893|0.95|
|before|EURJPY|mean_revert|176.71732|1.25974|1.01|
|before|GBPJPY|breakout|212.31325|1.61841|1.11|
|before|GBPJPY|mean_revert|211.82707|1.71785|1.18|
|before|GBPJPY|impulse|212.29757|1.51897|1.04|
|before|USDCAD|breakout|1.40055|1.10711|1.35|
|before|USDCAD|mean_revert|1.40334|1.17141|1.44|
|after|EURJPY|breakout|177.06351|1.18893|1.19|
|after|EURJPY|mean_revert|176.71732|1.25974|1.26|
|after|GBPJPY|breakout|212.31325|1.61841|1.62|
|after|GBPJPY|mean_revert|211.82707|1.71785|1.72|
|after|GBPJPY|impulse|212.29757|1.51897|1.52|
|after|USDCAD|breakout|1.40055|1.10711|1.11|
|after|USDCAD|mean_revert|1.40334|1.17141|1.17|

Notes: technical stops are now never squeezed to fit $2. All proposals above $2 including spread are rejected. Existing 1:1.2 minimum technical TP logic is retained. USDJPY and CAD dollar conversion changes with market prices; actual spread, slippage and gap loss can exceed an estimate. This did not place orders or change the routine.
