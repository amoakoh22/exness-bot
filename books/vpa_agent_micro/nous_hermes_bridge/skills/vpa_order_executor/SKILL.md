---
name: vpa_order_executor
description: MT5 Execution Committee Member skill for direct MetaTrader 5 order execution, position tracking, and ATR trailing stop management.
---

# VPA Order Executor Skill

This skill is executed by **Committee Member 3 (MT5 Order Executor)** of The AI Management Committee.

## Purpose
Manages live order execution on MetaTrader 5, enforces single-position rules, monitors active trade PnL, and applies dynamic ATR trailing stops.

## Capabilities
- Query MT5 live position data to detect active open trades.
- Execute BUY/SELL market orders with dynamic lot sizing, SL, and TP.
- Monitor active trades in MANAGER MODE and apply dynamic VPA exits.
- Enforce circuit breakers and emergency kill-switch directives.
