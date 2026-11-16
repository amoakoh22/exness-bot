---
name: vpa_market_sentinel
description: Macro Sentinel Committee Member skill for Bloomberg TV OCR extraction, live audio speech transcription, and macro sentiment aggregation.
---

# VPA Market Sentinel Skill

This skill is executed by **Committee Member 1 (Macro Sentinel)** of The AI Management Committee.

## Purpose
Monitors rolling macro news feeds, Bloomberg TV OCR headlines, and live audio speech transcripts to compute consensus fundamental sentiment for Gold (XAUUSD) trading.

## Capabilities
- Extract OCR headlines from Bloomberg TV live video feeds.
- Transcribe audio speech segments using local speech recognition.
- Maintain rolling 15-minute fundamental sentiment digests (`AlternativeDataStateManager`).
- Compute hawkish/dovish scorecards to penalize or reinforce technical trade signals.
