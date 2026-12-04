"""Offline security & hardening regression tests for Exness Bot (Boom)."""
import os
import re
import sys
import tempfile
import unittest
import urllib.error
from contextlib import nullcontext
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import dashboard_build
import place_levels
import scan_multi


class SecurityHardeningTests(unittest.TestCase):
    def test_dashboard_scrub_redacts_sensitive_fields(self):
        with mock.patch.dict(os.environ, {"EXNESS_MT5_LOGIN": "987654321"}):
            sample = (
                "HUMAN_NEEDED: wrong account #987654321 login=987654321\n"
                "OPEN EURUSD BUY ticket=154379763 bal=$29.08 eq=$29.53\n"
                "Balance: $29.08 | Equity: $29.53\n"
                "Reconcile: prev=$29.00 + pnl=+0.08\n"
                "NTFY failed: https://ntfy.sh/my-secret-topic\n"
                "HC failed: https://hc-ping.com/11111111-2222-3333-4444-555555555555\n"
                r"Path: C:\Users\KOJO\.agents-secrets\exness_vault.clixml" + "\n"
                "password=supersecretvalue token=abc123xyz"
            )
            cleaned = dashboard_build.scrub(sample, show_balance=False)
            self.assertNotIn("987654321", cleaned)
            self.assertIn("…4321", cleaned)
            self.assertNotIn("154379763", cleaned)
            self.assertIn("ticket=…", cleaned)
            self.assertNotIn("Balance:", cleaned)
            self.assertNotIn("Reconcile:", cleaned)
            self.assertNotIn("$29.08", cleaned)
            self.assertNotIn("$29.53", cleaned)
            self.assertNotIn("my-secret-topic", cleaned)
            self.assertNotIn("11111111-2222-3333-4444-555555555555", cleaned)
            self.assertNotIn("KOJO", cleaned)
            self.assertNotIn("supersecretvalue", cleaned)
            self.assertNotIn("abc123xyz", cleaned)

    def test_dashboard_html_has_strict_csp_and_no_referrer(self):
        html = (ROOT / "dashboard" / "index.html").read_text(encoding="utf-8")
        self.assertIn('http-equiv="Content-Security-Policy"', html)
        self.assertIn("default-src 'self'", html)
        self.assertIn("script-src 'self'", html)
        self.assertNotIn("unsafe-inline", html)
        self.assertNotIn("unsafe-eval", html)
        self.assertIn('name="referrer" content="no-referrer"', html)

    def test_dashboard_js_has_no_dom_xss_sinks(self):
        js = (ROOT / "dashboard" / "app.js").read_text(encoding="utf-8")
        for sink in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            self.assertNotIn(sink, js)

    def test_gitignore_covers_secret_artifacts(self):
        gi = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
        for expected in (".env", "*.clixml", "accounts_config.json", "ntfy_topic.txt", "secret/", "secrets/"):
            self.assertIn(expected, gi)

    def test_env_example_has_no_real_login(self):
        env_ex = (ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertFalse(re.search(r"^EXNESS_MT5_LOGIN=\d{6,}$", env_ex, flags=re.MULTILINE))

    def test_place_levels_rejects_bad_quotes_and_high_spread(self):
        scan_multi._USDJPY_RATE = 150.0
        cand = scan_multi.mk(
            "EURUSD", "trend_pullback", "BUY", 1.1000, 1.0990, 1.1020, 50, 0.0010, "t", e20=1.0995
        )
        out, why = place_levels.levels(cand, float("nan"), 1.1001)
        self.assertIsNone(out)
        self.assertTrue(why)

        _, why_spread = place_levels.levels(cand, 1.1000, 1.1005)  # 5 pips > 3 pip cap
        self.assertTrue(any("spread" in w for w in why_spread))

    def test_notify_redacts_topic_on_error(self):
        # Verify urllib error redaction logic without touching MT5 or live logs
        with tempfile.TemporaryDirectory() as td:
            logs_dir = Path(td)
            mt5_patch = (
                mock.patch.dict(sys.modules, {"MetaTrader5": mock.MagicMock()})
                if "MetaTrader5" not in sys.modules
                else nullcontext()
            )
            with mt5_patch:
                import boom_runner

                orig_logs = boom_runner.LOGS
                try:
                    boom_runner.LOGS = logs_dir
                    with mock.patch.dict(os.environ, {"NTFY_TOPIC": "top_secret_channel_99"}):
                        with mock.patch(
                            "urllib.request.urlopen",
                            side_effect=urllib.error.URLError("failed https://ntfy.sh/top_secret_channel_99"),
                        ):
                            boom_runner.notify("Test", "Hello")
                    log_txt = (logs_dir / "boom_runner.log").read_text(encoding="utf-8")
                    self.assertNotIn("top_secret_channel_99", log_txt)
                    self.assertIn("[REDACTED]", log_txt)
                finally:
                    boom_runner.LOGS = orig_logs


if __name__ == "__main__":
    unittest.main(verbosity=2)
