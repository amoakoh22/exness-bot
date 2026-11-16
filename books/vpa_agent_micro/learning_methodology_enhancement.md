# Next-Gen Self-Learning Architecture: Dynamic Windows & Hermes Memory Agent

## 📌 EXECUTIVE SUMMARY & REVISED METHODOLOGY

Your intuition is **spot on** on both counts:

1. **Fixed Windows (12 Hours) Are Flawed**: Markets are non-linear and session-dependent. A 12-hour window during the Asian session may yield only 15 pips of noise, while a 12-hour window during NY NFP/CPI releases could yield 300 pips. Counterfactual evaluation must be **Dynamic, ATR-Scaled, and Structure-Driven**, evaluating predictions until structural targets, ATR breaches, or stage shifts occur.
2. **The VPA Agent ABSOLUTELY NEEDS the Hermes Agent**: Truncating memory to a flat JSON file of 10 items in `vpa_brain.py` is an architectural bottleneck. A dedicated **Hermes Agent** (an autonomous Memory & Meta-Learning Sub-Agent) is required to manage long-term market regime classification, semantic vector retrieval of setup-specific lessons, and continuous asynchronous counterfactual auditing.

---

## 🌊 1. DYNAMIC & STRUCTURE-DRIVEN EVALUATION WINDOWS

Instead of arbitrary wall-clock hours, predictions will be evaluated against **Dynamic Market Windows**:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    DYNAMIC COUNTERFACTUAL EVALUATION WINDOWS                │
├──────────────────┬──────────────────────────────────────────────────────────┤
│ Trigger Type     │ Evaluation Boundary Condition                            │
├──────────────────┼──────────────────────────────────────────────────────────┤
│ 1. Structural    │ Until price hits the next H1/H4 S/R level or VCP target. │
│ 2. Volatility    │ Until price moves by N × ATR(14) from entry price.       │
│ 3. Regime Shift  │ Until a Weinstein Stage transition occurs (e.g. Stage 2  │
│                  │ -> Stage 3).                                             │
└──────────────────┴──────────────────────────────────────────────────────────┘
```

### How Dynamic Evaluation Works:
* **High-Volatility Sessions (NY/London Overlap)**: Evaluation matures quickly as ATR expands and structural levels are reached within 2–6 bars.
* **Low-Volatility Sessions (Asia/Consolidation)**: Evaluation window extends elastically across bars until a volatility expansion or structural breach occurs.
* **MFE / MAE Ratio**: Measures Maximum Favorable Excursion vs Maximum Adverse Excursion relative to the dynamic ATR band at entry.

---

## 🏛️ 2. THE HERMES AGENT ARCHITECTURE

The **Hermes Agent** acts as an autonomous, dedicated Memory & Intelligence Sub-Agent operating alongside the VPA Execution Engine.

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                   VPA AGENT + HERMES AGENT ARCHITECTURE                     │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   ┌───────────────────────────┐         ┌───────────────────────────────┐   │
│   │     VPA EXECUTION AGENT   │         │          HERMES AGENT         │   │
│   │   (Fast M30/M5 Trading)   │         │  (Memory & Meta-Learning)     │   │
│   └─────────────┬─────────────┘         └───────────────┬───────────────┘   │
│                 │                                       │                   │
│                 │ 1. Fetch Regime-Specific Memory       │                   │
│                 │◄──────────────────────────────────────┤                   │
│                 │   (Filtered by Symbol, VCP, Stage)    │                   │
│                 │                                       │                   │
│                 │ 2. Stream Every Prediction & Context  │                   │
│                 ├──────────────────────────────────────►│                   │
│                 │                                       │                   │
│                 │                                       │ 3. Asynchronous   │
│                 │                                       │    Counterfactual │
│                 │                                       │    Price Audit    │
│                 │                                       │                   │
│                 │ 4. Mutate Parameters & Knowledge Graph│                   │
│                 │◄──────────────────────────────────────┤                   │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Key Responsibilities of the Hermes Agent:

1. **Context-Aware Semantic Memory Retrieval**:
   - Instead of injecting a flat list of 10 generic lessons, Hermes indexes all past trade outcomes and predictions by **Market Regime, Setup Type, and Volatility Profile**.
   - When the VPA Agent detects a *"Stage 2 VCP on XAUUSD"*, Hermes instantly retrieves the **top relevant lessons specifically for Stage 2 VCP setups on XAUUSD**, ignoring irrelevant trades.

2. **Asynchronous Counterfactual Auditing**:
   - Runs in a separate background process without blocking or delaying the fast M30 VPA trading cycle.
   - Monitors price progression for **all issued decisions** (`BUY`, `SELL`, `WAIT`, `HOLD`) across dynamic ATR/Structural boundaries.
   - Computes **Calibration Error & Brier Scores** to determine if AI confidence ratings are statistically accurate.

3. **Meta-Strategy Parameter Optimization**:
   - Continuously tests parameter shifts (`min_confidence_threshold`, `divergence_penalty`, `max_sl_atr_multiple`) against historical prediction data to find optimal regime-specific parameters.
   - Updates `agent_parameters.json` and `dynamic_rules.json` dynamically.

---

## 🛠️ 3. REVISED IMPLEMENTATION PLAN

1. **Phase 1: Dynamic Evaluation Window**:
   - Update outcome tracking to monitor price relative to `N × ATR` and `S/R proximity` rather than fixed 12-hour timestamps.
2. **Phase 2: Hermes Memory Sub-Agent (`hermes_agent.py`)**:
   - Create `hermes_agent.py` to handle regime-based memory indexing, prediction ledger management, and counterfactual auditing.
3. **Phase 3: Deep Context Injection**:
   - Replace flat file reading in `vpa_brain.py` with dynamic queries to `hermes_agent.get_regime_memory(symbol, stage, setup_type)`.
