"""
Agent Health & Self-Healing Core.

Every failure this system has suffered was *silent*: the agent kept running
while a stage quietly failed, and a human was the only detector. This module
makes health explicit and machine-readable so the watchdog (and the dashboard)
can act on it.

It records, to a shared JSON file readable by every process:

  * heartbeat        — proof the daemon is alive right now
  * cycle outcomes   — last success / failure, consecutive failure streak
  * stage outcomes   — ocr / vision / synthesis / execution, individually
  * lane health      — per-provider circuit breakers (open = route around it)
  * code fingerprint — detects a daemon running stale code after an edit
  * action log       — what self-healing actually did, and why

Design notes:
  * Pure stdlib, no imports from agent modules -> safe to import anywhere.
  * Atomic writes (temp + os.replace) so concurrent readers never see a
    half-written file.
  * Never raises into the caller: health tracking must not break trading.
"""
import os
import json
import glob
import hashlib
import datetime
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HEALTH_FILE = os.path.join(BASE_DIR, "health_state.json")

# --- Thresholds (env-overridable) ------------------------------------------
# Detection speed is bounded by *what* is being measured. The agent analyses
# once per M30 candle, so a healthy agent legitimately goes ~30 min between
# successes — "no success" therefore cannot be tightened below one candle
# without restart-looping a working system. Fast detection comes from the two
# signals that are independent of the candle cadence:
#
#   heartbeat   — written every ~10s while idle-polling  -> hang detected in 5 min
#   stuck cycle — a cycle started but never finished     -> stall detected in 15 min
#
# "No successful cycle" stays above one candle (45 min) purely as a backstop.
STALE_SUCCESS_SECONDS = int(os.getenv("HEALTH_STALE_SUCCESS_SECONDS", "2700"))
# Heartbeat is written each loop pass; missing it means hung or dead.
STALE_HEARTBEAT_SECONDS = int(os.getenv("HEALTH_STALE_HEARTBEAT_SECONDS", "300"))
# A cycle that started but never reached success/failure within this window is
# wedged (e.g. an AI call hanging). Independent of candle cadence, so it can be
# tight — this is what gives ~15-minute reaction to a broken analysis.
STUCK_CYCLE_SECONDS = int(os.getenv("HEALTH_STUCK_CYCLE_SECONDS", "900"))
# Consecutive failed cycles before the agent is considered CRITICAL.
MAX_CONSECUTIVE_FAILURES = int(os.getenv("HEALTH_MAX_CONSECUTIVE_FAILURES", "2"))
# Circuit breaker: consecutive bad results before a lane is routed around.
LANE_FAILURE_THRESHOLD = int(os.getenv("HEALTH_LANE_FAILURE_THRESHOLD", "3"))
LANE_COOLDOWN_SECONDS = int(os.getenv("HEALTH_LANE_COOLDOWN_SECONDS", "1800"))

MAX_ACTIONS = 40
STAGES = ("ocr", "vision", "synthesis", "execution", "evaluation")

_lock = threading.Lock()


def _now():
    return datetime.datetime.now().isoformat()


def _age(iso_ts):
    """Seconds since an ISO timestamp, or None."""
    if not iso_ts:
        return None
    try:
        return (datetime.datetime.now() - datetime.datetime.fromisoformat(iso_ts)).total_seconds()
    except Exception:
        return None


def _blank_state():
    return {
        "process": {},
        "heartbeat": None,
        "cycles": {
            "last_start": None,
            "last_success": None,
            "last_failure": None,
            "last_failure_reason": None,
            "consecutive_failures": 0,
            "total_success": 0,
            "total_failure": 0,
        },
        "stages": {},
        "lanes": {},
        "actions": [],
        "preflight": {},
    }


def _read():
    try:
        if os.path.exists(HEALTH_FILE):
            with open(HEALTH_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                base = _blank_state()
                base.update(data)
                return base
    except Exception:
        pass
    return _blank_state()


def _write(state):
    try:
        tmp = HEALTH_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
        os.replace(tmp, HEALTH_FILE)
    except Exception as e:
        print(f"[HEALTH] Could not persist health state: {e}")


def _mutate(fn):
    """Read-modify-write under a lock; never raises into the caller."""
    try:
        with _lock:
            state = _read()
            fn(state)
            _write(state)
    except Exception as e:
        print(f"[HEALTH] State update failed: {e}")


# ---------------------------------------------------------------------------
# Code fingerprint — catches a daemon still running pre-edit code
# ---------------------------------------------------------------------------
def code_fingerprint():
    """Hash of the agent's source files, so stale processes are detectable."""
    try:
        h = hashlib.sha256()
        for path in sorted(glob.glob(os.path.join(BASE_DIR, "*.py"))):
            st = os.stat(path)
            h.update(os.path.basename(path).encode())
            h.update(str(int(st.st_mtime)).encode())
            h.update(str(st.st_size).encode())
        return h.hexdigest()[:16]
    except Exception:
        return "unknown"


# ---------------------------------------------------------------------------
# Recording API
# ---------------------------------------------------------------------------
def record_process_start(role="agent"):
    def fn(state):
        state["process"] = {
            "role": role,
            "pid": os.getpid(),
            "started_at": _now(),
            "code_fingerprint": code_fingerprint(),
        }
        state["heartbeat"] = _now()
        # A fresh process starts with a clean failure streak.
        state["cycles"]["consecutive_failures"] = 0
    _mutate(fn)


def heartbeat():
    _mutate(lambda s: s.__setitem__("heartbeat", _now()))


def record_cycle_start():
    def fn(state):
        state["cycles"]["last_start"] = _now()
        state["heartbeat"] = _now()
    _mutate(fn)


def record_cycle_success(summary=""):
    def fn(state):
        c = state["cycles"]
        c["last_success"] = _now()
        c["consecutive_failures"] = 0
        c["total_success"] = c.get("total_success", 0) + 1
        c["last_summary"] = str(summary)[:300]
        state["heartbeat"] = _now()
    _mutate(fn)


def record_cycle_failure(reason="", stage=""):
    def fn(state):
        c = state["cycles"]
        c["last_failure"] = _now()
        c["last_failure_reason"] = f"{stage + ': ' if stage else ''}{str(reason)[:300]}"
        c["consecutive_failures"] = c.get("consecutive_failures", 0) + 1
        c["total_failure"] = c.get("total_failure", 0) + 1
        state["heartbeat"] = _now()
    _mutate(fn)


def record_stage(stage, ok, detail=""):
    """Record an individual pipeline stage so failures are pinpointable."""
    def fn(state):
        state.setdefault("stages", {})[stage] = {
            "ok": bool(ok),
            "ts": _now(),
            "detail": str(detail)[:300],
        }
    _mutate(fn)


def record_action(action, reason=""):
    """Log a self-healing action (restart, lane trip, escalation)."""
    def fn(state):
        entry = {"ts": _now(), "action": action, "reason": str(reason)[:300]}
        actions = state.setdefault("actions", [])
        actions.append(entry)
        del actions[:-MAX_ACTIONS]
    _mutate(fn)
    print(f"[SELF-HEAL] {action} — {reason}")


def record_preflight(results):
    _mutate(lambda s: s.__setitem__("preflight", {"ts": _now(), "results": results}))


# ---------------------------------------------------------------------------
# Provider lane circuit breakers
# ---------------------------------------------------------------------------
def record_lane_result(lane, ok, error=""):
    """
    Track per-provider success/failure. Repeated failures trip a breaker so the
    router stops hammering a lane that is up but returning unusable output
    (e.g. truncated JSON) — a case quota tracking alone never caught.
    """
    def fn(state):
        lanes = state.setdefault("lanes", {})
        info = lanes.setdefault(lane, {"state": "closed", "consecutive_failures": 0})
        if ok:
            info["consecutive_failures"] = 0
            info["state"] = "closed"
            info["last_success"] = _now()
            info.pop("opened_at", None)
        else:
            info["consecutive_failures"] = info.get("consecutive_failures", 0) + 1
            info["last_error"] = str(error)[:200]
            info["last_failure"] = _now()
            if info["consecutive_failures"] >= LANE_FAILURE_THRESHOLD and info["state"] != "open":
                info["state"] = "open"
                info["opened_at"] = _now()
                entry = {
                    "ts": _now(),
                    "action": f"circuit_breaker_open:{lane}",
                    "reason": f"{info['consecutive_failures']} consecutive failures: {str(error)[:120]}",
                }
                acts = state.setdefault("actions", [])
                acts.append(entry)
                del acts[:-MAX_ACTIONS]
    _mutate(fn)


def is_lane_open(lane):
    """True if the breaker is open (route around this lane). Auto-closes after cooldown."""
    try:
        state = _read()
        info = state.get("lanes", {}).get(lane)
        if not info or info.get("state") != "open":
            return False
        age = _age(info.get("opened_at"))
        if age is not None and age > LANE_COOLDOWN_SECONDS:
            # Cooldown elapsed — half-open: allow a probe attempt.
            _mutate(lambda s: s.setdefault("lanes", {}).setdefault(lane, {}).update(
                {"state": "half_open", "consecutive_failures": 0}
            ))
            return False
        return True
    except Exception:
        return False


def is_kill_switch_active():
    """Returns True if the emergency kill switch is active."""
    kill_switch_file = os.path.join(BASE_DIR, "kill_switch.json")
    if os.path.exists(kill_switch_file):
        try:
            with open(kill_switch_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("active", False)
        except Exception:
            return True  # Fail-closed
    return False


def get_health():
    """Health snapshot enriched with derived status and ages."""
    state = _read()
    cycles = state.get("cycles", {})

    success_age = _age(cycles.get("last_success"))
    heartbeat_age = _age(state.get("heartbeat"))
    consecutive = cycles.get("consecutive_failures", 0)

    problems = []
    status = "HEALTHY"

    kill_switch_active = is_kill_switch_active()

    if kill_switch_active:
        status = "STOPPED"
        problems.append("Emergency Kill Switch is ACTIVE — System is locked down.")
    else:
        if heartbeat_age is None:
            status, _ = "UNKNOWN", problems.append("No heartbeat recorded — agent may never have started.")
        elif heartbeat_age > STALE_HEARTBEAT_SECONDS:
            status = "CRITICAL"
            problems.append(f"No heartbeat for {int(heartbeat_age // 60)} min — agent hung or not running.")

        if success_age is None:
            if status == "HEALTHY":
                status = "DEGRADED"
            problems.append("No successful cycle recorded yet.")
        elif success_age > STALE_SUCCESS_SECONDS:
            status = "CRITICAL"
            problems.append(f"No successful analysis for {int(success_age // 60)} min.")

        if consecutive >= MAX_CONSECUTIVE_FAILURES:
            status = "CRITICAL"
            problems.append(f"{consecutive} consecutive failed cycles.")
        elif consecutive > 0 and status == "HEALTHY":
            status = "DEGRADED"
            problems.append(f"{consecutive} recent cycle failure(s).")

    # Stale-code detection: running process vs the code currently on disk.
    running_fp = state.get("process", {}).get("code_fingerprint")
    disk_fp = code_fingerprint()
    code_stale = bool(running_fp) and running_fp != disk_fp
    if code_stale and not kill_switch_active:
        if status == "HEALTHY":
            status = "DEGRADED"
        problems.append("Agent is running stale code — restart required to apply edits.")

    open_lanes = [k for k, v in state.get("lanes", {}).items() if v.get("state") == "open"]
    if open_lanes and not kill_switch_active:
        if status == "HEALTHY":
            status = "DEGRADED"
        problems.append(f"Provider lane(s) tripped: {', '.join(open_lanes)}.")

    return {
        "status": status,
        "problems": problems,
        "kill_switch_active": kill_switch_active,
        "code_stale": code_stale,
        "running_fingerprint": running_fp,
        "disk_fingerprint": disk_fp,
        "heartbeat_age_seconds": heartbeat_age,
        "last_success_age_seconds": success_age,
        "process": state.get("process", {}),
        "cycles": cycles,
        "stages": state.get("stages", {}),
        "lanes": state.get("lanes", {}),
        "actions": list(reversed(state.get("actions", [])))[:15],
        "preflight": state.get("preflight", {}),
        "thresholds": {
            "stale_success_seconds": STALE_SUCCESS_SECONDS,
            "stale_heartbeat_seconds": STALE_HEARTBEAT_SECONDS,
            "max_consecutive_failures": MAX_CONSECUTIVE_FAILURES,
        },
    }


if __name__ == "__main__":
    print(json.dumps(get_health(), indent=2))

