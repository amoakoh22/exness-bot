#!/usr/bin/env python3
"""Unit tests for Bayesian EWME + Page-Hinkley Drift Quarantine (learn.py v2)."""
from __future__ import annotations

import datetime as dt
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import learn


class BayesianLearnTests(unittest.TestCase):
    def test_high_pf_winner_earns_positive_bonus_and_no_quarantine(self):
        trades = [
            {"ts": "2026-12-10T10:00:00Z", "pnl": 1.80, "result": "win"},
            {"ts": "2026-12-10T12:00:00Z", "pnl": -1.00, "result": "loss"},
            {"ts": "2026-12-10T14:00:00Z", "pnl": 2.10, "result": "win"},
            {"ts": "2026-12-10T16:00:00Z", "pnl": 1.60, "result": "win"},
            {"ts": "2026-12-10T18:00:00Z", "pnl": -1.10, "result": "loss"},
            {"ts": "2026-12-10T20:00:00Z", "pnl": 1.90, "result": "win"},
        ]
        b = learn.compute_bucket(trades)
        self.assertFalse(b["quarantined"])
        self.assertGreaterEqual(b["ew_pf"], 1.45)
        self.assertEqual(b["score_adj"], 1.0)

    def test_page_hinkley_quarantines_bleeding_playbook(self):
        trades = [
            {"ts": f"2026-12-11T0{i}:00:00Z", "pnl": -1.25, "result": "loss"}
            for i in range(1, 8)
        ]
        b = learn.compute_bucket(trades)
        self.assertTrue(b["quarantined"])
        self.assertLessEqual(b["score_adj"], -1.5)
        self.assertGreaterEqual(b["ph_drop"], learn.PH_LAMBDA)

    def test_quarantine_clears_after_strong_recovery(self):
        trades = [
            {"ts": f"2026-12-09T0{i}:00:00Z", "pnl": -1.25, "result": "loss"}
            for i in range(1, 8)
        ]
        # Followed by strong winning recovery
        trades += [
            {"ts": f"2026-12-11T1{i}:00:00Z", "pnl": 2.10, "result": "win"}
            for i in range(1, 7)
        ]
        b = learn.compute_bucket(trades)
        self.assertFalse(b["quarantined"])
        self.assertGreaterEqual(b["ew_pf"], 1.15)
        self.assertGreater(b["ew_avg"], 0.10)

    def test_vpa_patterns_pool_into_vpa_family(self):
        rows = [
            {"ts": "2026-12-11T10:00:00Z", "play": "vpa_upthrust", "sym": "EURUSD", "pnl": 2.16, "result": "win"},
            {"ts": "2026-12-11T12:00:00Z", "play": "vpa_shakeout", "sym": "AUDUSD", "pnl": 1.85, "result": "win"},
        ]
        out = learn.agg(rows, "play")
        self.assertIn("vpa", out)
        self.assertEqual(out["vpa"]["n"], 2)
        self.assertEqual(out["vpa"]["wins"], 2)


if __name__ == "__main__":
    unittest.main()
