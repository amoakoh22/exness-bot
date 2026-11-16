# Project Dashboard: Future Strategy & Development Backlog

This document acts as the planning board and backlog tracker for future enhancements to the **SAXON AI VPA Trading Agent**.

---

## 🗺️ High-Level Project Roadmap

```mermaid
gantt
    title VPA Agent Development Roadmap
    dateFormat  YYYY-MM-DD
    section Phase 1 (Completed)
    Geospatial & Alternative Feeds  :done, 2026-07-15, 2026-07-16
    SOTA Consensus & Self-Evolution  :done, 2026-07-16, 2026-07-16
    section Phase 2 (Backlog)
    Multi-Asset Configuration Architecture :active, 2026-07-17, 7d
    Strategy Backtesting & Simulation Suite : 10d
    section Phase 3 (Future)
    Partial Exits & Order Scaling  : 14d
    Telegram Notification Bridge   : 5d
```

---

## 📋 Active Backlog & Feature Pipeline

### 1. Multi-Asset Trading Adapter (High Priority)
*   **Goal**: Enable seamless execution on non-metals symbols (e.g. `EURUSD`, `GBPUSD`, `BTCUSD`, `US30`).
*   **Tasks**:
    - [ ] Move hardcoded `SYMBOL` in `trade_executor.py` to environment variables or CLI flags (`--symbol`).
    - [ ] Deploy the `AssetClassifier` class (documented in `multi_asset_architecture_plan.md`) to dynamically resolve GIRI safe-havens, interest rate differentials, DXY correlations, and grid-outage sensitivities.
    - [ ] Fetch broker symbol metrics dynamically (`mt5.symbol_info(symbol)`) to scale lot sizes and Stop Loss prices.

### 2. Standalone Backtesting & Strategy Simulator
*   **Goal**: Benchmark the agent's VPA and consensus rules against historical candle databases before live trading.
*   **Tasks**:
    - [ ] Build a replay loop that reads historical candle logs from local CSV/DB.
    - [ ] Pass sequential screenshots/rates data to the VPA Brain.
    - [ ] Log hypothetical entries, trailing exits, and calculate cumulative Sharpe ratios and maximum drawdown statistics.

### 3. Order Management: Partial Exits & Scale Outs
*   **Goal**: Improve capital preservation by scaling out of positions at intermediate structural levels.
*   **Tasks**:
    - [ ] Refactor `order_monitor.py` to support partial close orders (e.g. closing $50\%$ of the volume at target 1, and trailing the remainder at breakeven).
    - [ ] Implement trailing average true range (ATR) stops that trail the active bid/ask instead of hard stops.

### 4. Interactive Notifications & Telegram Bridge
*   **Goal**: Broadcast real-time execution states, consensus scorecards, and entry charts directly to mobile notifications.
*   **Tasks**:
    - [ ] Create a lightweight notification webhook client.
    - [ ] Attach generated entry screenshots (`trade_history_images/`) and rich text consensus card data to notification payloads.
