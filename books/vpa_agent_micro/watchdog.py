"""
Self-healing watchdog / supervisor.

Runs as its own process so it survives whatever happens to the agent. It acts
on the *absence of success* — the signal that every silent failure in this
system shared — rather than trying to enumerate every possible fault:

  * agent process missing        -> start it
  * heartbeat stale (hung)       -> restart it
  * no successful cycle in N min -> restart it
  * N consecutive failed cycles  -> restart it

Safety rails (this supervises a live-money process):
  * Restart backoff — at most MAX_RESTARTS_PER_HOUR, then it stops acting and
    escalates to CRITICAL rather than thrashing a broken system.
  * Grace period after each restart so a booting agent isn't judged mid-cycle.
  * Never restarts while an order is in flight (trade_executor holds a lock).
  * Every action is written to the health action log and shown on the dashboard.

Run:  python watchdog.py
"""
import os
import sys
import time
import subprocess
import datetime

import agent_health

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PYTHON = sys.executable
ORDER_LOCK = os.path.join(BASE_DIR, "order_in_flight.lock")

CHECK_INTERVAL = int(os.getenv("WATCHDOG_INTERVAL_SECONDS", "60"))
GRACE_AFTER_RESTART = int(os.getenv("WATCHDOG_GRACE_SECONDS", "420"))
MAX_RESTARTS_PER_HOUR = int(os.getenv("WATCHDOG_MAX_RESTARTS_PER_HOUR", "4"))
# An order send should never take this long; ignore a stale lock beyond it.
ORDER_LOCK_MAX_AGE = 120

_restart_times = []


def log(msg):
    print(f"[WATCHDOG {datetime.datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def agent_pids():
    """PIDs of running main_agent.py processes (Windows, via CIM)."""
    try:
        creation = 0
        if os.name == "nt":
            creation = subprocess.CREATE_NO_WINDOW
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
             "Where-Object { $_.CommandLine -like '*main_agent.py*' } | "
             "Select-Object -ExpandProperty ProcessId"],
            capture_output=True, text=True, timeout=30,
            creationflags=creation
        )
        return [int(x) for x in out.stdout.split() if x.strip().isdigit()]
    except Exception as e:
        log(f"could not enumerate agent processes: {e}")
        return []


def order_in_flight():
    """True if trade_executor is mid order-send (do not restart now)."""
    try:
        if not os.path.exists(ORDER_LOCK):
            return False
        age = time.time() - os.path.getmtime(ORDER_LOCK)
        if age > ORDER_LOCK_MAX_AGE:
            return False  # stale lock, ignore
        return True
    except Exception:
        return False


def stop_agent():
    for pid in agent_pids():
        try:
            creation = 0
            if os.name == "nt":
                creation = subprocess.CREATE_NO_WINDOW
            subprocess.run(["powershell", "-NoProfile", "-Command",
                            f"Stop-Process -Id {pid} -Force"],
                           capture_output=True, timeout=30,
                           creationflags=creation)
            log(f"stopped agent pid {pid}")
        except Exception as e:
            log(f"failed to stop pid {pid}: {e}")


def start_agent():
    try:
        creation = 0
        if os.name == "nt":
            creation = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        subprocess.Popen(
            [PYTHON, "main_agent.py", "--daemon"],
            cwd=BASE_DIR,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creation,
        )
        log("started agent daemon")
        return True
    except Exception as e:
        log(f"failed to start agent: {e}")
        agent_health.record_action("restart_failed", str(e))
        return False


def restart_budget_available():
    """Rate-limit restarts so a hard-broken agent isn't thrashed forever."""
    cutoff = time.time() - 3600
    while _restart_times and _restart_times[0] < cutoff:
        _restart_times.pop(0)
    return len(_restart_times) < MAX_RESTARTS_PER_HOUR


def heal(reason, restart=True):
    if order_in_flight():
        log(f"deferring heal ({reason}) — order in flight")
        agent_health.record_action("heal_deferred", f"{reason} (order in flight)")
        return False

    if not restart_budget_available():
        log(f"restart budget exhausted; NOT restarting ({reason})")
        agent_health.record_action(
            "restart_budget_exhausted",
            f"{MAX_RESTARTS_PER_HOUR}/hour reached; manual intervention needed. Trigger: {reason}",
        )
        return False

    agent_health.record_action("auto_restart", reason)
    if restart:
        stop_agent()
        time.sleep(3)
    ok = start_agent()
    if ok:
        _restart_times.append(time.time())
    return ok


def evaluate_once():
    """One supervision pass. Returns a short status string."""
    # 0) Check if kill switch is active
    if agent_health.is_kill_switch_active():
        pids = agent_pids()
        if pids:
            log("🚨 Kill Switch is ACTIVE. Terminating running agent processes.")
            stop_agent()
        return "idle: kill switch active"

    health = agent_health.get_health()
    pids = agent_pids()

    # 1) Process missing entirely
    if not pids:
        heal("agent process not running")
        return "restarted: process missing"

    # Respect a grace window after the most recent restart.
    if _restart_times and (time.time() - _restart_times[-1]) < GRACE_AFTER_RESTART:
        return "grace period after restart"

    hb_age = health.get("heartbeat_age_seconds")
    succ_age = health.get("last_success_age_seconds")
    consecutive = health.get("cycles", {}).get("consecutive_failures", 0)

    # 2) Hung (alive but not beating)
    if hb_age is not None and hb_age > agent_health.STALE_HEARTBEAT_SECONDS:
        heal(f"heartbeat stale for {int(hb_age // 60)} min (agent hung)")
        return "restarted: hung"

    # 3) Alive and beating, but not producing analysis
    if succ_age is not None and succ_age > agent_health.STALE_SUCCESS_SECONDS:
        heal(f"no successful analysis for {int(succ_age // 60)} min")
        return "restarted: no successful cycles"

    # 4) Repeated failures
    if consecutive >= agent_health.MAX_CONSECUTIVE_FAILURES:
        heal(f"{consecutive} consecutive failed cycles")
        return "restarted: consecutive failures"

    return f"healthy ({health.get('status')})"


def main():
    log(f"supervising agent in {BASE_DIR}")
    log(f"interval={CHECK_INTERVAL}s grace={GRACE_AFTER_RESTART}s max_restarts/hr={MAX_RESTARTS_PER_HOUR}")
    agent_health.record_action("watchdog_started", f"pid {os.getpid()}")
    while True:
        try:
            log(evaluate_once())
        except Exception as e:
            log(f"supervision pass failed: {e}")
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    if "--once" in sys.argv:
        print(evaluate_once())
    else:
        main()
