"""Offline security, encryption, and masking regression tests for Exness Bot (Boom)."""
import json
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
import security_utils


class SecurityHardeningTests(unittest.TestCase):
    def test_mask_text_always_redacts_sensitive_fields(self):
        with mock.patch.dict(
            os.environ,
            {
                "EXNESS_MT5_LOGIN": "987654321",
                "EXNESS_MT5_PASSWORD": "MySecretPassword!42",
                "NTFY_TOPIC": "my-secret-topic",
                "HC_PING_URL": "https://hc-ping.com/11111111-2222-3333-4444-555555555555",
            },
        ):
            sample = (
                "HUMAN_NEEDED: wrong account #987654321 login=987654321 wrong_account=987654321\n"
                "OPEN EURUSD BUY ticket=154379763 deal=88887777 pos=66665555 bal=$29.08 eq=$29.53\n"
                "Balance: $29.08 | Equity: $29.53\n"
                "Reconcile: prev=$29.00 + pnl=+0.08\n"
                "NTFY failed: https://ntfy.sh/my-secret-topic\n"
                "HC failed: https://hc-ping.com/11111111-2222-3333-4444-555555555555\n"
                r"Path: C:\Users\KOJO\.agents-secrets\exness_vault.clixml" + "\n"
                "password=MySecretPassword!42\n"
                "standalone key ghp_1234567890abcdefghij1234567890"
            )
            cleaned = security_utils.mask_text(sample, mask_balance=True)
            for leaked in (
                "987654321",
                "154379763",
                "88887777",
                "66665555",
                "MySecretPassword!42",
                "my-secret-topic",
                "11111111-2222-3333-4444-555555555555",
                "KOJO",
                "ghp_1234567890abcdefghij1234567890",
                "Balance:",
                "Reconcile:",
                "$29.08",
                "$29.53",
            ):
                self.assertNotIn(leaked, cleaned)
            self.assertIn("…4321", cleaned)
            self.assertIn("ticket=…", cleaned)
            self.assertIn("[REDACTED_KEY]", cleaned)
            self.assertIn("password=[REDACTED]", cleaned)

    def test_dashboard_scrub_delegates_masking(self):
        with mock.patch.dict(os.environ, {"EXNESS_MT5_LOGIN": "987654321"}):
            out = dashboard_build.scrub("HUMAN_NEEDED #987654321 ticket=12345678 bal=$10.00", show_balance=False)
            self.assertNotIn("987654321", out)
            self.assertNotIn("12345678", out)
            self.assertNotIn("$10.00", out)

    def test_encrypted_snapshot_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            snap_file = Path(td) / "dashboard_snapshot.json"
            payload = {"balance": 42.5, "equity": 42.1, "margin_free": 40.0, "positions": []}
            security_utils.write_encrypted_json(snap_file, payload)
            raw_txt = snap_file.read_text(encoding="utf-8")
            if os.name == "nt":
                doc = json.loads(raw_txt)
                self.assertIn("dpapi_v1", doc)
                self.assertNotIn("42.5", raw_txt)
            self.assertEqual(security_utils.read_encrypted_json(snap_file, None), payload)

    def test_sanitized_env_strips_live_secrets(self):
        fake = {
            "PATH": "/usr/bin",
            "EXNESS_MT5_PASSWORD": "pw",
            "EXNESS_MT5_LOGIN": "123456",
            "NTFY_TOPIC": "topic",
            "HC_PING_URL": "https://hc-ping.com/abc",
        }
        cleaned = security_utils.sanitized_env(fake)
        self.assertEqual(cleaned, {"PATH": "/usr/bin"})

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

    def test_no_hardcoded_real_login_in_scripts_or_env_example(self):
        env_ex = (ROOT / ".env.example").read_text(encoding="utf-8")
        self.assertFalse(re.search(r"^EXNESS_MT5_LOGIN=\d{6,}$", env_ex, flags=re.MULTILINE))
        for rel in ("boom_runner.py", "mt5_check.py", "dashboard_build.py", "vault_set.ps1"):
            txt = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("223914937", txt)

    def test_ps_runners_load_dpapi_vault(self):
        run_ps1 = (ROOT / "run_boom.ps1").read_text(encoding="utf-8")
        wd_ps1 = (ROOT / "watchdog.ps1").read_text(encoding="utf-8")
        self.assertIn("vault_load.ps1", run_ps1)
        self.assertIn("vault_load.ps1", wd_ps1)
        self.assertIn("-SkipPassword", wd_ps1)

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

    def test_notify_and_attach_mt5_security(self):
        with tempfile.TemporaryDirectory() as td:
            logs_dir = Path(td)
            mt5_mock = mock.MagicMock()
            mt5_mock.initialize.return_value = False
            mt5_mock.last_error.return_value = (-6, "auth failed")
            mt5_patch = (
                mock.patch.dict(sys.modules, {"MetaTrader5": mt5_mock})
                if "MetaTrader5" not in sys.modules
                else nullcontext()
            )
            with mt5_patch:
                import boom_runner

                orig_logs = boom_runner.LOGS
                try:
                    boom_runner.LOGS = logs_dir
                    with mock.patch.dict(
                        os.environ,
                        {
                            "NTFY_TOPIC": "top_secret_channel_99",
                            "EXNESS_MT5_PASSWORD": "ephemeral-secret-pw",
                            "EXNESS_MT5_LOGIN": "987654321",
                        },
                    ):
                        with mock.patch(
                            "urllib.request.urlopen",
                            side_effect=urllib.error.URLError("failed https://ntfy.sh/top_secret_channel_99"),
                        ):
                            boom_runner.notify("Test", "Hello")

                        with mock.patch.object(boom_runner.mt5, "initialize", return_value=False):
                            with mock.patch.object(boom_runner.time, "sleep"):
                                self.assertFalse(boom_runner.attach_mt5())
                        self.assertNotIn("EXNESS_MT5_PASSWORD", os.environ)

                    log_txt = (logs_dir / "boom_runner.log").read_text(encoding="utf-8")
                    self.assertNotIn("top_secret_channel_99", log_txt)
                    self.assertNotIn("ephemeral-secret-pw", log_txt)
                    self.assertIn("[REDACTED", log_txt)
                finally:
                    boom_runner.LOGS = orig_logs


if __name__ == "__main__":
    unittest.main(verbosity=2)
