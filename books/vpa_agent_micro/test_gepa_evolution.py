"""
test_gepa_evolution.py
======================
Regression & CI/CD test runner for GEPA / DSPy Evolutionary Prompt Optimizer.
"""

import sys
import os
import json

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.append(BASE_DIR)

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

from dspy_gepa_optimizer import GEPAPromptOptimizer

def run_gepa_test():
    print("==========================================================")
    print("🧬 RUNNING GEPA / DSPY EVOLUTIONARY PROMPT OPTIMIZER TEST")
    print("==========================================================")

    optimizer = GEPAPromptOptimizer(symbol="XAUUSD")
    res = optimizer.run_evolution_cycle(generations=3)

    assert res["status"] == "SUCCESS", "GEPA Evolution cycle failed"
    assert res["generations_completed"] == 3, f"Expected 3 generations, got {res['generations_completed']}"
    assert res["best_candidate"] is not None, "Best candidate is None"
    assert res["best_fitness"] > 0, f"Expected positive fitness, got {res['best_fitness']}"

    print(f"✅ GEPA Test Passed!")
    print(f"   Winning Candidate ID: {res['best_candidate']['id']}")
    print(f"   Fitness Score: {res['best_fitness']}")
    print(f"   ATR SL Mult: {res['best_candidate']['atr_sl_mult']}x")
    print(f"   ATR TP Mult: {res['best_candidate']['atr_tp_mult']}x")
    print("==========================================================")

if __name__ == "__main__":
    run_gepa_test()
