# VPA Agent: Granular Memory & Trading Continuity Analysis

This report presents an in-depth audit of the VPA Agent's persistent memory architectures, trading continuity mechanisms, state persistence storage, and execution lifecycle.

---

## 📌 EXECUTIVE SUMMARY

The VPA Agent possesses **robust, multi-layered persistent memory** and **seamless trading continuity**. It does **not** operate as a stateless bot. State, historical lessons, trade performance, rolling news memory, and active position data are continuously persisted to disk (via SQLite and JSON state stores) and re-injected into the AI decision pipeline on every cycle and across system restarts.

---

## 🧠 1. PERSISTENT MEMORY ARCHITECTURE

The memory system is structured across 4 distinct persistent layers:

| Layer | Storage Mechanism & Scope |
| :--- | :--- |
| **1. Historical Trade Memory** | `trades.db` (SQLite) & `performance_logger` |
| **2. Self-Reflection & Lessons** | `lessons_learned.json` & `trade_evaluator` |
| **3. Dynamic Strategy Evolution** | `agent_parameters.json` & `dynamic_rules.json` |
| **4. Fundamental Rolling Memory** | `alternative_data_state.json` (15m window) |

### Layer Details:

1. **Trade History Database (`trades.db`)**:
   - Every executed order (entry price, stop loss, take profit, confidence, strategy used, technical/fundamental reasoning, and magic number) is logged to an SQLite database.
   - On every cycle, `sync_with_mt5()` queries MetaTrader 5 live to update closed positions, exit prices, and PnL.

2. **Self-Reflection Memory (`lessons_learned.json`)**:
   - When a trade closes, `trade_evaluator.py` runs a retrospective AI critique comparing initial setup reasoning against actual outcomes.
   - It distills specific self-corrections (e.g., *"Past memory confirms 9 SELL trades on XAUUSD produced net-negative outcome - reinforce Stage 2 BUY directive"*).
   - `load_lessons_learned()` injects the top 10 most recent lessons directly into the system prompt for every new trade analysis.

3. **Dynamic Rule Evolution (`agent_parameters.json` & `dynamic_rules.json`)**:
   - The evaluator automatically mutates strategy parameters (like `min_confidence_threshold` and `divergence_penalty`) based on rolling win/loss performance.
   - `vpa_brain.py` loads these parameters dynamically before prompting the AI, ensuring strategy rules evolve over time.

4. **Rolling Fundamental Memory (`alternative_data_state.json`)**:
   - Handled by `AlternativeDataStateManager` in `news_audio_bridge.py`.
   - Persists a rolling 15-minute buffer of Bloomberg TV OCR headlines, live audio transcripts, and sentiment scores.
   - Prevents duplicate inputs and preserves macro context across market cycles and process restarts.

---

## 🔄 2. TRADING CONTINUITY & RECOVERY

### A. Position Re-attachment Across Restarts
If the agent daemon, server, or machine restarts while a trade is open:
1. `main_agent.py` connects to MetaTrader 5 via `get_open_position_data()`.
2. It detects the active open trade directly from the broker.
3. The agent **automatically switches from HUNTER MODE to MANAGER MODE**.
4. Rather than scanning for new entries, it continuously tracks ticket ID, entry price, elapsed duration (in minutes), floating PnL, and dynamic ATR/VPA stop conditions.

### B. Single Position Rule
`trade_executor.py` checks `count_open_trades()`. If an open position exists on the traded symbol (`XAUUSD`), new entries are blocked (`Waiting for open trade to close`), eliminating trade stacking or duplicate order conflicts.

### C. Watchdog Supervision
The self-healing supervisor (`watchdog.py`) monitors process health via `health_state.json`. If the agent crashes or hangs:
- The watchdog restarts `main_agent.py --daemon` in the background.
- Upon startup, the agent re-attaches to MT5, restores position tracking, and resumes continuous operation without manual intervention.

---

## 📊 3. DYNAMIC DASHBOARD PERSISTENCE (`web_data.json`)

On every cycle, `main_agent.py` serializes its complete state to `web_data.json`:
* `last_update` timestamp.
* `decision_data` (complete VPA narrative, consensus scorecard, Weinstein stage, confidence).
* `current_position` (live PnL, entry price, duration).
* `system_mode` (`HUNTER` vs `MANAGER`).

This guarantees that refreshing or re-opening the web UI instantly displays the exact active state of the agent.

---

## 💡 4. SUMMARY OF FINDINGS & RECOMMENDATIONS

### Strengths Identified:
✅ **Full State Persistence**: State is stored in SQLite & JSON, surviving process restarts.
✅ **Continuous Self-Reflection**: Past trading mistakes directly shape future confidence scores via prompt injection.
✅ **Robust Position Tracking**: Broker-level position detection prevents orphaned trades or lost position state.
✅ **Fault-Tolerant Watchdog**: Automatic crash recovery preserves trading continuity.

### Recommendations for Future Enhancement:
1. **Trade History Lookback Window**: Currently, `load_lessons_learned()` takes the last 10 lessons. We can scale this to filter by symbol or market regime.
2. **Trailing Stop Enforcement**: Trailing stops currently activate on VPA reversals or structural target hits. Adding automated broker-side trailing stop modification in MT5 for open winning positions will further lock in profits.
