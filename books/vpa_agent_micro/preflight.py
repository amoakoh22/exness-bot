"""
Startup preflight self-test.

Runs before the agent enters its trading loop and proves the things the loop
silently assumes. A latent NameError in trade_evaluator (load_dotenv called but
never imported) killed the self-evolution loop for an unknown length of time
because nothing ever imported that module at startup — this catches that class
of bug immediately, loudly, and on every boot.

Checks are classified:
  * critical=True  -> the agent cannot trade correctly; surfaced as CRITICAL
  * critical=False -> degraded capability (e.g. audio device missing)

Results are written into the shared health state so the dashboard shows them.
"""
import os
import importlib

import agent_health

# Modules the trading loop depends on. Importing each one executes its
# module-level code, surfacing import-time bugs (NameError, missing deps).
AGENT_MODULES = [
    ("ai_client", True),
    ("vpa_brain", True),
    ("trade_executor", True),
    ("trade_evaluator", True),
    ("performance_logger", True),
    ("data_loader", True),
    ("news_agent", False),
    ("news_stream_bridge", False),
    ("news_audio_bridge", False),
    ("world_monitor_bridge", False),
    ("order_monitor", False),
]

REQUIRED_ENV = [
    ("GOOGLE_API_KEY", False),      # vision lane (free); router can fail over
    ("OPENROUTER_API_KEY", False),  # text lane (free); router can fail over
]


def _check(name, fn, critical):
    try:
        ok, detail = fn()
    except Exception as e:
        ok, detail = False, f"{type(e).__name__}: {e}"
    return {"name": name, "ok": bool(ok), "detail": str(detail)[:300], "critical": critical}


def _check_module(mod):
    importlib.import_module(mod)
    return True, "import ok"


def _check_env():
    missing = [k for k, _ in REQUIRED_ENV if not os.getenv(k)]
    if not missing:
        return True, "all AI lane keys present"
    # Not fatal on its own — the router fails over — but worth surfacing.
    return False, f"missing: {', '.join(missing)}"


def _check_aws():
    try:
        import boto3
        sess = boto3.Session()
        creds = sess.get_credentials()
        if creds is None:
            return False, "no AWS credentials resolved (Bedrock reserve unavailable)"
        return True, f"credentials resolved (region {os.getenv('AWS_BEDROCK_REGION', 'us-east-1')})"
    except Exception as e:
        return False, f"boto3 unavailable: {e}"


def _check_mt5():
    import MetaTrader5 as mt5
    if not mt5.initialize():
        return False, f"MT5 initialize failed: {mt5.last_error()}"
    try:
        from multi_account_executor import is_multi_account_enabled, load_multi_account_config
        if is_multi_account_enabled():
            cfg = load_multi_account_config()
            n_acc = len(cfg.get("accounts", []))
            acc = mt5.account_info()
            active = acc.login if acc else 'None'
            return True, f"connected (Multi-Account Mode: {n_acc} accounts ready, active: {active})"
    except Exception:
        pass

    acc = mt5.account_info()
    if acc is None:
        return False, "MT5 connected but no account info (not logged in?)"
    return True, f"connected (balance {acc.balance})"


def _check_db():
    from performance_logger import get_db_connection
    conn = get_db_connection()
    conn.execute("SELECT 1")
    conn.close()
    return True, "sqlite reachable"


def _check_charts():
    from data_loader import load_all_charts
    charts = load_all_charts()
    n = len(charts) if charts else 0
    if n < 4:
        return False, f"only {n}/4 chart images available"
    return True, "4/4 chart images present"


def run_preflight(verbose=True):
    """Run all checks, persist to health state, return (ok, results)."""
    results = []

    for mod, critical in AGENT_MODULES:
        results.append(_check(f"import:{mod}", lambda m=mod: _check_module(m), critical))

    results.append(_check("env:ai_keys", _check_env, False))
    results.append(_check("aws:bedrock_credentials", _check_aws, False))
    results.append(_check("mt5:connection", _check_mt5, True))
    results.append(_check("db:sqlite", _check_db, True))
    results.append(_check("charts:screenshots", _check_charts, False))

    critical_failures = [r for r in results if r["critical"] and not r["ok"]]
    degraded = [r for r in results if not r["critical"] and not r["ok"]]

    if verbose:
        print("\n=== PREFLIGHT SELF-TEST ===")
        for r in results:
            mark = "OK  " if r["ok"] else ("FAIL" if r["critical"] else "WARN")
            print(f"  [{mark}] {r['name']}: {r['detail']}")
        print(f"  -> {len(results) - len(critical_failures) - len(degraded)}/{len(results)} passed, "
              f"{len(critical_failures)} critical, {len(degraded)} degraded\n")

    agent_health.record_preflight(results)

    if critical_failures:
        names = ", ".join(r["name"] for r in critical_failures)
        agent_health.record_action("preflight_critical_failure", names)
    elif degraded:
        agent_health.record_action("preflight_degraded", ", ".join(r["name"] for r in degraded))

    return (len(critical_failures) == 0), results


if __name__ == "__main__":
    ok, _ = run_preflight()
    raise SystemExit(0 if ok else 1)
