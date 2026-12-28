#!/usr/bin/env python3
"""Autonomous 24/7 Exness Bot (Boom) runner for Windows MT5 desktop.

Implements AGENTS.md + automations/boom-247-trading.md deterministically:
- Loads credentials from DPAPI vault (via run_boom.ps1 -> vault_load.ps1) or .env; never hardcodes credentials
- Immediately wipes EXNESS_MT5_PASSWORD from process env after attach_mt5() and sanitizes child subprocess envs
- Journals any newly closed positions from MT5 history -> trade_journal.jsonl + learn.py
- Enforces $14 hard stop, max 2 open positions on different symbols, 0.01 lots, <= $2 risk
- Runs decide.py -> place_levels.py pre-trade check -> order_send -> post-fill STOPFIX SL/TP modify
- Masks account IDs, tickets, balances, paths, and secret URLs in all logs
- Sends ~07:10 Africa/Accra daily summary with balance reconciliation
- Optional ntfy push when NTFY_TOPIC env var is set; otherwise QUIET on no-change runs.
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import MetaTrader5 as mt5

BOOM_ROOT = Path(os.environ.get("BOOM_ROOT") or Path(__file__).resolve().parent)
if str(BOOM_ROOT) not in sys.path:
    sys.path.insert(0, str(BOOM_ROOT))
import security_utils

RESEARCH = BOOM_ROOT / "research"
LOGS = BOOM_ROOT / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

HARD_STOP_EQUITY = 14.0
DAILY_LOSS_CAP = -1.50       # Hard daily realized loss stop (UTC day): 2 small losses halt new entries until 00:00 UTC next day
EQUITY_DD_LOCK_PCT = 0.15    # 15% drawdown from peak equity -> throttle to 1 slot + score >= 4.5 until recovery
LOCK_MIN_SCORE = 4.5
WEEKEND_FLATTEN_HOUR = 20    # Friday >= 20:00 UTC: close open positions before market close to prevent weekend gap slippage
MAX_OPEN_SLOTS = 2
LOTS = 0.01

CANDIDATE_MT5_PATHS = [
    os.environ.get("EXNESS_MT5_TERMINAL_PATH"),
    r"C:\Program Files\MetaTrader 5 EXNESS\terminal64.exe",
    r"C:\Program Files\MetaTrader 5\terminal64.exe",
]


def expected_login_id() -> int:
    raw = os.environ.get("EXNESS_MT5_LOGIN", "").strip()
    return int(raw) if raw.isdigit() else 0


def magic_number() -> int:
    raw = (os.environ.get("EXNESS_MT5_MAGIC") or os.environ.get("EXNESS_MT5_LOGIN") or "").strip()
    return int(raw) if raw.isdigit() else 0


def log(msg: str) -> None:
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    masked = security_utils.mask_text(msg, mask_balance=True)
    line = "\n".join(f"[{ts}] {part}" if i == 0 else part for i, part in enumerate(masked.splitlines() or [""]))
    print(line, flush=True)
    with open(LOGS / "boom_runner.log", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def notify(title: str, body: str) -> None:
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    if not topic or body.strip() == "QUIET":
        return
    safe_topic = urllib.parse.quote(topic, safe="-_")
    url = f"https://ntfy.sh/{safe_topic}"
    try:
        req = urllib.request.Request(
            url,
            data=body.encode("utf-8"),
            headers={"Title": title},
            method="POST",
        )
        security_utils.https_urlopen(req, timeout=10)
    except Exception as ex:
        err_msg = security_utils.mask_text(str(ex), extra_secrets=(topic, safe_topic))
        log(f"NTFY_WARN: {err_msg}")


def load_dotenv(path: Path) -> None:
    """Load key=value pairs from a gitignored .env file without overriding OS env vars."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v


def attach_mt5() -> bool:
    """Attach to Exness MT5 with multi-instance isolation and env-var auto-login fallback."""
    load_dotenv(BOOM_ROOT / ".env")
    login_id = expected_login_id()
    password = os.environ.get("EXNESS_MT5_PASSWORD", "")
    server = os.environ.get("EXNESS_MT5_SERVER", "Exness-MT5Real30")
    portable = os.environ.get("EXNESS_MT5_PORTABLE", "0") == "1"

    try:
        if not login_id:
            log("MT5_ATTACH_ERR: EXNESS_MT5_LOGIN not configured (use run_boom.ps1 / vault_load.ps1)")
            return False

        # Prefer explicit Exness path first so we never collide with Blue Guardian MT5
        cand_paths = [
            os.environ.get("EXNESS_MT5_TERMINAL_PATH"),
            *CANDIDATE_MT5_PATHS[1:],
        ]
        paths = [p for p in cand_paths if p and os.path.exists(p)]
        targets = paths + [None]

        last_err = None
        for attempt in range(3):
            for p in targets:
                kw = {"portable": True} if (p and portable) else {}
                ok = mt5.initialize(path=p, **kw) if p else mt5.initialize()
                if ok:
                    info = mt5.account_info()
                    if info and info.login == login_id:
                        return True
                    last_err = f"wrong_account={security_utils.mask_id(getattr(info, 'login', None))}"
                    # If terminal is open on no/wrong session and env password is set, try explicit login on this path
                    if p and password:
                        if mt5.login(login=login_id, password=password, server=server):
                            info = mt5.account_info()
                            if info and info.login == login_id:
                                log(f"MT5_AUTO_LOGIN: re-authenticated #{security_utils.mask_id(login_id)} on {p}")
                                return True
                        last_err = f"login_failed={mt5.last_error()}"
                else:
                    last_err = f"init_failed({p})={mt5.last_error()}"
                    if p and password:
                        # Direct initialize with credentials from env (never logged)
                        if mt5.initialize(path=p, login=login_id, password=password, server=server, **kw):
                            info = mt5.account_info()
                            if info and info.login == login_id:
                                log(f"MT5_AUTO_LOGIN: initialized & logged in #{security_utils.mask_id(login_id)} on {p}")
                                return True
                        last_err = f"init_login_failed({p})={mt5.last_error()}"
                mt5.shutdown()
            if attempt < 2:
                time.sleep(3 * (attempt + 1))
        log(f"MT5_ATTACH_ERR: {last_err}")
        return False
    finally:
        # Never retain MT5 password in process env after attach attempt
        os.environ.pop("EXNESS_MT5_PASSWORD", None)
        password = ""


def strip_suffix(sym: str) -> str:
    return sym[:-1] if sym.endswith("m") and len(sym) > 4 else sym


def resolve_broker_symbol(sym: str) -> str | None:
    for candidate in (f"{sym}m", sym):
        info = mt5.symbol_info(candidate)
        if info is not None:
            return candidate
    return None


def get_live_tick(broker_sym: str):
    mt5.symbol_select(broker_sym, True)
    t = mt5.symbol_info_tick(broker_sym)
    if t and t.bid > 0 and t.ask > 0:
        return t.bid, t.ask
    time.sleep(1.5)
    t = mt5.symbol_info_tick(broker_sym)
    if t and t.bid > 0 and t.ask > 0:
        return t.bid, t.ask
    return None, None


def load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=1), encoding="utf-8")


def sync_journal(dry_run: bool) -> list[str]:
    jpath = RESEARCH / "trade_journal.jsonl"
    opath = RESEARCH / "open_reasons.json"
    open_reasons = load_json(opath, {})

    existing_tickets = set()
    rows = []
    if jpath.exists():
        for line in jpath.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
                rows.append(r)
                m = re.search(r"ticket\s+(\d+)", r.get("note", ""))
                if m:
                    existing_tickets.add(m.group(1))
            except Exception:
                pass

    now = dt.datetime.now(dt.timezone.utc)
    deals = []
    for _attempt in range(4):
        deals = mt5.history_deals_get(now - dt.timedelta(days=20), now + dt.timedelta(days=1)) or []
        if deals:
            break
        time.sleep(3)
    by_pos = {}
    for d in deals:
        if d.position_id:
            by_pos.setdefault(d.position_id, []).append(d)

    closed_msgs = []
    appended = 0
    for pos_id, pdeals in sorted(by_pos.items(), key=lambda kv: max(x.time for x in kv[1])):
        ins = [d for d in pdeals if d.entry == mt5.DEAL_ENTRY_IN]
        outs = [d for d in pdeals if d.entry == mt5.DEAL_ENTRY_OUT]
        if not ins or not outs:
            continue
        tid = str(pos_id)
        if tid in existing_tickets:
            continue
        din, dout = ins[0], outs[-1]
        sym = strip_suffix(dout.symbol)
        side = "BUY" if din.type == mt5.DEAL_TYPE_BUY else "SELL"
        pnl = round(sum(d.profit + d.swap + d.commission for d in pdeals), 2)
        dup = any(
            r.get("sym") == sym
            and r.get("side") == side
            and abs(float(r.get("open", 0)) - din.price) < 1e-4
            and abs(float(r.get("pnl", 0)) - pnl) < 0.05
            for r in rows
        )
        if dup:
            continue

        meta = open_reasons.get(tid, {})
        play = meta.get("play", "unknown")
        t_in = dt.datetime.fromtimestamp(din.time, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        t_out = dt.datetime.fromtimestamp(dout.time, tz=dt.timezone.utc).strftime("%Y-%m-%d %H:%M GMT")
        orig_sl = meta.get("orig_sl") or meta.get("sl") or "?"
        orig_tp = meta.get("orig_tp") or meta.get("tp") or "?"
        res_str = "win" if pnl >= 0 else "loss"
        note = f"ticket {tid} entry {t_in} orig SL {orig_sl} TP {orig_tp}; closed {t_out}"

        if dry_run:
            closed_msgs.append(f"WOULD_JOURNAL: {sym} {side} {play} open={din.price} close={dout.price} pnl={pnl:+.2f} {res_str}")
        else:
            subprocess.run(
                [
                    sys.executable,
                    str(BOOM_ROOT / "journal_append.py"),
                    sym,
                    side,
                    play,
                    str(din.price),
                    str(dout.price),
                    str(pnl),
                    res_str,
                    note,
                ],
                check=True,
                cwd=str(BOOM_ROOT),
                env=security_utils.sanitized_env(),
            )
            appended += 1
            closed_msgs.append(f"CLOSE {sym} {side} {play} open={din.price} close={dout.price} pnl={pnl:+.2f} ({res_str})")

    if appended > 0 and not dry_run:
        log(f"Journaled {appended} new closed trade(s) and refreshed learn_weights.json")
    return closed_msgs


def maybe_daily_summary(now: dt.datetime, balance: float, equity: float, sent_line: str, dry_run: bool) -> str | None:
    if now.hour != 7:
        return None
    state_path = RESEARCH / "daily_summary_state.json"
    state = load_json(state_path, {})
    today = now.strftime("%Y-%m-%d")
    if state.get("last_date") == today:
        return None

    prev_bal = state.get("last_balance")
    prev_ts = state.get("last_ts")
    jpath = RESEARCH / "trade_journal.jsonl"
    win_pnl = 0.0
    win_count = 0
    if prev_ts and jpath.exists():
        for line in jpath.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
                if r.get("ts", "") > prev_ts:
                    win_pnl += float(r.get("pnl", 0))
                    win_count += 1
            except Exception:
                pass

    lw = load_json(RESEARCH / "learn_weights.json", {}).get("play", {})
    ranked = sorted(lw.items(), key=lambda kv: kv[1].get("score_adj", 0), reverse=True)
    best = f"{ranked[0][0]}({ranked[0][1].get('score_adj', 0):+})" if ranked else "n/a"
    worst = f"{ranked[-1][0]}({ranked[-1][1].get('score_adj', 0):+})" if ranked else "n/a"

    recon = ""
    if prev_bal is not None:
        expected = round(float(prev_bal) + win_pnl, 2)
        recon = f"prev=${prev_bal:.2f} + pnl=${win_pnl:+.2f} = ${expected:.2f} (actual=${balance:.2f})"
    else:
        recon = f"bal=${balance:.2f} (initial baseline)"

    summary = (
        f"DAILY SUMMARY {now:%Y-%m-%d %H:%M} Africa/Accra (UTC+0)\n"
        f"Balance: ${balance:.2f} | Equity: ${equity:.2f} | Window trades: {win_count}\n"
        f"Reconcile: {recon}\n"
        f"Playbooks: best={best}, worst={worst}\n"
        f"{sent_line}"
    )
    if not dry_run:
        save_json(state_path, {"last_date": today, "last_ts": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "last_balance": balance})
    return summary


def filling_mode_for(symbol_info) -> int:
    fm = getattr(symbol_info, "filling_mode", 0)
    if fm & 2:
        return mt5.ORDER_FILLING_IOC
    if fm & 1:
        return mt5.ORDER_FILLING_FOK
    return mt5.ORDER_FILLING_RETURN


def execute_take(take: dict, dry_run: bool) -> str | None:
    import place_levels

    sym = take["sym"]
    broker_sym = resolve_broker_symbol(sym)
    if not broker_sym:
        log(f"SKIP {sym}: broker symbol not found in MT5")
        return None

    bid, ask = get_live_tick(broker_sym)
    if bid is None:
        log(f"SKIP {sym} ({broker_sym}): no live tick")
        return None

    out, why = place_levels.levels(take, bid, ask)
    if out is None or why:
        log(f"ABORT {sym}: {'; '.join(why)}")
        return None

    if out["risk_usd"] > 2.0:
        log(f"SKIP {sym}: risk ${out['risk_usd']:.2f} > $2.00")
        return None

    if dry_run:
        return f"WOULD_OPEN {sym} ({broker_sym}) {out['side']} {out['play']} 0.01 ref={out['ref']} sl={out['sl']} tp={out['tp']} risk=${out['risk_usd']:.2f}"

    sinfo = mt5.symbol_info(broker_sym)
    if sinfo is None:
        log(f"SKIP {sym}: symbol_info None")
        return None

    order_type = mt5.ORDER_TYPE_BUY if out["side"] == "BUY" else mt5.ORDER_TYPE_SELL
    price = ask if out["side"] == "BUY" else bid
    sl = float(out["sl"])
    tp = float(out["tp"])

    # Safety readback before submit
    if LOTS != 0.01 or sl <= 0 or tp <= 0 or out["side"] not in ("BUY", "SELL"):
        log(f"SAFETY_CANCEL {sym}: invalid order params lots={LOTS} side={out['side']} sl={sl} tp={tp}")
        return None

    req = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": broker_sym,
        "volume": LOTS,
        "type": order_type,
        "price": price,
        "sl": sl,
        "tp": tp,
        "deviation": 20,
        "magic": magic_number(),
        "comment": f"boom:{out['play'][:16]}",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": filling_mode_for(sinfo),
    }

    res = mt5.order_send(req)
    if res is None or res.retcode != mt5.TRADE_RETCODE_DONE:
        log(f"ORDER_RETRY {sym}: first attempt failed ({getattr(res, 'retcode', None)} {getattr(res, 'comment', mt5.last_error())})")
        time.sleep(2)
        bid2, ask2 = get_live_tick(broker_sym)
        if bid2 is None:
            return f"ORDER_FAILED {sym} ({out['side']} {out['play']}): no tick on retry"
        out2, why2 = place_levels.levels(take, bid2, ask2)
        if out2 is None or why2:
            return f"ORDER_ABORTED_ON_RETRY {sym}: {'; '.join(why2)}"
        req["price"] = ask2 if out2["side"] == "BUY" else bid2
        req["sl"] = float(out2["sl"])
        req["tp"] = float(out2["tp"])
        out = out2
        res = mt5.order_send(req)
        if res is None or res.retcode != mt5.TRADE_RETCODE_DONE:
            return f"ORDER_FAILED {sym} ({out['side']} {out['play']}): retcode={getattr(res, 'retcode', None)} {getattr(res, 'comment', '')}"

    fill_price = float(res.price) if getattr(res, "price", 0) else req["price"]
    positions = mt5.positions_get(symbol=broker_sym) or []
    pos = positions[-1] if positions else None
    ticket = str(pos.ticket if pos else (res.order or res.deal))
    if pos:
        fill_price = float(pos.price_open)

    # Post-fill STOPFIX SL/TP verification & modify
    mod_out, _ = place_levels.levels(take, bid, ask, fill=fill_price)
    final_sl = float(mod_out["sl"]) if mod_out else float(out["sl"])
    final_tp = float(mod_out["tp"]) if mod_out else float(out["tp"])

    if pos and (abs(pos.sl - final_sl) > 1e-6 or abs(pos.tp - final_tp) > 1e-6 or pos.sl == 0 or pos.tp == 0):
        mod_req = {
            "action": mt5.TRADE_ACTION_SLTP,
            "symbol": broker_sym,
            "position": pos.ticket,
            "sl": final_sl,
            "tp": final_tp,
        }
        mres = mt5.order_send(mod_req)
        if mres is None or mres.retcode != mt5.TRADE_RETCODE_DONE:
            log(f"MODIFY_WARN ticket={ticket}: {getattr(mres, 'retcode', None)} {getattr(mres, 'comment', '')}")
        else:
            log(f"STOPFIX_MODIFIED ticket={ticket}: sl={final_sl} tp={final_tp}")

    opath = RESEARCH / "open_reasons.json"
    open_reasons = load_json(opath, {})
    open_reasons[ticket] = {
        "sym": sym,
        "side": out["side"],
        "play": out["play"],
        "ticket": ticket,
        "entry_time": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fill": fill_price,
        "orig_sl": out["sl"],
        "orig_tp": out["tp"],
        "post_fill_sl": final_sl,
        "post_fill_tp": final_tp,
        "lots": LOTS,
        "score": take.get("score"),
        "note": f"decide.py score {take.get('score')} {take.get('reason', '')}; risk ~${out['risk_usd']:.2f}",
    }
    save_json(opath, open_reasons)
    return f"OPEN {sym} {out['side']} {out['play']} fill={fill_price} sl={final_sl} tp={final_tp} ticket={ticket}"


def in_fx_market_hours(now: dt.datetime) -> bool:
    """Africa/Accra (UTC+0) schedule: Mon-Thu all hours, Fri 00:00-21:59, Sun 21:00-23:59."""
    wd = now.weekday()  # Mon=0 .. Sun=6
    hr = now.hour
    if wd in (0, 1, 2, 3):
        return True
    if wd == 4:
        return hr <= 21
    if wd == 6:
        return hr >= 21
    return False


def publish_dashboard(now: dt.datetime, status: str, events: list[str], snap: dict | None) -> None:
    """Record run into dashboard/data/data.json and push to boom-terminal GitHub Pages."""
    try:
        import dashboard_build
        dashboard_build.record_run(
            {"ts": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "status": status, "events": events, "log": []},
            snap,
        )
        pub_script = BOOM_ROOT / "dashboard_publish.ps1"
        if pub_script.exists():
            pub_res = subprocess.run(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(pub_script)],
                check=False,
                capture_output=True,
                text=True,
                timeout=60,
                env=security_utils.sanitized_env(),
            )
            if pub_res.returncode != 0:
                detail = (pub_res.stderr or pub_res.stdout or "").strip()
                log(f"DASHBOARD_PUB_WARN rc={pub_res.returncode}: {detail}")
    except Exception as ex:
        log(f"DASHBOARD_WARN: {ex}")


def close_open_positions_before_weekend(now: dt.datetime, positions: list, dry_run: bool) -> tuple[list[str], bool]:
    """Close open positions on Friday >= WEEKEND_FLATTEN_HOUR UTC to prevent weekend gap slippage.

    Strictly a weekend-close protection flatten — never moves or trails stops during the week.
    Returns (event_messages, triggered_bool).
    """
    if now.weekday() != 4 or now.hour < WEEKEND_FLATTEN_HOUR or not positions:
        return [], False
    msgs: list[str] = []
    for p in positions:
        sym = strip_suffix(p.symbol)
        is_buy = p.type == mt5.POSITION_TYPE_BUY
        side_label = "BUY" if is_buy else "SELL"
        if dry_run:
            msgs.append(f"WOULD_FLATTEN_WEEKEND {sym} {side_label} {p.volume} ticket={security_utils.mask_id(p.ticket)}")
            continue
        bid, ask = get_live_tick(p.symbol)
        if bid is None:
            msgs.append(f"FLATTEN_WEEKEND_FAIL {sym}: no live tick")
            continue
        sinfo = mt5.symbol_info(p.symbol)
        if sinfo is None:
            msgs.append(f"FLATTEN_WEEKEND_FAIL {sym}: symbol_info None")
            continue
        close_req = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": p.symbol,
            "position": p.ticket,
            "volume": float(p.volume),
            "type": mt5.ORDER_TYPE_SELL if is_buy else mt5.ORDER_TYPE_BUY,
            "price": bid if is_buy else ask,
            "deviation": 30,
            "magic": magic_number(),
            "comment": "boom:wknd_flat",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": filling_mode_for(sinfo),
        }
        res = mt5.order_send(close_req)
        if res is None or res.retcode != mt5.TRADE_RETCODE_DONE:
            msgs.append(f"FLATTEN_WEEKEND_FAIL {sym} {side_label}: retcode={getattr(res, 'retcode', None)} {getattr(res, 'comment', '')}")
        else:
            msgs.append(f"FLATTEN_WEEKEND {sym} {side_label} {p.volume} @ {getattr(res, 'price', close_req['price'])} pnl={round(float(getattr(p, 'profit', 0.0)), 2):+.2f}")
    return msgs, True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Run full pipeline without placing orders or mutating journal")
    parser.add_argument("--ignore-hours", action="store_true", help="Bypass FX market-hours schedule check")
    parser.add_argument("--sync-only", action="store_true", help="Sync MT5 history/journal/learn/dashboard without placing new orders")
    args = parser.parse_args()

    os.environ["BOOM_ROOT"] = str(BOOM_ROOT)
    if str(BOOM_ROOT) not in sys.path:
        sys.path.insert(0, str(BOOM_ROOT))

    now = dt.datetime.now(dt.timezone.utc)
    if not args.ignore_hours and not args.sync_only and not in_fx_market_hours(now):
        log("MARKET_CLOSED (outside Mon-Thu, Fri 00-21, Sun 21-23 UTC); QUIET")
        return 0
    if not attach_mt5():
        acct_tail = security_utils.mask_id(expected_login_id() or None)
        msg = f"HUMAN_NEEDED: MT5 initialize failed or wrong account (expected #{acct_tail}). Sign into MT5 desktop."
        log(msg)
        notify("Exness Bot: Sign-in needed", msg)
        if not args.dry_run:
            publish_dashboard(now, "HUMAN_NEEDED", [msg], None)
        return 1

    events = []
    snap = None
    try:
        info = mt5.account_info()
        balance, equity = float(info.balance), float(info.equity)
        positions = mt5.positions_get() or []
        open_syms = {strip_suffix(p.symbol) for p in positions}
        log(f"ACCOUNT bal=${balance:.2f} eq=${equity:.2f} open={len(positions)} ({sorted(open_syms) or '-'})")

        events.extend(sync_journal(args.dry_run))

        wknd_msgs, wknd_triggered = close_open_positions_before_weekend(now, positions, args.dry_run)
        if wknd_msgs:
            for wm in wknd_msgs:
                log(wm)
                events.append(wm)
            if wknd_triggered and not args.dry_run:
                time.sleep(1.5)
                events.extend(sync_journal(False))
                positions = mt5.positions_get() or []
                open_syms = {strip_suffix(p.symbol) for p in positions}

        def _ccy_exps(sym_name: str, side_name: str) -> set[tuple[str, int]]:
            sd = 1 if side_name == "BUY" else -1
            b, q = ("XAU", "USD") if sym_name == "XAUUSD" else (sym_name[:3], sym_name[3:])
            res = set()
            if b in ("USD", "JPY"):
                res.add((b, sd))
            if q in ("USD", "JPY"):
                res.add((q, -sd))
            return res

        open_ccy_dirs: set[tuple[str, int]] = set()
        for p in positions:
            psym = strip_suffix(p.symbol)
            pside = "BUY" if p.type == mt5.POSITION_TYPE_BUY else "SELL"
            open_ccy_dirs |= _ccy_exps(psym, pside)

        # Hard daily realized loss cap (UTC day)
        today_str = now.strftime("%Y-%m-%d")
        today_pnl = 0.0
        jpath = RESEARCH / "trade_journal.jsonl"
        if jpath.exists():
            for _line in jpath.read_text(encoding="utf-8").splitlines():
                if not _line.strip():
                    continue
                try:
                    _rec = json.loads(_line)
                    if str(_rec.get("ts", "")).startswith(today_str):
                        today_pnl += float(_rec.get("pnl", 0))
                except Exception:
                    pass
        today_pnl = round(today_pnl, 2)

        # Trailing equity profit-lock governor (peak equity tracked in private daily_summary_state.json)
        state_path = RESEARCH / "daily_summary_state.json"
        dstate = load_json(state_path, {})
        peak_eq = max(float(dstate.get("peak_equity") or 0.0), equity)
        if not args.dry_run and peak_eq > float(dstate.get("peak_equity") or 0.0):
            dstate["peak_equity"] = round(peak_eq, 2)
            save_json(state_path, dstate)
        dd_pct = (peak_eq - equity) / peak_eq if peak_eq > 0 else 0.0
        profit_lock_active = dd_pct >= EQUITY_DD_LOCK_PCT
        eff_max_slots = 1 if profit_lock_active else MAX_OPEN_SLOTS
        if profit_lock_active:
            log(f"PROFIT_LOCK_ACTIVE: dd={dd_pct*100:.1f}% >= {EQUITY_DD_LOCK_PCT*100:.0f}% (max_slots=1, min_score={LOCK_MIN_SCORE})")

        if args.sync_only:
            log("SYNC_ONLY mode: journal synced; skipping new entries.")
        elif equity < HARD_STOP_EQUITY:
            msg = f"HARD_STOP: Equity ${equity:.2f} < ${HARD_STOP_EQUITY:.2f}. Trading halted; no new orders."
            log(msg)
            events.append(msg)
        elif today_pnl <= DAILY_LOSS_CAP:
            log(f"DAILY_LOSS_CAP: today_pnl=${today_pnl:+.2f} <= ${DAILY_LOSS_CAP:.2f}; blocking new entries until 00:00 UTC.")
        else:
            gate = load_json(RESEARCH / "ENTRY_GATE.json", {"enabled": False})
            if not gate.get("enabled", False):
                log("ENTRY_GATE disabled; skipping new entries.")
            elif len(positions) >= eff_max_slots:
                log(f"Slots full ({len(positions)}/{eff_max_slots}); skipping new entries.")
            else:
                try:
                    proc = subprocess.run(
                        [sys.executable, str(BOOM_ROOT / "decide.py")],
                        capture_output=True,
                        text=True,
                        cwd=str(BOOM_ROOT),
                        timeout=180,
                        env=security_utils.sanitized_env(),
                    )
                    decide_out = (proc.stdout or "") + (proc.stderr or "")
                    (RESEARCH / "decide_last.txt").write_text(decide_out, encoding="utf-8")
                    if proc.returncode != 0:
                        err_msg = f"DECIDE_ERR rc={proc.returncode}"
                        log(err_msg)
                        events.append(err_msg)
                    else:
                        takes_doc = load_json(RESEARCH / "decide_takes.json", {"takes": []})
                        takes = takes_doc.get("takes", [])
                        log(f"decide.py returned {len(takes)} TAKE(s)")
                        for t in takes:
                            if len(open_syms) >= eff_max_slots:
                                break
                            if t["sym"] in open_syms:
                                log(f"SKIP {t['sym']}: already open")
                                continue
                            if profit_lock_active and float(t.get("score") or 0) < LOCK_MIN_SCORE:
                                log(f"SKIP {t['sym']}: profit-lock requires score >= {LOCK_MIN_SCORE} (got {t.get('score')})")
                                continue
                            texps = _ccy_exps(t["sym"], t.get("sig", ""))
                            if texps & open_ccy_dirs:
                                log(f"SKIP {t['sym']}: currency correlation guard ({sorted(texps & open_ccy_dirs)} already open)")
                                continue
                            ev = execute_take(t, args.dry_run)
                            if ev:
                                events.append(ev)
                                if ev.startswith("OPEN ") or ev.startswith("WOULD_OPEN "):
                                    open_syms.add(t["sym"])
                                    open_ccy_dirs |= texps
                except subprocess.TimeoutExpired:
                    err_msg = "DECIDE_TIMEOUT: decide.py exceeded 180s"
                    log(err_msg)
                    events.append(err_msg)

        sent_line = "SENTIMENT: n/a"
        dlast = RESEARCH / "decide_last.txt"
        if dlast.exists():
            for line in dlast.read_text(encoding="utf-8").splitlines():
                if line.startswith("SENTIMENT "):
                    sent_line = line
                    break

        summary = maybe_daily_summary(now, balance, equity, sent_line, args.dry_run)
        if summary:
            events.append(summary)

        if not args.dry_run:
            info2 = mt5.account_info()
            pos_list = [
                {
                    "sym": strip_suffix(p.symbol),
                    "side": "BUY" if p.type == mt5.POSITION_TYPE_BUY else "SELL",
                    "volume": p.volume,
                    "open": p.price_open,
                    "current": p.price_current,
                    "sl": p.sl,
                    "tp": p.tp,
                    "profit": round(p.profit, 2),
                }
                for p in (mt5.positions_get() or [])
            ]
            if info2:
                snap = {"balance": float(info2.balance), "equity": float(info2.equity), "margin_free": float(info2.margin_free), "positions": pos_list}
    finally:
        mt5.shutdown()

    if events:
        out_text = "\n".join(events)
        log("EVENTS:\n" + out_text)
        (LOGS / "last_run.txt").write_text(
            security_utils.mask_text(out_text, mask_balance=True) + "\n", encoding="utf-8"
        )
        if not args.dry_run:
            notify("Exness Bot (Boom)", security_utils.mask_text(out_text, mask_balance=False))
    else:
        log("QUIET")
        (LOGS / "last_run.txt").write_text("QUIET\n", encoding="utf-8")

    if not args.dry_run:
        status = "QUIET"
        if any(e.startswith("HARD_STOP") for e in events):
            status = "HARD_STOP"
        elif any(e.startswith("DECIDE_") for e in events):
            status = "ERROR"
        elif events:
            status = "EVENT"
        publish_dashboard(now, status, events, snap)

    return 0


if __name__ == "__main__":
    sys.exit(main())
