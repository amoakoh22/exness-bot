#!/usr/bin/env python3
"""Builds dashboard/data/data.json for the Boom terminal page.

Called by boom_runner.py after every real run (record_run). Can also be run standalone:
    python dashboard_build.py                    rebuild from existing files
    python dashboard_build.py --refresh-snapshot read-only MT5 read (balance/positions), then rebuild

Publishing safety: everything written to dashboard/data/ is meant to be publishable.
It never contains tickets, the account login, the server name or credentials.
Balance/equity are included only if dashboard_config.json has "show_balance": true.
"""
import ast
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(os.environ.get("BOOM_ROOT") or Path(__file__).resolve().parent)
RESEARCH = ROOT / "research"
OUT = ROOT / "dashboard" / "data"
SNAP_PATH = ROOT / "logs" / "dashboard_snapshot.json"  # private: never published
CONFIG_PATH = ROOT / "dashboard_config.json"
MAX_RUNS = 300
HARD_STOP = 14.0
MAX_SLOTS = 2
LOGIN_TAIL = (os.environ.get("EXNESS_MT5_LOGIN") or "").strip()[-4:] or "4937"


def now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def iso(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def load_config() -> dict:
    cfg = {"show_balance": False, "label": "Exness Real"}
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except Exception:
            pass
    return cfg


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def read_jsonl(path: Path) -> list:
    rows = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except Exception:
                    pass
    return rows


def parse_ts(s: str):
    try:
        t = dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)
    except Exception:
        return None


def scrub(text: str, show_balance: bool) -> str:
    """Remove tickets, login numbers, secret URLs/paths and (unless allowed) balance lines from published text."""
    env_login = os.environ.get("EXNESS_MT5_LOGIN", "").strip()
    out = []
    for line in str(text).splitlines():
        if not show_balance and re.match(r"\s*(Balance:|Reconcile:)", line):
            continue
        line = re.sub(r"ticket[= ]\d+", "ticket=…", line, flags=re.IGNORECASE)
        line = re.sub(r"#(\d{5,})", lambda m: "#…" + m.group(1)[-4:], line)
        line = re.sub(r"\blogin[= ](\d{5,})", lambda m: "login=…" + m.group(1)[-4:], line, flags=re.IGNORECASE)
        if env_login and len(env_login) >= 5:
            line = line.replace(env_login, "…" + env_login[-4:])
        line = re.sub(r"https?://(?:ntfy\.sh|hc-ping\.com)/\S+", "[REDACTED_URL]", line, flags=re.IGNORECASE)
        line = re.sub(r"[A-Za-z]:\\Users\\[^\\\s\"']+", r"<USER_HOME>", line)
        line = re.sub(r"(?i)\b(password|passwd|api[_-]?key|secret|token)\s*[:=]\s*\S+", r"\1=[REDACTED]", line)
        if not show_balance:
            line = re.sub(r"(bal|eq)=\$[\d.,-]+", r"\1=hidden", line)
        out.append(line)
    return "\n".join(out)


def in_fx_market_hours(t: dt.datetime) -> bool:
    wd, hr = t.weekday(), t.hour
    if wd in (0, 1, 2, 3):
        return True
    if wd == 4:
        return hr <= 21
    if wd == 6:
        return hr >= 21
    return False


def next_run(now: dt.datetime):
    t = now.replace(minute=10, second=0, microsecond=0)
    if t <= now:
        t += dt.timedelta(hours=1)
    for _ in range(24 * 8):
        if in_fx_market_hours(t):
            return t
        t += dt.timedelta(hours=1)
    return None


# ---------------------------------------------------------------- KPIs
def compute_kpis(journal: list, now: dt.datetime):
    rows = []
    for r in journal:
        t = parse_ts(r.get("ts"))
        try:
            pnl = float(r.get("pnl", 0))
        except Exception:
            continue
        rows.append((t or dt.datetime.min.replace(tzinfo=dt.timezone.utc), r, pnl))
    rows.sort(key=lambda x: x[0])
    pnls = [p for _, _, p in rows]
    n = len(pnls)
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p <= 0]
    gross_w, gross_l = sum(wins), abs(sum(losses))
    cum, curve, peak, max_dd = 0.0, [], 0.0, 0.0
    for t, _, p in rows:
        cum += p
        peak = max(peak, cum)
        max_dd = max(max_dd, peak - cum)
        curve.append({"t": iso(t), "v": round(cum, 2)})
    if len(curve) > 300:
        step = len(curve) / 300.0
        curve = [curve[int(i * step)] for i in range(300)] + [curve[-1]]
    streak_type, streak_n = None, 0
    for _, r, p in reversed(rows):
        kind = "win" if p > 0 else "loss"
        if streak_type is None:
            streak_type, streak_n = kind, 1
        elif kind == streak_type:
            streak_n += 1
        else:
            break
    today = now.date()
    week_ago = now - dt.timedelta(days=7)
    today_pnl = sum(p for t, _, p in rows if t.date() == today)
    pnl_7d = sum(p for t, _, p in rows if t >= week_ago)
    kpis = {
        "trades": n,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / n, 4) if n else None,
        "net_pnl": round(sum(pnls), 2),
        "avg_win": round(gross_w / len(wins), 2) if wins else None,
        "avg_loss": round(-gross_l / len(losses), 2) if losses else None,
        "profit_factor": round(gross_w / gross_l, 2) if gross_l else None,
        "expectancy": round(sum(pnls) / n, 3) if n else None,
        "max_drawdown": round(max_dd, 2),
        "streak": {"type": streak_type, "n": streak_n},
        "today_pnl": round(today_pnl, 2),
        "pnl_7d": round(pnl_7d, 2),
        "best": round(max(pnls), 2) if pnls else None,
        "worst": round(min(pnls), 2) if pnls else None,
    }
    recent = [
        {
            "ts": r.get("ts"),
            "sym": r.get("sym"),
            "side": r.get("side"),
            "play": r.get("play"),
            "open": r.get("open"),
            "close": r.get("close"),
            "pnl": p,
            "result": r.get("result"),
        }
        for _, r, p in rows[-25:]
    ][::-1]
    return kpis, curve, recent


# ---------------------------------------------------------------- decision / thought process
def parse_decide(path: Path, now: dt.datetime):
    if not path.exists():
        return None
    age = round((now.timestamp() - path.stat().st_mtime) / 60)
    text = path.read_text(encoding="utf-8", errors="replace")
    d = {"candidates": [], "sentiment": {}, "streak_line": None, "news_src": None, "utc": None, "age_min": age}
    for line in text.splitlines():
        try:
            if line.startswith("SENTIMENT "):
                d["sentiment"] = ast.literal_eval(line[len("SENTIMENT "):])
            elif line.startswith("STREAK "):
                d["streak_line"] = line
            elif line.startswith("UTC "):
                m = re.match(r"UTC (\S+ \S+) \| NEWS_SRC (.*)", line)
                if m:
                    d["utc"], d["news_src"] = m.group(1), m.group(2)
            elif line.startswith(("TAKE:", "SKIP:")):
                dec, body = line.split(":", 1)
                row = ast.literal_eval(body.strip())
                d["candidates"].append(
                    {
                        "decision": dec,
                        "sym": row.get("sym"),
                        "play": row.get("play"),
                        "side": row.get("sig"),
                        "score": row.get("score"),
                        "risk": row.get("risk"),
                        "sl_pips": row.get("sl_pips"),
                        "tp_pips": row.get("tp_pips"),
                        "sent_align": row.get("sent_align"),
                        "event": row.get("event"),
                        "reason": row.get("reason"),
                    }
                )
        except Exception:
            continue
    takes = [c for c in d["candidates"] if c["decision"] == "TAKE"]
    d["takes"] = len(takes)
    s = d["sentiment"] or {}
    parts = []
    if d["news_src"]:
        evs = {c["event"] for c in d["candidates"] if c.get("event")}
        parts.append("FUNDAMENTALS: " + ("; ".join(sorted(evs)) if evs else "calendar loaded, nothing flagged for scanned symbols"))
    n = len(d["candidates"])
    parts.append(f"TECHNICAL: {n} candidate setup(s) from playbooks + VPA; {len(takes)} passed all filters")
    if s:
        parts.append(
            f"SENTIMENT: {s.get('usd')} / {s.get('risk')} (DXY {s.get('dxy_24h%')}%, VIX {s.get('vix')}, SPY {s.get('spy_24h%')}%, gold {s.get('gold_24h%')}%)"
        )
    if d["streak_line"]:
        parts.append("GUARD: " + d["streak_line"])
    if takes:
        t0 = takes[0]
        parts.append(f"DECISION: TAKE {t0['sym']} {t0['side']} ({t0['play']}, score {t0['score']}); subject to live place_levels check")
    else:
        reasons = [c["reason"] for c in d["candidates"] if c["decision"] == "SKIP" and c.get("reason")]
        parts.append("DECISION: NO TRADE" + (" — blockers: " + "; ".join(reasons[:3]) if reasons else " — no valid setup"))
    d["thought"] = "\n".join(parts)
    return d


# ---------------------------------------------------------------- snapshot (private) + runs history
def read_snapshot():
    return read_json(SNAP_PATH, None)


def write_snapshot(snap: dict):
    if snap:
        SNAP_PATH.parent.mkdir(parents=True, exist_ok=True)
        snap = dict(snap, ts=iso(now_utc()))
        SNAP_PATH.write_text(json.dumps(snap), encoding="utf-8")


def record_run(run: dict, snapshot: dict | None):
    """Append one real runner execution to runs.json, store snapshot, rebuild data.json."""
    cfg = load_config()
    OUT.mkdir(parents=True, exist_ok=True)
    runs = read_json(OUT / "runs.json", [])
    clean = {
        "ts": run.get("ts") or iso(now_utc()),
        "status": run.get("status", "QUIET"),
        "events": [scrub(e, cfg["show_balance"]) for e in run.get("events", [])],
        "log": [scrub(x, cfg["show_balance"]) for x in run.get("log", [])],
    }
    runs.append(clean)
    (OUT / "runs.json").write_text(json.dumps(runs[-MAX_RUNS:]), encoding="utf-8")
    write_snapshot(snapshot)
    build()


# ---------------------------------------------------------------- build
def build():
    cfg = load_config()
    now = now_utc()
    OUT.mkdir(parents=True, exist_ok=True)
    journal = read_jsonl(RESEARCH / "trade_journal.jsonl")
    kpis, curve, recent = compute_kpis(journal, now)
    lw = read_json(RESEARCH / "learn_weights.json", {})

    def table(group):
        out = [
            {"name": k, "n": v.get("n"), "win_rate": v.get("winrate"), "avg_pnl": v.get("avg_pnl"), "adj": v.get("score_adj")}
            for k, v in (lw.get(group) or {}).items()
        ]
        return sorted(out, key=lambda x: -(x["n"] or 0))

    decision = parse_decide(RESEARCH / "decide_last.txt", now)
    if decision is not None:
        decision["thought"] = scrub(decision.get("thought") or "", cfg["show_balance"])
        for c in decision.get("candidates", []):
            if c.get("reason"):
                c["reason"] = scrub(c["reason"], cfg["show_balance"])
    runs = read_json(OUT / "runs.json", [])
    for r in runs:
        if isinstance(r, dict):
            r["events"] = [scrub(e, cfg["show_balance"]) for e in r.get("events", [])]
            r["log"] = [scrub(x, cfg["show_balance"]) for x in r.get("log", [])]
    last = runs[-1] if runs else None
    snap = read_snapshot()
    gate = read_json(RESEARCH / "ENTRY_GATE.json", {"enabled": None})

    positions = (snap or {}).get("positions", [])
    account = {
        "label": f"{cfg['label']} …{LOGIN_TAIL}",
        "slots": f"{len(positions)}/{MAX_SLOTS}",
        "gate_enabled": gate.get("enabled"),
        "hard_stop": HARD_STOP,
        "positions": positions,
        "snapshot_ts": (snap or {}).get("ts"),
        "balance_visible": bool(cfg["show_balance"]),
    }
    if cfg["show_balance"] and snap:
        account.update({"balance": snap.get("balance"), "equity": snap.get("equity"), "margin_free": snap.get("margin_free")})

    nxt = next_run(now)
    actions = []
    if nxt:
        actions.append(f"Next scheduled run: {nxt.strftime('%a %d %b %H:%M')} UTC (Accra time).")
    if gate.get("enabled") is False:
        actions.append("ENTRY GATE is OFF: monitoring and journaling only, no new trades.")
    if positions:
        actions.append(f"Managing {len(positions)} open position(s) with fixed SL/TP (no trailing, no stop moves).")
    elif decision is not None:
        if decision["takes"]:
            actions.append("A setup passed the filters: next run re-checks live price with place_levels before ordering.")
        else:
            actions.append("No open positions. Waiting for a setup that passes news, sentiment, risk and streak filters.")
    if kpis["streak"]["type"] == "loss" and kpis["streak"]["n"] >= 3:
        actions.append(f"Losing streak {kpis['streak']['n']}: guard requires score ≥ 4.0 and sentiment agreement.")
    if last and last["status"] in ("HUMAN_NEEDED", "HARD_STOP"):
        actions.append("ATTENTION: " + (last["events"][0] if last["events"] else last["status"]))
    actions.append("Hard stop: no new orders if equity falls below $%d." % HARD_STOP)

    data = {
        "generated_at": iso(now),
        "last_run_ts": last["ts"] if last else None,
        "last_status": last["status"] if last else None,
        "account": account,
        "kpis": kpis,
        "curve": curve,
        "by_play": table("play"),
        "by_sym": table("sym"),
        "decision": decision,
        "next_actions": [scrub(a, cfg["show_balance"]) for a in actions],
        "recent_trades": recent,
        "runs": runs[-40:][::-1],
        "notes": "Runner is deterministic code (decide.py scoring), not a chat agent: 'thought process' is its scored decision trail.",
    }
    (OUT / "data.json").write_text(json.dumps(data), encoding="utf-8")
    return data


def refresh_snapshot_readonly():
    import MetaTrader5 as mt5  # lazy: only for standalone refresh

    if not mt5.initialize():
        print("MT5 attach failed:", mt5.last_error())
        return False
    try:
        info = mt5.account_info()
        if info is None:
            return False
        pos = []
        for p in mt5.positions_get() or []:
            pos.append(
                {
                    "sym": p.symbol[:-1] if p.symbol.endswith("m") else p.symbol,
                    "side": "BUY" if p.type == mt5.POSITION_TYPE_BUY else "SELL",
                    "volume": p.volume,
                    "open": p.price_open,
                    "current": p.price_current,
                    "sl": p.sl,
                    "tp": p.tp,
                    "profit": round(p.profit, 2),
                }
            )
        write_snapshot({"balance": float(info.balance), "equity": float(info.equity), "margin_free": float(info.margin_free), "positions": pos})
        return True
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    if "--refresh-snapshot" in sys.argv:
        refresh_snapshot_readonly()
    d = build()
    print(f"built {OUT / 'data.json'}: trades={d['kpis']['trades']} runs={len(d['runs'])} balance_visible={d['account']['balance_visible']}")
