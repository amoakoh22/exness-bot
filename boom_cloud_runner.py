#!/usr/bin/env python3
"""Autonomous 24/7 Exness Bot (Boom) cloud runner using MetaApi REST API v1.

Runs 100% on Linux / GitHub Actions with zero dependency on Windows or local MT5 desktop.
Implements AGENTS.md + automations/boom-247-trading.md deterministically:
- Authenticates to MetaApi REST API v1 via METAAPI_TOKEN + METAAPI_ACCOUNT_ID env vars
- Strips all live secrets from child subprocesses via security_utils.sanitized_env()
- Verifies account login against EXNESS_MT5_LOGIN (when set) before any trading action
- Journals newly closed positions from MetaApi deal history -> trade_journal.jsonl + learn.py
- Enforces $14 hard stop equity, max 2 open positions on different symbols, 0.01 lots, <= $2 risk
- Runs decide.py -> place_levels.py pre-trade check -> MetaApi market order (with 1 retry)
  -> post-fill STOPFIX POSITION_MODIFY SL/TP correction
- Masks account IDs, tokens, tickets, balances, paths, and secret URLs in all logs
- Sends ~07:10 Africa/Accra (UTC+0) daily summary with balance reconciliation
- Optional ntfy push (NTFY_TOPIC) and dead-man switch ping (HC_PING_URL); QUIET on no-change runs.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess  # nosec B404
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

BOOM_ROOT = Path(os.environ.get("BOOM_ROOT") or Path(__file__).resolve().parent)
if str(BOOM_ROOT) not in sys.path:
    sys.path.insert(0, str(BOOM_ROOT))
import security_utils

RESEARCH = BOOM_ROOT / "research"
LOGS = BOOM_ROOT / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

HARD_STOP_EQUITY = 14.0
MAX_OPEN_SLOTS = 2
LOTS = 0.01
DEFAULT_METAAPI_REGION = "london"


def expected_login_id() -> int:
    raw = os.environ.get("EXNESS_MT5_LOGIN", "").strip()
    return int(raw) if raw.isdigit() else 0


def log(msg: str) -> None:
    ts = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    masked = security_utils.mask_text(msg, mask_balance=True)
    line = "\n".join(f"[{ts}] {part}" if i == 0 else part for i, part in enumerate(masked.splitlines() or [""]))
    print(line, flush=True)
    with open(LOGS / "boom_cloud_runner.log", "a", encoding="utf-8") as f:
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


def ping_healthcheck() -> None:
    url = os.environ.get("HC_PING_URL", "").strip()
    if not url:
        return
    try:
        req = urllib.request.Request(url, method="GET")
        security_utils.https_urlopen(req, timeout=10)
    except Exception as ex:
        err_msg = security_utils.mask_text(str(ex), extra_secrets=(url,))
        log(f"HC_WARN: {err_msg}")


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


def strip_suffix(sym: str) -> str:
    return sym[:-1] if sym.endswith("m") and len(sym) > 4 else sym


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path: Path, data: Any) -> None:
    security_utils.atomic_write_text(path, json.dumps(data, indent=1))


def parse_iso_utc(raw: str | None) -> dt.datetime:
    if not raw:
        return dt.datetime.now(dt.timezone.utc)
    s = str(raw).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(s)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)
    except Exception:
        return dt.datetime.now(dt.timezone.utc)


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


class MetaApiError(RuntimeError):
    """Sanitized MetaApi REST API error."""


class MetaApiClient:
    """Minimal HTTPS-only MetaApi Client REST API v1 wrapper."""

    def __init__(
        self,
        token: str,
        account_id: str,
        region: str = DEFAULT_METAAPI_REGION,
        base_url: str | None = None,
    ) -> None:
        self.token = token.strip()
        self.account_id = account_id.strip()
        if not self.token or not self.account_id:
            raise MetaApiError("METAAPI_TOKEN and METAAPI_ACCOUNT_ID are required")
        if base_url and base_url.strip():
            self.base_url = base_url.strip().rstrip("/")
        else:
            clean_region = re.sub(r"[^a-z0-9-]", "", (region or DEFAULT_METAAPI_REGION).strip().lower())
            if not clean_region:
                clean_region = DEFAULT_METAAPI_REGION
            self.base_url = f"https://mt-client-api-v1.{clean_region}.agiliumtrade.ai"
        if urllib.parse.urlparse(self.base_url).scheme.lower() != "https":
            raise MetaApiError("METAAPI_BASE_URL must use https://")
        self._symbols_cache: set[str] | None = None

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None, timeout: int = 25) -> Any:
        url = f"{self.base_url}{path}"
        headers = {
            "Accept": "application/json",
            "auth-token": self.token,
        }
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode("utf-8")

        last_err: Exception | None = None
        for attempt in range(2):
            try:
                req = urllib.request.Request(url, data=data, headers=headers, method=method)
                raw = security_utils.https_urlopen(req, timeout=timeout)
                return json.loads(raw.decode("utf-8")) if raw else {}
            except urllib.error.HTTPError as ex:
                body = ""
                try:
                    body = ex.read(2048).decode("utf-8", errors="replace")
                except Exception:
                    body = ""
                last_err = MetaApiError(f"HTTP {ex.code} on {method} {path}: {body[:200]}")
                if ex.code in (429, 500, 502, 503, 504) and attempt == 0:
                    time.sleep(2)
                    continue
                break
            except Exception as ex:
                last_err = MetaApiError(f"{type(ex).__name__} on {method} {path}: {ex}")
                if attempt == 0:
                    time.sleep(2)
                    continue
                break

        safe_msg = security_utils.mask_text(
            str(last_err or "unknown MetaApi error"),
            extra_secrets=(self.token, self.account_id),
        )
        raise MetaApiError(safe_msg)

    def _acct_prefix(self) -> str:
        return f"/users/current/accounts/{urllib.parse.quote(self.account_id, safe='')}"

    def account_information(self, refresh: bool = True) -> dict[str, Any]:
        q = "?refreshTerminalState=true" if refresh else ""
        return self._request("GET", f"{self._acct_prefix()}/account-information{q}")

    def positions(self, refresh: bool = True) -> list[dict[str, Any]]:
        q = "?refreshTerminalState=true" if refresh else ""
        res = self._request("GET", f"{self._acct_prefix()}/positions{q}")
        return res if isinstance(res, list) else []

    def history_deals(self, start_dt: dt.datetime, end_dt: dt.datetime) -> list[dict[str, Any]]:
        s_iso = urllib.parse.quote(start_dt.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"), safe="")
        e_iso = urllib.parse.quote(end_dt.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"), safe="")
        res = self._request("GET", f"{self._acct_prefix()}/history-deals/time/{s_iso}/{e_iso}?limit=1000")
        return res if isinstance(res, list) else []

    def symbols(self) -> set[str]:
        if self._symbols_cache is None:
            res = self._request("GET", f"{self._acct_prefix()}/symbols")
            self._symbols_cache = set(res) if isinstance(res, list) else set()
        return self._symbols_cache

    def current_price(self, broker_sym: str) -> tuple[float | None, float | None]:
        sym_q = urllib.parse.quote(broker_sym, safe="")
        for attempt in range(2):
            try:
                res = self._request("GET", f"{self._acct_prefix()}/symbols/{sym_q}/current-price")
                bid = float(res.get("bid") or 0)
                ask = float(res.get("ask") or 0)
                if bid > 0 and ask > 0:
                    return bid, ask
            except MetaApiError:
                if attempt == 0:
                    time.sleep(1.5)
                    continue
                return None, None
            if attempt == 0:
                time.sleep(1.5)
        return None, None

    def resolve_broker_symbol(self, sym: str) -> str | None:
        try:
            avail = self.symbols()
        except MetaApiError:
            avail = set()
        if avail:
            for candidate in (f"{sym}m", sym):
                if candidate in avail:
                    return candidate
            return None
        for candidate in (f"{sym}m", sym):
            bid, ask = self.current_price(candidate)
            if bid is not None and ask is not None:
                return candidate
        return None

    def market_order(
        self,
        broker_sym: str,
        side: str,
        volume: float,
        sl: float,
        tp: float,
        comment: str,
    ) -> dict[str, Any]:
        action_type = "ORDER_TYPE_BUY" if side == "BUY" else "ORDER_TYPE_SELL"
        payload = {
            "actionType": action_type,
            "symbol": broker_sym,
            "volume": volume,
            "stopLoss": sl,
            "takeProfit": tp,
            "comment": comment,
        }
        return self._request("POST", f"{self._acct_prefix()}/trade", payload=payload, timeout=30)

    def modify_position(self, position_id: str, sl: float, tp: float) -> dict[str, Any]:
        payload = {
            "actionType": "POSITION_MODIFY",
            "positionId": str(position_id),
            "stopLoss": sl,
            "takeProfit": tp,
        }
        return self._request("POST", f"{self._acct_prefix()}/trade", payload=payload, timeout=30)


def trade_succeeded(res: dict[str, Any] | None) -> bool:
    if not isinstance(res, dict):
        return False
    return res.get("numericCode") == 10009 or res.get("stringCode") == "TRADE_RETCODE_DONE"


def sync_journal(client: MetaApiClient, dry_run: bool) -> list[str]:
    jpath = RESEARCH / "trade_journal.jsonl"
    opath = RESEARCH / "open_reasons.json"
    open_reasons = load_json(opath, {})

    existing_tickets: set[str] = set()
    rows: list[dict[str, Any]] = []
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
    deals = client.history_deals(now - dt.timedelta(days=20), now)
    by_pos: dict[str, list[dict[str, Any]]] = {}
    for d in deals:
        pid = d.get("positionId")
        if pid:
            by_pos.setdefault(str(pid), []).append(d)

    closed_msgs: list[str] = []
    appended = 0
    for pos_id, pdeals in sorted(by_pos.items(), key=lambda kv: max(parse_iso_utc(x.get("time")) for x in kv[1])):
        ins = [d for d in pdeals if d.get("entryType") == "DEAL_ENTRY_IN"]
        outs = [d for d in pdeals if d.get("entryType") in ("DEAL_ENTRY_OUT", "DEAL_ENTRY_INOUT", "DEAL_ENTRY_OUT_BY")]
        if not ins or not outs:
            continue
        tid = str(pos_id)
        if tid in existing_tickets:
            continue
        din, dout = ins[0], outs[-1]
        sym = strip_suffix(str(dout.get("symbol") or din.get("symbol") or ""))
        side = "BUY" if din.get("type") == "DEAL_TYPE_BUY" else "SELL"
        open_price = float(din.get("price") or 0)
        close_price = float(dout.get("price") or 0)
        pnl = round(
            sum(
                float(d.get("profit") or 0) + float(d.get("swap") or 0) + float(d.get("commission") or 0)
                for d in pdeals
            ),
            2,
        )
        dup = any(
            r.get("sym") == sym
            and r.get("side") == side
            and abs(float(r.get("open", 0)) - open_price) < 1e-4
            and abs(float(r.get("pnl", 0)) - pnl) < 0.05
            for r in rows
        )
        if dup:
            continue

        meta = open_reasons.get(tid, {})
        play = meta.get("play", "unknown")
        t_in = parse_iso_utc(din.get("time")).strftime("%Y-%m-%dT%H:%M:%SZ")
        t_out = parse_iso_utc(dout.get("time")).strftime("%Y-%m-%d %H:%M GMT")
        orig_sl = meta.get("orig_sl") or meta.get("sl") or "?"
        orig_tp = meta.get("orig_tp") or meta.get("tp") or "?"
        res_str = "win" if pnl >= 0 else "loss"
        note = f"ticket {tid} entry {t_in} orig SL {orig_sl} TP {orig_tp}; closed {t_out}"

        if dry_run:
            closed_msgs.append(
                f"WOULD_JOURNAL: {sym} {side} {play} open={open_price} close={close_price} pnl={pnl:+.2f} {res_str}"
            )
        else:
            subprocess.run(  # nosec B603
                [
                    sys.executable,
                    str(BOOM_ROOT / "journal_append.py"),
                    sym,
                    side,
                    play,
                    str(open_price),
                    str(close_price),
                    str(pnl),
                    res_str,
                    note,
                ],
                check=True,
                cwd=str(BOOM_ROOT),
                env=security_utils.sanitized_env(),
            )
            appended += 1
            closed_msgs.append(f"CLOSE {sym} {side} {play} open={open_price} close={close_price} pnl={pnl:+.2f} ({res_str})")

    if appended > 0 and not dry_run:
        subprocess.run(  # nosec B603
            [sys.executable, str(BOOM_ROOT / "learn.py")],
            check=True,
            cwd=str(BOOM_ROOT),
            env=security_utils.sanitized_env(),
        )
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
        save_json(
            state_path,
            {"last_date": today, "last_ts": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "last_balance": balance},
        )
    return summary


def execute_take(client: MetaApiClient, take: dict[str, Any], dry_run: bool) -> str | None:
    import place_levels

    sym = take["sym"]
    broker_sym = client.resolve_broker_symbol(sym)
    if not broker_sym:
        log(f"SKIP {sym}: broker symbol not found in MetaApi")
        return None

    bid, ask = client.current_price(broker_sym)
    if bid is None or ask is None:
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
        return (
            f"WOULD_OPEN {sym} ({broker_sym}) {out['side']} {out['play']} 0.01 "
            f"ref={out['ref']} sl={out['sl']} tp={out['tp']} risk=${out['risk_usd']:.2f}"
        )

    sl = float(out["sl"])
    tp = float(out["tp"])
    if LOTS != 0.01 or sl <= 0 or tp <= 0 or out["side"] not in ("BUY", "SELL"):
        log(f"SAFETY_CANCEL {sym}: invalid order params lots={LOTS} side={out['side']} sl={sl} tp={tp}")
        return None

    comment = f"boom:{out['play'][:16]}"
    try:
        res = client.market_order(broker_sym, out["side"], LOTS, sl, tp, comment)
    except MetaApiError as ex:
        res = {"stringCode": "METAAPI_ERR", "message": str(ex)}

    if not trade_succeeded(res):
        log(f"ORDER_RETRY {sym}: first attempt failed ({res.get('numericCode')} {res.get('stringCode')} {res.get('message', '')})")
        time.sleep(2)
        bid2, ask2 = client.current_price(broker_sym)
        if bid2 is None or ask2 is None:
            return f"ORDER_FAILED {sym} ({out['side']} {out['play']}): no tick on retry"
        out2, why2 = place_levels.levels(take, bid2, ask2)
        if out2 is None or why2:
            return f"ORDER_ABORTED_ON_RETRY {sym}: {'; '.join(why2)}"
        if out2["risk_usd"] > 2.0:
            return f"ORDER_ABORTED_ON_RETRY {sym}: risk ${out2['risk_usd']:.2f} > $2.00"
        bid, ask, out = bid2, ask2, out2
        sl, tp = float(out["sl"]), float(out["tp"])
        try:
            res = client.market_order(broker_sym, out["side"], LOTS, sl, tp, comment)
        except MetaApiError as ex:
            return f"ORDER_FAILED {sym} ({out['side']} {out['play']}): {ex}"
        if not trade_succeeded(res):
            return (
                f"ORDER_FAILED {sym} ({out['side']} {out['play']}): "
                f"code={res.get('numericCode')} {res.get('stringCode', '')} {res.get('message', '')}"
            )

    # Confirm filled position & apply post-fill STOPFIX SL/TP correction
    positions = [p for p in client.positions(refresh=True) if p.get("symbol") == broker_sym]
    pos = positions[-1] if positions else None
    ticket = str((pos or {}).get("id") or res.get("positionId") or res.get("orderId") or "")
    fill_price = float((pos or {}).get("openPrice") or (ask if out["side"] == "BUY" else bid))

    mod_out, _ = place_levels.levels(take, bid, ask, fill=fill_price)
    final_sl = float(mod_out["sl"]) if mod_out else sl
    final_tp = float(mod_out["tp"]) if mod_out else tp

    pos_sl = float((pos or {}).get("stopLoss") or 0)
    pos_tp = float((pos or {}).get("takeProfit") or 0)
    if pos and (abs(pos_sl - final_sl) > 1e-6 or abs(pos_tp - final_tp) > 1e-6 or pos_sl == 0 or pos_tp == 0):
        try:
            mres = client.modify_position(str(pos["id"]), final_sl, final_tp)
            if trade_succeeded(mres):
                log(f"STOPFIX_MODIFIED ticket={ticket}: sl={final_sl} tp={final_tp}")
            else:
                log(f"MODIFY_WARN ticket={ticket}: {mres.get('numericCode')} {mres.get('stringCode', '')}")
        except MetaApiError as ex:
            log(f"MODIFY_WARN ticket={ticket}: {ex}")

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


def main() -> int:
    parser = argparse.ArgumentParser(description="Exness Bot (Boom) 24/7 Cloud Runner (MetaApi REST API)")
    parser.add_argument("--dry-run", action="store_true", help="Run full pipeline without placing orders or mutating journal")
    parser.add_argument("--ignore-hours", action="store_true", help="Bypass FX market-hours schedule check")
    args = parser.parse_args()

    os.environ["BOOM_ROOT"] = str(BOOM_ROOT)
    if str(BOOM_ROOT) not in sys.path:
        sys.path.insert(0, str(BOOM_ROOT))
    load_dotenv(BOOM_ROOT / ".env")

    now = dt.datetime.now(dt.timezone.utc)
    if not args.ignore_hours and not in_fx_market_hours(now):
        log("MARKET_CLOSED (outside Mon-Thu, Fri 00-21, Sun 21-23 UTC); QUIET")
        return 0

    token = os.environ.get("METAAPI_TOKEN", "").strip()
    account_id = os.environ.get("METAAPI_ACCOUNT_ID", "").strip()
    region = os.environ.get("METAAPI_REGION", DEFAULT_METAAPI_REGION).strip() or DEFAULT_METAAPI_REGION
    base_url = os.environ.get("METAAPI_BASE_URL", "").strip() or None

    try:
        client = MetaApiClient(token=token, account_id=account_id, region=region, base_url=base_url)
        info = client.account_information(refresh=True)
    except MetaApiError as ex:
        msg = f"HUMAN_NEEDED: MetaApi connection failed ({ex}). Check MetaApi deployment / credentials."
        log(msg)
        notify("Exness Bot Cloud: Connection issue", msg)
        return 1

    exp_login = expected_login_id()
    acct_login = int(info.get("login") or 0)
    if exp_login and acct_login != exp_login:
        msg = (
            f"HUMAN_NEEDED: MetaApi account mismatch "
            f"(got #{security_utils.mask_id(acct_login)}, expected #{security_utils.mask_id(exp_login)})."
        )
        log(msg)
        notify("Exness Bot Cloud: Wrong account", msg)
        return 1

    balance = float(info.get("balance") or 0)
    equity = float(info.get("equity") or 0)
    positions = client.positions(refresh=True)
    open_syms = {strip_suffix(str(p.get("symbol") or "")) for p in positions}
    log(f"ACCOUNT bal=${balance:.2f} eq=${equity:.2f} open={len(positions)} ({sorted(open_syms) or '-'})")

    events: list[str] = []
    events.extend(sync_journal(client, args.dry_run))

    if equity < HARD_STOP_EQUITY:
        msg = f"HARD_STOP: Equity ${equity:.2f} < ${HARD_STOP_EQUITY:.2f}. Trading halted; no new orders."
        log(msg)
        events.append(msg)
    else:
        gate = load_json(RESEARCH / "ENTRY_GATE.json", {"enabled": False})
        if not gate.get("enabled", False):
            log("ENTRY_GATE disabled; skipping new entries.")
        elif len(positions) >= MAX_OPEN_SLOTS:
            log(f"Slots full ({len(positions)}/{MAX_OPEN_SLOTS}); skipping new entries.")
        else:
            try:
                proc = subprocess.run(  # nosec B603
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
                        if len(open_syms) >= MAX_OPEN_SLOTS:
                            break
                        if t["sym"] in open_syms:
                            log(f"SKIP {t['sym']}: already open")
                            continue
                        ev = execute_take(client, t, args.dry_run)
                        if ev:
                            events.append(ev)
                            if ev.startswith("OPEN ") or ev.startswith("WOULD_OPEN "):
                                open_syms.add(t["sym"])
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
        ping_healthcheck()

    return 0


if __name__ == "__main__":
    sys.exit(main())
