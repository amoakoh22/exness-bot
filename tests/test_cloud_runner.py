"""Offline unit tests for boom_cloud_runner.py (MetaApi cloud execution)."""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import boom_cloud_runner as runner
import security_utils


class FakeMetaApiClient(runner.MetaApiClient):
    """In-memory MetaApiClient stub for deterministic offline tests."""

    def __init__(self, *, account_info=None, positions=None, deals=None, symbols=None, prices=None, trade_responses=None):
        super().__init__(token="test-token-1234", account_id="acct-uuid-9999", region="london")
        self._account_info = account_info or {"login": 4937, "balance": 30.0, "equity": 30.0, "freeMargin": 28.0}
        self._positions = list(positions or [])
        self._deals = list(deals or [])
        self._symbols = set(symbols if symbols is not None else {"EURUSDm", "GBPUSDm", "XAUUSDm"})
        self._prices = dict(prices or {"EURUSDm": (1.10000, 1.10010)})
        self._trade_responses = list(trade_responses or [])
        self.trade_calls = []

    def account_information(self, refresh=True):
        return dict(self._account_info)

    def positions(self, refresh=True):
        return list(self._positions)

    def history_deals(self, start_dt, end_dt):
        return list(self._deals)

    def symbols(self):
        return set(self._symbols)

    def current_price(self, broker_sym):
        return self._prices.get(broker_sym, (None, None))

    def market_order(self, broker_sym, side, volume, sl, tp, comment):
        self.trade_calls.append(
            {"kind": "order", "symbol": broker_sym, "side": side, "volume": volume, "sl": sl, "tp": tp, "comment": comment}
        )
        res = self._trade_responses.pop(0) if self._trade_responses else {"numericCode": 10009, "stringCode": "TRADE_RETCODE_DONE", "positionId": "77771234"}
        if runner.trade_succeeded(res):
            self._positions.append(
                {
                    "id": str(res.get("positionId", "77771234")),
                    "symbol": broker_sym,
                    "type": "POSITION_TYPE_BUY" if side == "BUY" else "POSITION_TYPE_SELL",
                    "openPrice": res.get("fillPrice", self._prices[broker_sym][1] if side == "BUY" else self._prices[broker_sym][0]),
                    "stopLoss": sl,
                    "takeProfit": tp,
                    "volume": volume,
                }
            )
        return res

    def modify_position(self, position_id, sl, tp):
        self.trade_calls.append({"kind": "modify", "positionId": str(position_id), "sl": sl, "tp": tp})
        return {"numericCode": 10009, "stringCode": "TRADE_RETCODE_DONE", "positionId": str(position_id)}


class CloudRunnerTests(unittest.TestCase):
    def test_metaapi_secrets_masked_and_stripped(self):
        fake_token = "dummy-metaapi-token-value"
        fake_acct = "00000000-0000-0000-0000-000000000000"
        with mock.patch.dict(
            os.environ,
            {
                "METAAPI_TOKEN": fake_token,
                "METAAPI_ACCOUNT_ID": fake_acct,
            },
        ):
            cleaned = security_utils.mask_text(f"Error with {fake_token} on account {fake_acct}")
            self.assertNotIn(fake_token, cleaned)
            self.assertNotIn(fake_acct, cleaned)
            env = security_utils.sanitized_env()
            self.assertNotIn("METAAPI_TOKEN", env)
            self.assertNotIn("METAAPI_ACCOUNT_ID", env)

    def test_resolve_broker_symbol_prefers_exness_m_suffix(self):
        client = FakeMetaApiClient(symbols={"EURUSDm", "USDJPY"})
        self.assertEqual(client.resolve_broker_symbol("EURUSD"), "EURUSDm")
        self.assertEqual(client.resolve_broker_symbol("USDJPY"), "USDJPY")
        self.assertIsNone(client.resolve_broker_symbol("AUDUSD"))

    def test_execute_take_places_order_and_applies_stopfix_modify(self):
        with tempfile.TemporaryDirectory() as td:
            research_dir = Path(td)
            (research_dir / "open_reasons.json").write_text("{}", encoding="utf-8")
            client = FakeMetaApiClient(
                prices={"EURUSDm": (1.10000, 1.10010)},
                trade_responses=[
                    {
                        "numericCode": 10009,
                        "stringCode": "TRADE_RETCODE_DONE",
                        "positionId": "99887766",
                        "fillPrice": 1.10025,  # Slight slippage triggers STOPFIX modify
                    }
                ],
            )
            take = {
                "sym": "EURUSD",
                "sig": "BUY",
                "play": "trend_pullback",
                "px": 1.10005,
                "max_drift": 0.00030,
                "e20": 1.09900,
                "base_dist": 0.00100,
                "reward_dist": 0.00150,
                "atr": 0.00100,
                "score": 4.5,
                "reason": "test",
            }
            with mock.patch.object(runner, "RESEARCH", research_dir):
                ev = runner.execute_take(client, take, dry_run=False)

            self.assertIsNotNone(ev)
            self.assertTrue(ev.startswith("OPEN EURUSD BUY trend_pullback"))
            self.assertEqual(len(client.trade_calls), 2)
            self.assertEqual(client.trade_calls[0]["kind"], "order")
            self.assertEqual(client.trade_calls[0]["volume"], 0.01)
            self.assertEqual(client.trade_calls[1]["kind"], "modify")
            saved = json.loads((research_dir / "open_reasons.json").read_text(encoding="utf-8"))
            self.assertIn("99887766", saved)
            self.assertEqual(saved["99887766"]["lots"], 0.01)

    def test_execute_take_skips_over_two_dollar_risk(self):
        client = FakeMetaApiClient(prices={"EURUSDm": (1.10000, 1.10010)})
        take = {
            "sym": "EURUSD",
            "sig": "BUY",
            "play": "trend_pullback",
            "px": 1.10005,
            "max_drift": 0.00030,
            "e20": 1.09900,
            "base_dist": 0.00250,  # 25 pips = $2.50 > $2.00 cap
            "reward_dist": 0.00350,
            "atr": 0.00150,
            "score": 4.5,
        }
        ev = runner.execute_take(client, take, dry_run=False)
        self.assertIsNone(ev)
        self.assertEqual(client.trade_calls, [])

    def test_sync_journal_dry_run_detects_new_closed_position_and_skips_existing(self):
        with tempfile.TemporaryDirectory() as td:
            research_dir = Path(td)
            (research_dir / "trade_journal.jsonl").write_text(
                json.dumps({"sym": "GBPUSD", "side": "SELL", "open": 1.25, "pnl": 1.1, "note": "ticket 111111"}) + "\n",
                encoding="utf-8",
            )
            (research_dir / "open_reasons.json").write_text(
                json.dumps({"222222": {"play": "breakout", "orig_sl": 1.099, "orig_tp": 1.102}}),
                encoding="utf-8",
            )
            deals = [
                # Existing ticket 111111 -> should be skipped
                {"positionId": "111111", "entryType": "DEAL_ENTRY_IN", "type": "DEAL_TYPE_SELL", "symbol": "GBPUSDm", "price": 1.25, "profit": 0, "swap": 0, "commission": 0, "time": "2026-12-03T10:00:00.000Z"},
                {"positionId": "111111", "entryType": "DEAL_ENTRY_OUT", "type": "DEAL_TYPE_BUY", "symbol": "GBPUSDm", "price": 1.2489, "profit": 1.1, "swap": 0, "commission": 0, "time": "2026-12-03T11:00:00.000Z"},
                # New ticket 222222 -> should be reported
                {"positionId": "222222", "entryType": "DEAL_ENTRY_IN", "type": "DEAL_TYPE_BUY", "symbol": "EURUSDm", "price": 1.1000, "profit": 0, "swap": 0, "commission": -0.05, "time": "2026-12-04T08:00:00.000Z"},
                {"positionId": "222222", "entryType": "DEAL_ENTRY_OUT", "type": "DEAL_TYPE_SELL", "symbol": "EURUSDm", "price": 1.1015, "profit": 1.50, "swap": -0.02, "commission": -0.05, "time": "2026-12-04T09:00:00.000Z"},
            ]
            client = FakeMetaApiClient(deals=deals)
            with mock.patch.object(runner, "RESEARCH", research_dir):
                msgs = runner.sync_journal(client, dry_run=True)

            self.assertEqual(len(msgs), 1)
            self.assertIn("EURUSD BUY breakout", msgs[0])
            self.assertIn("pnl=+1.38", msgs[0])

    def test_market_hours_schedule(self):
        # Mon 10:10 UTC -> open
        self.assertTrue(runner.in_fx_market_hours(dt.datetime(2026, 12, 7, 10, 10, tzinfo=dt.timezone.utc)))
        # Fri 21:10 UTC -> open
        self.assertTrue(runner.in_fx_market_hours(dt.datetime(2026, 12, 4, 21, 10, tzinfo=dt.timezone.utc)))
        # Fri 22:10 UTC -> closed
        self.assertFalse(runner.in_fx_market_hours(dt.datetime(2026, 12, 4, 22, 10, tzinfo=dt.timezone.utc)))
        # Sat 12:00 UTC -> closed
        self.assertFalse(runner.in_fx_market_hours(dt.datetime(2026, 12, 5, 12, 0, tzinfo=dt.timezone.utc)))
        # Sun 21:10 UTC -> open
        self.assertTrue(runner.in_fx_market_hours(dt.datetime(2026, 12, 6, 21, 10, tzinfo=dt.timezone.utc)))


if __name__ == "__main__":
    unittest.main()
