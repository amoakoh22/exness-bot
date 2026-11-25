# VPA AGENT SYSTEM CONTEXT (CONTEXT.MD)
Last Updated: 2026-07-28T17:16:00Z
Handover Trigger: `/close-day`

## 1. EXECUTIVE SUMMARY & REPOSITORY STATE
- **Repository Path**: `C:\Users\nexus\Downloads\VPA\VPA_Agent`
- **Active Git Branch**: `main`
- **Latest Commit**: `579fd68` (`feat(guardrails): add SOTA pre-trade guardrail pipeline and memory deduplication engine`)
- **Database Metrics**: 21 recorded closed trades in SQLite `trades.db`, active GEPA evolutionary optimization parameters (`gen2_mut_385`).
- **SOTA Architecture**: Active 3-Layer Pre-Trade Guardrail Pipeline (`PreTradeGuardrailPipeline`) and Jaccard-deduplicated dynamic memory.

---

## 2. ARCHITECTURE OVERVIEW

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                 THE AI MANAGEMENT COMMITTEE & MULTI-MODEL ROUTER            │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│               ┌──────────────────────────────────────────────┐              │
│               │     THE AI MANAGEMENT COMMITTEE ORCHESTRATOR │              │
│               │             (nous_hermes_bridge)             │              │
│               └──────────────────────┬───────────────────────┘              │
│                                      │                                      │
│         ┌────────────────────────────┼────────────────────────────┐         │
│         ▼                            ▼                            ▼         │
│┌─────────────────┐         ┌───────────────────┐        ┌──────────────────┐│
││ MACRO SENTINEL  │         │  VPA SPECIALIST   │        │ ORDER EXECUTOR   ││
││ (Bloomberg TV)  │         │ (M30/H1/H4 VCP)   │        │ (MT5 & Trailing) ││
│└────────┬────────┘         └─────────┬─────────┘        └────────┬─────────┘│
│         │                            │                           │          │
│         └────────────────────────────┼───────────────────────────┘          │
│                                      ▼                                      │
│               ┌──────────────────────────────────────────────┐              │
│               │       SOTA PRE-TRADE GUARDRAIL PIPELINE      │              │
│               │   (Gate 1: MultiBar | Gate 2: Macro | Gate 3)│              │
│               └──────────────────────┬───────────────────────┘              │
│                                      │                                      │
│               ┌──────────────────────┴───────────────────────┐              │
│               │    MULTI-MODEL PARALLEL DIVISION OF LABOR    │              │
│               │             (ai_client.py Router)            │              │
│               └──────────────────────┬───────────────────────┘              │
│                                      │                                      │
│  ┌───────────────┬───────────────┬───┴───────────┬──────────────┬──────────┐│
│  ▼               ▼               ▼               ▼              ▼          ▼│
│┌───────────┐ ┌───────────┐ ┌───────────┐ ┌─────────────┐ ┌──────────┐ ┌────┐│
││  GEMINI   │ │   GROQ    │ │ SAMBANOVA │ │  CEREBRAS   │ │ MISTRAL  │ │BED-││
││2.5 Flash  │ │ Llama 3.3 │ │ Meta-Llama│ │ Wafer 120B  │ │  Medium  │ │ROCK││
││(Vision OCR│ │(Core VPA) │ │(Text Synth│ │(Ultra-Fast) │ │(TradeEval│ │(Res││
│└───────────┘ └───────────┘ └───────────┘ └─────────────┘ └──────────┘ └────┘│
└─────────────────────────────────────────────────────────────────────────────┘
```

### Core Subsystems:
1. **SOTA Pre-Trade Guardrail Pipeline (`pretrade_guardrails.py`)**:
   - 🛡️ **`Gate 1 (MultiBarVolumeGate)`**: Verifies 2nd-bar VPA volume confirmation for rejection/breakout setups, preventing single-candle wick trap entries.
   - 🌐 **`Gate 2 (MacroAlignmentGate)`**: Enforces GIRI Safe-Haven protection (blocking Gold `SELL` orders when GIRI $\ge 0.8$) and checks DXY trend alignment.
   - 📐 **`Gate 3 (ATRSafetyBandGate)`**: Enforces $1.2\text{--}5.5\times\text{ATR}$ Stop Loss boundaries and minimum $1.0:1$ Risk-to-Reward ratio.
2. **Dynamic Rule Deduplication Engine (`trade_evaluator.py` & `dynamic_rules.json`)**:
   - Deduplicated `dynamic_rules.json` down to 6 sharp rules.
   - Jaccard similarity string clustering prevents duplicate rule generation during self-evolution cycles (capped at 8 max).
3. **Double-Click Windows Launchers (`start_agent.bat`, `start_all.bat`, `stop_agent.bat`)**:
   - Allows launch directly from Windows File Explorer bypassing execution policy restrictions (`-ExecutionPolicy Bypass`).
4. **Multi-Model Parallel Division of Labor (`ai_client.py`)**:
   - ⚡ **`core_vpa`** ──► **Groq** (`groq/llama-3.3-70b-versatile`)
   - 🧠 **`trade_eval`** ──► **Mistral AI** (`mistral/mistral-medium-2505`)
   - 💬 **`text_only`** ──► **SambaNova** (`sambanova/Meta-Llama-3.3-70B-Instruct`)
   - 📸 **`vision_ocr` / `vision_extract`** ──► **Gemini** (`models/gemini-2.5-flash`)
   - 🛡️ **`paid_reserve`** ──► **AWS Bedrock** (`us.amazon.nova-micro-v1:0` & `us.anthropic.claude-haiku-4-5-20251001-v1:0`)
5. **Smart Trailing Stop Manager (`trailing_manager.py`)**:
   - 7 trailing modes (Risk/Reward, ATR, Fixed Step, Swing H/L, MA, Parabolic SAR, Fibonacci) in `order_monitor.py`.

---

## 3. BRANCH MATRIX
- `main`: **Active Working & Production Branch**.
