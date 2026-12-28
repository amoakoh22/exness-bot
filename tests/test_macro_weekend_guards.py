#!/usr/bin/env python3
"""Unit tests for the Dec 28 2026 1D macro trend gate, Friday cutoff, and pre-weekend flatten."""
from __future__ import annotations

import ast
import datetime as dt
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_decide_macro_fn():
    """Extract check_macro_and_weekend and its constants from decide.py without executing live scans."""
    src = (ROOT / "decide.py").read_text(encoding="utf-8")
    tree = ast.parse(src, filename="decide.py")
    ns: dict = {}
    keep_names = {"FRIDAY_CUTOFF_HOUR", "D1_FILTER_PLAYS", "check_macro_and_weekend"}
    nodes = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id in keep_names:
                    nodes.append(node)
        elif isinstance(node, ast.FunctionDef) and node.name in keep_names:
            nodes.append(node)
    mod = ast.Module(body=nodes, type_ignores=[])
    exec(compile(mod, "decide.py", "exec"), ns)  # nosec B102 - parses own repo source AST
    return ns["check_macro_and_weekend"]


def _load_boom_runner_with_fake_mt5():
    """Import boom_runner with a lightweight fake MetaTrader5 module for Linux unit tests."""
    fake_mt5 = types.SimpleNamespace(
        POSITION_TYPE_BUY=0,
        POSITION_TYPE_SELL=1,
        ORDER_TYPE_BUY=0,
        ORDER_TYPE_SELL=1,
        TRADE_ACTION_DEAL=1,
        ORDER_TIME_GTC=0,
        ORDER_FILLING_FOK=0,
        ORDER_FILLING_IOC=1,
        ORDER_FILLING_RETURN=2,
        TRADE_RETCODE_DONE=10009,
        _orders=[],
    )
    fake_mt5.symbol_select = lambda sym, flag: True
    fake_mt5.symbol_info_tick = lambda sym: types.SimpleNamespace(bid=1.0700, ask=1.0702)
    fake_mt5.symbol_info = lambda sym: types.SimpleNamespace(filling_mode=2)

    def _send(req):
        fake_mt5._orders.append(req)
        return types.SimpleNamespace(retcode=10009, price=req["price"], comment="done")

    fake_mt5.order_send = _send
    prev = sys.modules.get("MetaTrader5")
    sys.modules["MetaTrader5"] = fake_mt5
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        import importlib
        import boom_runner
        importlib.reload(boom_runner)
        return boom_runner, fake_mt5
    finally:
        if prev is None:
            sys.modules.pop("MetaTrader5", None)
        else:
            sys.modules["MetaTrader5"] = prev


class MacroAndWeekendGuardTests(unittest.TestCase):
    def setUp(self):
        self.check = _load_decide_macro_fn()
        self.mon = dt.datetime(2026, 12, 28, 10, 0, tzinfo=dt.timezone.utc)
        self.fri_am = dt.datetime(2026, 12, 25, 10, 0, tzinfo=dt.timezone.utc)
        self.fri_pm = dt.datetime(2026, 12, 25, 14, 0, tzinfo=dt.timezone.utc)

    def test_blocks_counter_d1_buy_and_allows_aligned_sell(self):
        buy_ct = {"play": "breakout", "sig": "BUY", "d1_trend": "DOWN", "d1_ema_trend": "DOWN"}
        sell_ok = {"play": "breakout", "sig": "SELL", "d1_trend": "DOWN", "d1_ema_trend": "DOWN"}
        self.assertTrue(any("counter-1D macro" in b for b in self.check(buy_ct, self.mon)))
        self.assertEqual(self.check(sell_ok, self.mon), [])

    def test_trend_pullback_requires_both_d1_close_and_ema20_50(self):
        mismatch = {"play": "trend_pullback", "sig": "BUY", "d1_trend": "UP", "d1_ema_trend": "DOWN"}
        aligned = {"play": "trend_pullback", "sig": "BUY", "d1_trend": "UP", "d1_ema_trend": "UP"}
        self.assertTrue(any("EMA20/50" in b for b in self.check(mismatch, self.mon)))
        self.assertEqual(self.check(aligned, self.mon), [])

    def test_renko_fakeflip_exempt_from_d1_filter(self):
        renko = {"play": "renko_fakeflip", "sig": "BUY", "d1_trend": "DOWN", "d1_ema_trend": "DOWN"}
        self.assertEqual(self.check(renko, self.mon), [])

    def test_friday_afternoon_cutoff_blocks_entries(self):
        cand = {"play": "breakout", "sig": "SELL", "d1_trend": "DOWN", "d1_ema_trend": "DOWN"}
        self.assertEqual(self.check(cand, self.fri_am), [])
        self.assertTrue(any("friday gap guard" in b for b in self.check(cand, self.fri_pm)))

    def test_pre_weekend_flatten_only_triggers_friday_20z_and_closes(self):
        prev_br = sys.modules.pop("boom_runner", None)
        try:
            br, fake_mt5 = _load_boom_runner_with_fake_mt5()
            pos = types.SimpleNamespace(symbol="AUDUSDm", ticket=123456, type=0, volume=0.01, profit=0.45)

            # Not triggered on Monday or Friday 19:00 UTC
            self.assertEqual(br.close_open_positions_before_weekend(self.mon, [pos], False), ([], False))
            fri_19 = dt.datetime(2026, 12, 25, 19, 30, tzinfo=dt.timezone.utc)
            self.assertEqual(br.close_open_positions_before_weekend(fri_19, [pos], False), ([], False))

            # Triggered on Friday 20:15 UTC
            fri_20 = dt.datetime(2026, 12, 25, 20, 15, tzinfo=dt.timezone.utc)
            msgs, triggered = br.close_open_positions_before_weekend(fri_20, [pos], False)
            self.assertTrue(triggered)
            self.assertEqual(len(msgs), 1)
            self.assertTrue(msgs[0].startswith("FLATTEN_WEEKEND AUDUSD BUY"))
            self.assertEqual(len(fake_mt5._orders), 1)
            self.assertEqual(fake_mt5._orders[0]["position"], 123456)
            self.assertEqual(fake_mt5._orders[0]["type"], fake_mt5.ORDER_TYPE_SELL)
        finally:
            if prev_br is None:
                sys.modules.pop("boom_runner", None)
            else:
                sys.modules["boom_runner"] = prev_br


if __name__ == "__main__":
    unittest.main()
