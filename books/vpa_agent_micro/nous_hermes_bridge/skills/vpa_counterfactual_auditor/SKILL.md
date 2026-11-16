---
name: vpa_counterfactual_auditor
description: Counterfactual Auditor skill executed by Poe Memory Subagent for tracking post-prediction price outcomes (MFE/MAE) and generating calibration self-corrections.
---

# VPA Counterfactual Auditor Skill

This skill is executed by **Poe (Altered Carbon Memory Subagent)**.

## Purpose
Tracks post-prediction price movement across all decisions (BUY, SELL, WAIT, HOLD) over dynamic ATR boundaries, calculates Maximum Favorable Excursion (MFE) vs Maximum Adverse Excursion (MAE), and computes confidence calibration scores.

## Capabilities
- Snapshot every scan prediction into `prediction_history`.
- Asynchronously query MT5 price data for matured predictions.
- Calculate MFE/MAE points and directional accuracy over dynamic ATR windows.
- Generate setup-matched calibration penalties and append self-reflections to `lessons_learned.json`.
