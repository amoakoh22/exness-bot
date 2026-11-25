# SAXON AI v2: The Alpha Syndicate Trading System Strategy Guide

This guide establishes the multi-dimensional trading methodology for the Alpha Syndicate Trading System. It integrates seven elite trading disciplines into a cohesive, rule-based quantitative decision engine.

---

## SECTION 1: MACRO TREND FILTER (Stan Weinstein's Stage Analysis)

Every trading asset moves through four distinct stages. The system must categorize the macro structure (using H4 and Daily timeframes) before evaluating any execution signals.

```text
       STAGE 2: MARKUP (Advancing Phase)
             /\  
            /  \     STAGE 3: DISTRIBUTION
           /    \____/ \  
          /             \  
_________/               \   STAGE 4: MARKDOWN
STAGE 1: ACCUMULATION     \  /
                           \/
```

### Stage 1: The Accumulation Phase
- **Characteristics**: Price moves sideways in a range. The 30-week (or 150-period on H4) Moving Average is flat.
- **VPA Signature**: Extreme volume spikes on down candles with narrow spreads (insiders absorbing supply).
- **Trading Action**: **WAIT**. Do not establish size until a Stage 2 breakout is confirmed.

### Stage 2: The Advancing Phase (Markup)
- **Characteristics**: Price is above the rising 150-period Moving Average. Higher Highs and Higher Lows (HH/HL) are established.
- **VPA Signature**: Rising volume on up candles (validation), contracting volume on pullbacks.
- **Trading Action**: **BUY ONLY**. Long positions are permitted; short positions are strictly forbidden.

### Stage 3: The Distribution Phase
- **Characteristics**: Price moves sideways after a long uptrend. Moving Average flattens. High volatility.
- **VPA Signature**: Churning (high volume, narrow spreads at range highs) and wide spread down bars on high volume.
- **Trading Action**: **WAIT / PROTECT**. Close existing long positions. Do not enter new positions.

### Stage 4: The Declining Phase (Markdown)
- **Characteristics**: Price is below the falling 150-period Moving Average. Lower Highs and Lower Lows (LH/LL).
- **VPA Signature**: Rising volume on down candles, weak volume on upward pullbacks (anomalies).
- **Trading Action**: **SELL ONLY**. Short positions are permitted; long positions are strictly forbidden.

---

## SECTION 2: MARKET STRUCTURE (Brian Shannon's Multiple Timeframe Analysis)

The system aligns three distinct timeframes to ensure macro trend agreement and precise execution.

1.  **Background (H4 Timeframe)**: Determines the Stan Weinstein **Trend Stage** and identifies major weekly/daily support and resistance levels.
2.  **Foreground (H1 Timeframe)**: Identifies intermediate trends, chart patterns, and dynamic support/resistance (AutoSR lines).
3.  **Entry/Tactical (M30/M5 Timeframe)**: Pinpoints the exact candle pattern, volume climax, and local S/R retests for trade execution.

**Rule of Alignment**: Do not execute a trade unless H1 and H4 agree on the trend direction.

---

## SECTION 3: THE ENGINE (Richard Wyckoff & Anna Coulling VPA)

Volume Price Analysis operates on the law of **Effort vs. Result**. Volume represents effort; price spread (range of the candle) represents the result.

### 1. Harmony (Validations)
- **Wide Spread + High Volume**: Strong buying/selling pressure. Validates the continuation of the move.
- **Narrow Spread + Low Volume**: Normal pullback or consolidation. Validates trend health.

### 2. Disharmony (Anomalies)
- **Wide Spread + Low Volume**: Trap move. Lacks institutional backing. Prepare for reversal.
- **Narrow Spread + High Volume**: Churning. Professional money is absorbing or distributing orders. Reversal is imminent.

---

## SECTION 4: CONGESTION & COMPRESSION (Mark Minervini's VCP)

The **Volatility Contraction Pattern (VCP)** represents a period of systematic digestion where supply is dried up.

### VCP Key Indicators:
1.  **Progressive Contractions**: The price range contracts from left to right (e.g., $10\% \to 5\% \to 2\%$).
2.  **Volume Drying**: Volume must decrease significantly at each contraction trough.
3.  **The "Cheat" Entry**: A micro-consolidation at the very end of the contraction. The breakout of this micro-range is the entry trigger.

---

## SECTION 5: MICRO-TRIGGERS (Steve Nison's Candlesticks)

Candlestick patterns are only valid when they occur at **key S/R levels or AutoSR zones**.

### Reversal Triggers:
*   **Hammer / Pinbar (Bullish)**: Long lower wick, small body at the bottom of the range. Represents rejection of lower prices.
*   **Shooting Star (Bearish)**: Long upper wick, small body at the top of the range. Represents rejection of higher prices.
*   **Engulfing (Bullish/Bearish)**: The current candle body completely covers the previous candle body.

---

## SECTION 6: SPECIFIC BTCUSD & AUTOSR OBSERVATIONS

For Bitcoin (BTCUSD) trading on lower/medium timeframes (M5/M30), apply these specialized visual rules:

### 1. Bullish Setups

#### Setup 1.1: Stopping followed immediately by Effort Up
- **Pre-condition**: Massive, above-average wide-spread **EFFORT DOWN** candles.
- **Stopping Candle**: Narrow body with both upper and lower wicks. The low of this stopping candle must create a **LuxAlgo Auto Support** blue line.
- **The Trigger**: Immediately following the stopping candle, a wide-spread **Effort Up** candle forms with very little wick on both ends, satisfying Higher Low (HL > HL).
- **Action**: Place BUY Order.

#### Setup 1.2: Stopping + Non-Trigger + Effort UP
- **Pre-condition**: A stopping candle forms at support but is followed by a neutral/non-trigger candle.
- **The Trigger**: A subsequent strong **Effort Up** candle breakouts above the local highs.
- **Action**: Place BUY Order (90% historical probability).

### 2. Bearish Setups

#### Setup 2.1: Topping + Effort Down
- **Signature**: A topping tail/climax candle followed immediately by an **Effort Down** candle.
- **Confirmation**: The sell is confirmed if and only if these candles are strictly sequential ($n, n+1$).
- **Exit Condition**: Exit the sell trade immediately if the sequence is followed by a "Stopping + Effort UP" pattern in a sideways market.

#### Setup 2.2: Topping + Topping
- **Signature**: Two sequential topping candles.
- **Confirmation**: Validated if the second candle creates a Lower Low (LL < LL).
- **Action**: Place SELL Order.

#### Setup 2.3: EFFORT DOWN + AutoSR Red B+
- **Signature**: An **Effort Down** candle occurs at or near the LuxAlgo AutoSR Red Resistance level.
- **Action**: Place SELL Order.

---

## SECTION 7: RISK & MONEY MANAGEMENT (Brent Donnelly & Don Guy)

No trade is executed without satisfying strict mathematical risk controls.

### 1. Volatility-Based Stop Loss (ATR)
- Set stops based on $2.0 \times \text{ATR}(14)$ or structural support/resistance (whichever is wider).
- This ensures the trade is protected from market noise.

### 2. Asymmetric Risk (Brent Donnelly)
- Minimum Risk-to-Reward (R:R) ratio of **1:2** on all entries.
- If the target resistance/support does not allow a 1:2 ratio, **DO NOT TRADE**.

### 3. Dynamic 1% Risk Position Sizing (Don Guy)
- Calculate lot size dynamically based on current Account Equity:
  $$\text{Lot Size} = \frac{\text{Account Equity} \times 0.01}{\text{Stop Loss Distance in Points} \times \text{Point Value}}$$
- Risk is strictly capped at 1% per trade.

### 4. Time-Stop Rule (Brent Donnelly)
- If a position remains open for **12 bars** (6 hours on M30) and has not reached its target or stop loss, close the trade at market price to free up capital and avoid holding risk through session transitions.

### 5. Breakeven Adjustment
- Automatically move the Stop Loss to the entry price (Breakeven) once the price reaches $+1.5 \times \text{ATR}$ in profit.
