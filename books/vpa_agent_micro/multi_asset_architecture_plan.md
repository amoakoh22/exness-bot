# Architecture Blueprint: Multi-Asset Class Classifier & Dynamic Consensus

This document details the design and implementation roadmap for transitioning the VPA Agent from a single-asset (Gold) system to a dynamic **Multi-Asset trading system**. This architecture enables the agent to trade Forex, Metals, Cryptocurrencies, Equities, and Energy assets, dynamically adapting its risk sizing, fundamental biases, and vision analysis parameters.

---

## 1. Core Architecture Overview

To trade any liquid asset class, the agent utilizes a centralized configuration pipeline that automatically resolves the symbol class and loads the corresponding macro rules:

```mermaid
graph TD
    A[MT5 Target Symbol: e.g., EURUSD, BTCUSD] --> B[Asset Class Classifier]
    B --> C{Determine Class}
    C -->|FOREX| D[Forex Macro Rules & Prompt]
    C -->|CRYPTO| E[Crypto Macro Rules & Prompt]
    C -->|METALS| F[Metals Macro Rules & Prompt]
    C -->|EQUITIES| G[Equities Macro Rules & Prompt]
    
    D & E & F & G --> H[VPA Brain Dynamic Prompt Ingest]
    H --> I[SOTA Consensus scorecard Evaluation]
```

---

## 2. Macroeconomic & Geopolitical Relationship Matrix

Each asset class responds differently to macroeconomic and geopolitical drivers. The classifier dynamically maps these variables:

| Asset Class | GIRI Index Bias (Geopolitics/Supply Chain) | Hawkish Central Bank Bias (Higher Rates) | Dovish Central Bank Bias (Lower Rates) | Key External Correlations |
| :--- | :--- | :--- | :--- | :--- |
| **METALS** (Gold/Silver) | 📈 **Safe-Haven Inflow**: Positive confidence boost on BUY setups. | 📉 **Yield Drag**: Cautions on BUY setups, supports SELL. | 📈 **Inflation Hedge**: Supports BUY, penalizes SELL. | Inverted to US Dollar Index (DXY) and Real Yields. |
| **FOREX** (USD-paired) | 📉 **Flight to USD**: Devalues risk currencies (e.g. EURUSD, GBPUSD drop). | 📈 **Yield Inflow**: Strengthens USD; EURUSD drops. | 📉 **Yield Outflow**: Weakens USD; EURUSD rises. | Correlated to Interest Rate Differentials and DXY. |
| **CRYPTO** (BTC/ETH) | ➡️ **Neutral / Volatile**: Temporary hedge but sensitive to global liquidity drops. | 📉 **Liquidity Drain**: High risk-off impact; Bearish. | 📈 **Expansionary Boost**: Promotes risk-on assets; Bullish. | Heavily correlated to Nasdaq (NDX) and global liquidity indices. |
| **EQUITIES** (Indices/Stocks) | 📉 **Risk-Off contraction**: High systemic risk creates equity sell-offs. | 📉 **Valuation Compression**: Increases cost of debt; Bearish. | 📈 **Multiple Expansion**: Eases capital borrowing; Bullish. | Correlated to corporate earnings and credit spreads. |

---

## 3. Python Scaffolding: `AssetClassClassifier`

The following code is the reference implementation for the asset adapter class:

```python
import os
import sys

class AssetClass:
    METALS = "METALS"
    FOREX = "FOREX"
    CRYPTO = "CRYPTO"
    EQUITIES = "EQUITIES"

class AssetClassifier:
    def __init__(self, symbol: str):
        self.symbol = symbol.strip().upper()
        
    def get_class(self) -> str:
        """
        Classifies the MT5 symbol into its correct asset class.
        """
        # Metals
        if any(metal in self.symbol for metal in ["XAU", "XAG", "GOLD", "SILVER"]):
            return AssetClass.METALS
            
        # Crypto
        if any(crypto in self.symbol for crypto in ["BTC", "ETH", "SOL", "XRP"]):
            return AssetClass.CRYPTO
            
        # Forex (Check for 6-letter currency pairs or standard suffix variations)
        forex_pairs = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "USDCAD", "USDCHF", "NZDUSD"]
        clean_symbol = self.symbol.split(".")[0] # strip broker suffixes like .x or m
        if clean_symbol in forex_pairs or (len(clean_symbol) == 6 and clean_symbol.isalpha()):
            return AssetClass.FOREX
            
        # Default fallback is Equities/Indices
        return AssetClass.EQUITIES

    def get_consensus_rules(self, giri_score: float) -> dict:
        """
        Returns macro alignment multipliers and bias rules based on symbol class.
        """
        ac = self.get_class()
        
        if ac == AssetClass.METALS:
            return {
                "safe_haven_multiplier": 1.15 if giri_score >= 0.6 else 1.0,
                "short_restricted": giri_score >= 0.8,
                "fed_sentiment_bias": {"Hawkish": "SELL_BIAS", "Dovish": "BUY_BIAS", "Neutral": "NO_BIAS"},
                "giri_bias_label": "Safe-Haven Boost" if giri_score >= 0.6 else "Standard Risk"
            }
            
        elif ac == AssetClass.FOREX:
            # Assuming currency pair is USD-quoted (e.g. EURUSD where USD is the quote)
            is_usd_quote = self.symbol.endswith("USD") or self.symbol.startswith("EUR") or self.symbol.startswith("GBP")
            giri_bias = "USD Flight (Bearish Pair)" if (giri_score >= 0.6 and is_usd_quote) else "Standard Risk"
            return {
                "safe_haven_multiplier": 0.85 if (giri_score >= 0.6 and is_usd_quote) else 1.0,
                "short_restricted": False,
                "fed_sentiment_bias": {"Hawkish": "SELL_BIAS", "Dovish": "BUY_BIAS", "Neutral": "NO_BIAS"} if is_usd_quote else {"Hawkish": "BUY_BIAS", "Dovish": "SELL_BIAS", "Neutral": "NO_BIAS"},
                "giri_bias_label": giri_bias
            }
            
        elif ac == AssetClass.CRYPTO:
            return {
                "safe_haven_multiplier": 0.90 if giri_score >= 0.7 else 1.0, # High systemic risk is usually risk-off for crypto
                "short_restricted": False,
                "fed_sentiment_bias": {"Hawkish": "SELL_BIAS", "Dovish": "BUY_BIAS", "Neutral": "NO_BIAS"},
                "giri_bias_label": "Liquidity Compression" if giri_score >= 0.7 else "Standard Risk"
            }
            
        # Default/Equities
        return {
            "safe_haven_multiplier": 0.80 if giri_score >= 0.6 else 1.0, # Bearish equities
            "short_restricted": False,
            "fed_sentiment_bias": {"Hawkish": "SELL_BIAS", "Dovish": "BUY_BIAS", "Neutral": "NO_BIAS"},
            "giri_bias_label": "Risk-Off contraction" if giri_score >= 0.6 else "Standard Risk"
        }
```

---

## 4. Dynamic VPA Brain Prompt Ingestion

During prompt construction in `vpa_brain.py`, the system prompt adapts dynamically. The instructions injected into the LLM system prompt vary based on the resolved asset class rules:

```python
# In vpa_brain.py:
classifier = AssetClassifier(SYMBOL)
rules = classifier.get_consensus_rules(giri_score)

prompt_instructions = f"""
You are the SOTA Financial Analyst.
Analyze target asset: {SYMBOL} (Class: {classifier.get_class()})

DIVERGENCE & CONSENSUS RULES FOR THIS ASSET:
1. GIRI Index is {giri_score:.3f}. Current geopolitical bias is: {rules['giri_bias_label']}.
2. If Bloomberg TV live transcripts/OCR headlines show Hawkish central bank stance, it implies {rules['fed_sentiment_bias'].get('Hawkish', 'NO_BIAS')} for {SYMBOL}.
3. If Bloomberg TV live transcripts/OCR headlines show Dovish central bank stance, it implies {rules['fed_sentiment_bias'].get('Dovish', 'NO_BIAS')} for {SYMBOL}.
4. Enforce consensus validation: If your technical setup (Stage, VPA candle) points in one direction but the implied macro fundamentals point in the opposite direction, you MUST flag a divergence and lower your confidence below 75% or issue a WAIT.
"""
```

---

## 5. Contract Point & Lot Sizing Adaptation (MT5)

Point scaling differs widely across assets. The broker integration must read symbol metrics dynamically:

```python
# In trade_executor.py:
def get_symbol_metrics(symbol):
    import MetaTrader5 as mt5
    if not mt5.initialize():
        raise RuntimeError("MT5 Init failed")
        
    info = mt5.symbol_info(symbol)
    if not info:
        raise ValueError(f"Symbol {symbol} not found on broker.")
        
    return {
        "point_value": info.point,             # EURUSD = 0.00001, XAUUSD = 0.01
        "contract_size": info.trade_contract_size, # EURUSD = 100000, XAUUSD = 100
        "min_lot": info.volume_min,            # standard minimum 0.01
        "digits": info.digits                  # decimals
    }
```

This dynamically adjusts the stop-loss distance and lot size calculations, preventing hardcoded value failures for non-metals assets.
