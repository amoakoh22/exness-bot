# Trailing-stop and stop-width research — NOT a live recommendation to trade

Cutoff: 2026-11-05 21:30 Africa/Accra (GMT). Requested window begins 2026-08-07. Public Yahoo Finance via yfinance; exact input CSVs/hashes in `trailing_data/manifest.json`. 9 original-scanner parity checks and execution self-tests passed. No live routine changed; no trades placed.

## 1. Real trades: what can actually be established

Journal contains **11 closed trades, 6 wins, 5 losses, net $+1.62**. Every row lacks entry timestamp, original SL, original TP and original size. `ts` is a journal-write timestamp, demonstrably later than the explicit exit times in notes. It cannot be treated as entry or precise exit time. Thus none can be faithfully replayed. A winning close reveals TP but not SL; a losing close reveals approximate SL but not TP. Slippage and spread make even those inferences uncertain. We did not invent inputs or substitute the strategy default for actual orders.

|Journal write time (Accra GMT)|Pair/side|Actual $|Actual fixed replay|Hourly saved|BE only|No TP|ATR 1/1.5/2|
|---|---|---:|---|---|---|---|---|
|11-05 00:52:22|USDJPY BUY|-1.37|N/A|N/A|N/A|N/A|N/A|
|11-05 07:05:00|GBPUSD BUY|+2.49|N/A|N/A|N/A|N/A|N/A|
|11-05 09:29:14|GBPUSD BUY|-0.85|N/A|N/A|N/A|N/A|N/A|
|11-05 12:34:46|USDCAD SELL|-1.22|N/A|N/A|N/A|N/A|N/A|
|11-05 15:35:05|AUDUSD SELL|+0.56|N/A|N/A|N/A|N/A|N/A|
|11-05 15:35:05|USDJPY BUY|-1.34|N/A|N/A|N/A|N/A|N/A|
|11-05 16:31:07|AUDUSD SELL|+0.81|N/A|N/A|N/A|N/A|N/A|
|11-05 16:31:07|NZDUSD SELL|+0.71|N/A|N/A|N/A|N/A|N/A|
|11-05 17:30:44|GBPUSD SELL|-1.20|N/A|N/A|N/A|N/A|N/A|
|11-05 19:33:19|AUDUSD SELL|+0.97|N/A|N/A|N/A|N/A|N/A|
|11-05 19:33:19|GBPJPY SELL|+2.06|N/A|N/A|N/A|N/A|N/A|

Fetched 1H and 15m data for every journal pair plus 5m data around November 5; these do not reconstruct absent order metadata. Need broker order/deal export with entry/exit UTC, direction, volume, original SL/TP, modifications, commissions and swap, and preferably broker bid/ask ticks. Aggregate real-trade $1.62 is observed, not a simulated trailing result.

## 2. Protocol, execution, and limitations

- Recreated the four playbooks from `scan_multi.py`, same 20h extremes, Wilder-style EWM ATR/RSI, partial 4H EMA50/200 using only closed 1H data, stop clipping, 0.25ATR filter, 126h momentum and technical scoring from `decide.py`. Enter next available bar open, not the signal bar high/low. No future bars used for signals.
- **Technical-only counterfactual, not a reproduction of actual discretionary TAKEs.** Historical point-in-time news, sentiment and evolving learned weights are unavailable. Do NOT apply today's learned weights retrospectively. Tie-breaking score, symbol, play; one position per symbol, max two open, fixed 0.01 lots. No leverage/margin/reinvestment or account-bankruptcy simulation. All PnL totals are uncapitalized research: a $21.67 account could fail long before the end. Drawdown is closed-trade peak-to-trough, not intratrade equity/margin drawdown.
- 90 calendar-day window uses 1H path bars. 15m common subwindow permits genuinely observed 15/30/60-minute checks. Terminal 72h is reserved for follow-up; no entries without a common full 72h observation horizon. Every variant has a 72-calendar-hour hold deadline and exits on the next available quote (a research exit not in the live rules); weekends count. 24h/120h sensitivities are also reported. Gap stop fills use next open, not guaranteed stop price. Protective SL/TP active intrabar independently of check frequency. Ambiguous bars use SL-first; TP-first sensitivity shown separately.
- Mid-like Yahoo OHLC is only a proxy for executable broker prices. FX spread 1.5 pips (1 and 2 sensitivity); gold spread $0.30. Half at entry and half at executable liquidation, continuous barriers on bid/ask proxy. No swap/commission/slippage beyond gap stops, variable rollover spread or latency. Positive spread charged even on timeout.
- **Saved rule operationalized:** R = executed entry-to-original-SL. Check current executable close only; >=0.7R set SL entry+1 favorable pip; >=1R tighten to max(0.5R locked, current gain-0.7R). Never loosen. Near TP = within 0.2R and last 15m/1H close momentum favorable, extend once by 1R. Those near-TP/momentum/extension-count details were unspecified; this is ONE explicit interpretation, not proof for every discretionary version. BE-only uses 0.7R/+1 pip and fixed TP; no-TP uses identical BE/trail but removes TP from entry. Checks at wall-clock :00/:15/:30/:45, not an idealized every-tick trailing stop. Live scans around :10/:25 are not precisely replicated.
- ATR width variants use max(original executed risk distance, k*ATR1H), k=1/1.5/2: genuinely widen, never narrow. TP retains the baseline net initial reward/risk multiple; fixed 0.01 lots means wider dollar risk. Not combined with trailing. Original R is variant-specific; paired dollar change is therefore the clearer comparison. Avg R equals empirical R expectancy, not statistical proof of an edge.
- Correct USD conversions: 0.01 FX lots = 1000 base units; quote JPY converted using the available USDJPY bar open for crosses and actual exit price for USDJPY itself; quote CAD using actual USDCAD exit price (no future close used for entry risk). Gold assumes 0.01 lot = 1 oz but **GC=F is COMEX futures, NOT Exness XAUUSD** (basis, rolls, sessions). Gold conclusions are not reliable enough for deployment. The scanner incorrectly divides EURJPY/GBPJPY PnL risk by the cross price rather than USDJPY and fails to convert CAD PnL. Historical baseline intentionally preserves its geometry, but reports correct approximate dollar risk.
- Stopped-then-right: after SL, does executable price reach ORIGINAL TP within 72h of entry? Excludes the stop bar because order of extremes is unknowable, so conservative. This is hindsight, not by itself evidence to widen stops: wider losses and changed TP distances must also be counted.

## 3. Longer 1H-only sample: independent two-slot portfolios
|Variant|N|Win %|Avg/expected R|$/trade|PF|Max DD $|Total $|Mean risk $|Risk >$2 %|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|fixed|636|36.6|-0.097|-0.105|0.85|77.96|-66.75|1.07|2.2|
|breakeven_60|707|40.7|-0.140|-0.158|0.75|122.32|-111.65|1.07|2.4|
|saved_60|720|40.4|-0.144|-0.161|0.75|128.43|-116.04|1.07|2.4|
|trail_noTP_60|553|42.3|-0.011|-0.026|0.96|45.74|-14.23|1.08|2.5|
|ATR1.0|572|36.4|-0.099|-0.137|0.82|106.98|-78.53|1.19|5.6|
|ATR1.5|347|36.0|-0.112|-0.202|0.81|120.17|-69.97|1.66|24.5|
|ATR2.0|207|40.1|-0.026|+0.013|1.01|45.17|+2.79|2.21|42.5|

Raw eligible playbook candidates: 8766 across nine markets. Repeated hourly signals are admitted only when a symbol is flat; variants can select different later trades. Baseline SL-first ambiguous bars: 9. Management 15/30 minutes cannot be honestly reconstructed from this 1H-only window.

## 4. Higher-fidelity common 15m window: 2026-09-08 04:00 onward (Accra GMT)

### A. Same entry cohort (paired exit experiment)
|Variant|N|Win %|Avg/expected R|$/trade|PF|Max DD $|Total $|Mean risk $|Risk >$2 %|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|fixed|436|36.5|-0.111|-0.134|0.81|65.87|-58.43|1.11|1.8|
|breakeven_60|436|40.8|-0.119|-0.154|0.77|75.45|-67.34|1.11|1.8|
|saved_60|436|40.8|-0.118|-0.152|0.78|74.64|-66.40|1.11|1.8|
|saved_30|436|43.8|-0.101|-0.136|0.79|67.83|-59.34|1.11|1.8|
|saved_15|436|45.6|-0.133|-0.168|0.73|81.73|-73.11|1.11|1.8|
|trail_noTP_60|436|39.4|-0.119|-0.158|0.77|79.08|-68.85|1.11|1.8|
|ATR1.0|436|36.2|-0.115|-0.164|0.80|80.43|-71.66|1.23|3.9|
|ATR1.5|436|34.6|-0.155|-0.323|0.72|155.32|-141.04|1.75|31.7|
|ATR2.0|436|39.0|-0.077|-0.295|0.79|214.07|-128.82|2.33|56.7|

Same fixed-strategy entries for every row; exit durations differ, so nonbaseline rows can overlap more than two positions. Their aggregate DD and totals are diagnostic, NOT deployable account paths.

|Variant vs fixed|Paired $/trade change|95% entry-day block bootstrap CI|
|---|---:|---|
|breakeven_60|-0.020|[-0.068, +0.022]|
|saved_60|-0.018|[-0.073, +0.036]|
|saved_30|-0.002|[-0.063, +0.060]|
|saved_15|-0.034|[-0.117, +0.043]|
|trail_noTP_60|-0.024|[-0.110, +0.055]|
|ATR1.0|-0.030|[-0.098, +0.035]|
|ATR1.5|-0.189|[-0.378, -0.000]|
|ATR2.0|-0.161|[-0.452, +0.140]|

3,000 resamples, seed 4301. Entry-day blocks retain same-day dependence, not all serial dependence. No multiple-comparison adjustment; exploratory, not a pre-registered out-of-sample winner.

### B. Independent two-slot portfolios (no $2 admission gate)
|Variant|N|Win %|Avg/expected R|$/trade|PF|Max DD $|Total $|Mean risk $|Risk >$2 %|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|fixed|436|36.5|-0.111|-0.134|0.81|65.87|-58.43|1.11|1.8|
|breakeven_60|482|40.7|-0.133|-0.161|0.76|85.77|-77.66|1.12|2.3|
|saved_60|494|40.7|-0.134|-0.158|0.77|86.12|-77.98|1.12|2.2|
|saved_30|525|42.7|-0.145|-0.168|0.74|92.46|-88.03|1.11|1.9|
|saved_15|544|45.0|-0.142|-0.149|0.76|92.44|-81.16|1.11|2.2|
|trail_noTP_60|377|42.4|-0.055|-0.080|0.88|44.67|-30.32|1.12|2.4|
|ATR1.0|388|34.8|-0.152|-0.209|0.75|92.58|-80.91|1.23|4.4|
|ATR1.5|233|31.8|-0.237|-0.469|0.61|116.69|-109.31|1.70|27.9|
|ATR2.0|127|40.2|-0.059|-0.175|0.87|38.81|-22.27|2.26|48.0|

Capacity-constrained runs re-enter after exits and therefore do not isolate management effect. Stops are NOT forcibly clipped in ATR variants.

### C. Feasible $2-risk admission filter at 0.01 lots
|Variant|N|Win %|Avg/expected R|$/trade|PF|Max DD $|Total $|Mean risk $|Risk >$2 %|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|fixed|442|36.7|-0.108|-0.119|0.83|60.03|-52.60|1.09|0.0|
|breakeven_60|487|40.7|-0.128|-0.144|0.78|78.43|-70.32|1.10|0.0|
|saved_60|499|40.9|-0.128|-0.140|0.79|77.82|-69.69|1.09|0.0|
|saved_30|530|43.0|-0.132|-0.144|0.77|80.84|-76.41|1.09|0.0|
|saved_15|544|45.6|-0.133|-0.144|0.76|88.58|-78.54|1.09|0.0|
|trail_noTP_60|382|41.9|-0.061|-0.071|0.89|43.15|-26.99|1.09|0.0|
|ATR1.0|391|35.3|-0.142|-0.188|0.76|81.52|-73.65|1.19|0.0|
|ATR1.5|240|32.5|-0.224|-0.349|0.64|88.88|-83.84|1.40|0.0|
|ATR2.0|149|40.3|-0.063|-0.060|0.94|32.12|-8.92|1.59|0.0|

Reject, rather than tighten, any proposed initial trade with correct spread-inclusive risk >$2.00. This changes the market/time mix; ATR results here are not a clean causal width comparison. $2 is still 9.2% of $21.67; two simultaneous $2 risks are 18.5% before gaps.

## 5. Tight-stop hypothesis and risk feasibility

Fixed paired baseline: stopped-then-right = **164/436 = 37.6% of all trades**, or **59.4% of stop exits**. Median initial SL/ATR = 1.03; share below 0.5ATR = 0.0%.

|Pair|Baseline N|Median SL/ATR|Stopped then right % all|ATR1 mean risk $|ATR1.5 mean risk $|ATR2 mean risk $|ATR2 over $2 %|ATR2 median lot needed for <=$2|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|AUDUSD|72|1.11|38.9|0.92|1.19|1.57|8.3|0.0100|
|EURJPY|75|0.79|46.7|1.55|2.30|3.07|96.0|0.0065|
|EURUSD|87|1.05|35.6|1.12|1.58|2.11|46.0|0.0100|
|GBPJPY|42|0.78|45.2|1.76|2.62|3.49|100.0|0.0059|
|GBPUSD|45|1.05|26.7|1.27|1.83|2.45|77.8|0.0080|
|NZDUSD|48|1.22|31.2|0.90|1.10|1.45|0.0|0.0100|
|USDCAD|35|0.81|25.7|1.12|1.66|2.21|71.4|0.0090|
|USDJPY|32|0.79|46.9|1.38|2.05|2.73|84.4|0.0070|

Suggested fractional lots are mathematical requirements, NOT available order sizes. If broker minimum is 0.01 and required size is smaller, skip it or use a different contract/account; widening cannot respect the same dollar risk. Broker stop-distance and lot-step rules not modeled.

## 6. Sensitivities and diagnostics
|Variant|N|Win %|Avg/expected R|$/trade|PF|Max DD $|Total $|Mean risk $|Risk >$2 %|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|spread_1pip_fixed|427|36.8|-0.085|-0.119|0.83|57.17|-50.71|1.10|2.1|
|spread_2pip_fixed|435|36.1|-0.139|-0.167|0.77|79.82|-72.62|1.13|1.8|
|spread_1pip_saved60|490|43.1|-0.079|-0.106|0.83|60.38|-52.02|1.09|2.4|
|spread_2pip_saved60|486|40.7|-0.142|-0.172|0.75|91.44|-83.60|1.14|2.1|

Hourly check-offset sensitivity, matched fixed entries; 15m quotes only approximate the live :10/:25 schedule:
|Variant|N|Win %|Avg/expected R|$/trade|PF|Max DD $|Total $|Mean risk $|Risk >$2 %|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|saved60_offset0|436|40.8|-0.118|-0.152|0.78|74.64|-66.40|1.11|1.8|
|saved60_offset15|436|42.0|-0.124|-0.142|0.78|69.16|-61.72|1.11|1.8|
|saved60_offset30|436|42.0|-0.108|-0.138|0.79|69.56|-60.34|1.11|1.8|
|saved60_offset45|436|41.5|-0.130|-0.156|0.77|74.44|-68.09|1.11|1.8|

Common hold-deadline sensitivity, matched fixed entries with complete follow-up; 120h uses a smaller eligible cohort:
|Variant|N|Win %|Avg/expected R|$/trade|PF|Max DD $|Total $|Mean risk $|Risk >$2 %|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|fixed_24h|436|36.9|-0.105|-0.121|0.83|60.97|-52.72|1.11|1.8|
|saved_60_24h|436|40.8|-0.121|-0.150|0.77|76.11|-65.41|1.11|1.8|
|trail_noTP_60_24h|436|39.4|-0.138|-0.172|0.75|85.35|-75.11|1.11|1.8|
|ATR2.0_24h|436|41.1|-0.058|-0.227|0.81|165.36|-98.90|2.33|56.7|
|fixed_120h|424|35.8|-0.128|-0.155|0.79|65.62|-65.62|1.11|1.9|
|saved_60_120h|424|40.3|-0.133|-0.172|0.75|74.64|-72.91|1.11|1.9|
|trail_noTP_60_120h|424|38.9|-0.140|-0.184|0.74|78.21|-78.21|1.11|1.9|
|ATR2.0_120h|424|37.5|-0.106|-0.374|0.75|208.14|-158.39|2.33|56.4|

Baseline paired cohort by playbook:
|Variant|N|Win %|Avg/expected R|$/trade|PF|Max DD $|Total $|Mean risk $|Risk >$2 %|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|breakout|186|31.2|-0.196|-0.227|0.69|45.87|-42.14|1.03|0.0|
|impulse|54|33.3|-0.190|-0.222|0.69|12.62|-11.96|1.04|0.0|
|mean_revert|8|37.5|+0.049|+0.045|1.07|3.44|+0.36|1.03|0.0|
|trend_pullback|188|42.6|-0.012|-0.025|0.97|34.34|-4.69|1.22|4.3|

Nine markets evaluated; selected paired cohort covers 8 markets. Gold entries selected: 0. A market with zero admitted signals has no empirical exit-policy result.

TP-first ambiguity upper sensitivity (SL-first is primary):
|Variant|N|Win %|Avg/expected R|$/trade|PF|Max DD $|Total $|Mean risk $|Risk >$2 %|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|fixed|436|36.5|-0.111|-0.134|0.81|65.87|-58.43|1.11|1.8|
|saved_60|494|40.7|-0.125|-0.146|0.78|80.19|-72.05|1.12|2.2|

|Variant|15m portfolio ambiguous bars|72h/data-end exits|TP extensions|
|---|---:|---:|---:|
|fixed|0|1|0|
|breakeven_60|1|0|0|
|saved_60|3|0|9|
|saved_30|2|0|18|
|saved_15|3|0|36|
|trail_noTP_60|0|0|0|
|ATR1.0|0|1|0|
|ATR1.5|1|5|0|
|ATR2.0|0|10|0|

### Chronological half-sample check, same paired entries
|Variant|First-half $/trade|Second-half $/trade|
|---|---:|---:|
|fixed|-0.141|-0.128|
|breakeven_60|-0.184|-0.127|
|saved_60|-0.184|-0.122|
|saved_30|-0.164|-0.109|
|saved_15|-0.210|-0.128|
|trail_noTP_60|-0.162|-0.154|
|ATR1.0|-0.204|-0.127|
|ATR1.5|-0.309|-0.337|
|ATR2.0|-0.130|-0.452|

### Excluding gold (paired entries)
|Variant|N|Win %|Avg/expected R|$/trade|PF|Max DD $|Total $|Mean risk $|Risk >$2 %|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|fixed|436|36.5|-0.111|-0.134|0.81|65.87|-58.43|1.11|1.8|
|breakeven_60|436|40.8|-0.119|-0.154|0.77|75.45|-67.34|1.11|1.8|
|saved_60|436|40.8|-0.118|-0.152|0.78|74.64|-66.40|1.11|1.8|
|saved_30|436|43.8|-0.101|-0.136|0.79|67.83|-59.34|1.11|1.8|
|saved_15|436|45.6|-0.133|-0.168|0.73|81.73|-73.11|1.11|1.8|
|trail_noTP_60|436|39.4|-0.119|-0.158|0.77|79.08|-68.85|1.11|1.8|
|ATR1.0|436|36.2|-0.115|-0.164|0.80|80.43|-71.66|1.23|3.9|
|ATR1.5|436|34.6|-0.155|-0.323|0.72|155.32|-141.04|1.75|31.7|
|ATR2.0|436|39.0|-0.077|-0.295|0.79|214.07|-128.82|2.33|56.7|

## 7. Interpretation / recommendation

Hourly saved vs fixed, identical entries: expectancy $-0.152 vs $-0.134; delta $-0.018/trade. 30m vs hourly delta $+0.016; 15m vs hourly delta $-0.015. This answers exit-policy mechanics only, not the actual journal counterfactual.

Highest in-sample matched-entry dollar expectancy: **fixed**. This is not automatically deployable (risk cap, two-slot constraint, margin, data proxy, horizon and overfitting). Do not select a rule merely because this table has a maximum. Inspect paired CIs, chronological stability, feasible portfolio and non-gold results before any change.

30m versus hourly paired improvement: $+0.016/trade; 95% entry-day bootstrap CI [-0.015, +0.049]. More frequent management is not a demonstrated material improvement; the estimate is small and uncertainty matters. Moving the hourly check from :00 to :15 changes matched expectancy by $+0.011/trade (CI [-0.034, +0.059]), showing why scan phase needs validation.

**Exact research baseline to retain for paper validation:** original playbook SL/TP geometry; no +0.7R breakeven, no +1R trailing, no TP extension; one position per symbol, max two; 0.01 lots only if correct initial spread-inclusive USD risk <=$2, otherwise skip rather than clip a technically required wider stop. No tested variant shows a robust profitable edge: this is not an endorsement to continue live trading. A 72h timeout is a study assumption, not an established live parameter.

**Do not rely on the saved trailing rule as scientifically validated.** Keep existing protective orders intact; no automatic rule change has been made. Retrieve the actual order history first. Validate a frozen candidate on broker bid/ask or independent out-of-sample paper trades, including actual scan offset and margin. Do not widen at 0.01 lots where spread-inclusive initial risk exceeds $2. A less tight technical stop requires smaller contract size or skipping, not a larger risk allocation. The short actual history and proxy technical-only sample cannot justify a reliable live optimum.

Artifacts: `backtest_trailing.py`, input CSVs/manifest, `trailing_signals.csv`, `trailing_90d_trades.csv`, `trailing_15m_port_trades.csv`, `trailing_paired_trades.csv`, `trailing_risk_gated_trades.csv`. All reported timestamps Africa/Accra (GMT).
