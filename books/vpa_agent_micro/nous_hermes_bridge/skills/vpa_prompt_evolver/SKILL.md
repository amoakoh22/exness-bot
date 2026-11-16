---
name: vpa_prompt_evolver
description: Executes GEPA (Genetic Evolutionary Prompt Optimization Algorithm) and DSPy declarative LM program optimization over historical MetaTrader 5 market data and Poe memory ledgers.
---

# VPA Prompt Evolver (GEPA & DSPy Engine)

The **VPA Prompt Evolver** executes genetic prompt evolution loops to iteratively improve the agent's decision prompt instructions, VPA volume-spread disharmony rules, and ATR risk parameters.

## Core Mandate & Functions
1. **Genetic Population Generation**: Maintains candidate prompt variations with varying ATR multipliers, confidence thresholds, and VCP rules.
2. **Historical Backtest Fitness Evaluation**: Evaluates prompt candidates over historical MT5 candle datasets using a multi-objective fitness function combining Profit Factor, Win Rate %, and Poe Calibration Error.
3. **Genetic Crossover & Mutation**: Generates offspring prompts using Bedrock LLM instruction mutations.
4. **Automated Parameter Deployment**: Deploys winning prompt parameters to `agent_parameters.json` and `dynamic_rules.json`.
