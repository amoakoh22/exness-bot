#!/usr/bin/env python3
"""Read-only MetaTrader 5 check for Exness Bot (Boom). Never places, modifies, or closes orders."""
import datetime as dt
import os
import sys
from pathlib import Path

import MetaTrader5 as mt5

BOOM_ROOT = Path(os.environ.get("BOOM_ROOT") or Path(__file__).resolve().parent)
if str(BOOM_ROOT) not in sys.path:
    sys.path.insert(0, str(BOOM_ROOT))
import security_utils

CANDIDATE_PATHS = [
    os.environ.get("EXNESS_MT5_TERMINAL_PATH"),
    r"C:\Program Files\MetaTrader 5 EXNESS\terminal64.exe",
    r"C:\Program Files\MetaTrader 5\terminal64.exe",
]


def attach_readonly():
    # Prefer attaching to an already-running, already-signed-in terminal with no credentials.
    if mt5.initialize():
        return True, "default"
    for p in CANDIDATE_PATHS:
        if p and os.path.exists(p):
            if mt5.initialize(path=p):
                return True, p
    return False, f"initialize failed: {mt5.last_error()}"


def main():
    show_balance = "--show-balance" in sys.argv
    raw_expected = os.environ.get("EXNESS_MT5_LOGIN", "").strip()
    expected_login = int(raw_expected) if raw_expected.isdigit() else None

    ok, src = attach_readonly()
    if not ok:
        print(security_utils.mask_text(f"MT5_ATTACH: FAILED ({src})"))
        print("ACTION: Sign into MetaTrader 5 desktop on this PC and re-run.")
        return 1

    try:
        info = mt5.account_info()
        if info is None:
            print(f"MT5_ATTACH: CONNECTED ({security_utils.mask_text(src)}) BUT account_info() returned None: {mt5.last_error()}")
            return 1

        match_str = str(info.login == expected_login) if expected_login is not None else "unset"
        exp_str = security_utils.mask_id(expected_login) if expected_login is not None else "unset"
        bal_str = f"{info.balance:.2f}" if show_balance else "hidden"
        eq_str = f"{info.equity:.2f}" if show_balance else "hidden"
        mf_str = f"{info.margin_free:.2f}" if show_balance else "hidden"

        print(f"MT5_ATTACH: OK ({security_utils.mask_text(src)})")
        print(
            f"ACCOUNT: login={security_utils.mask_id(info.login)} (expected={exp_str}, match={match_str}) "
            f"server={info.server} currency={info.currency} "
            f"balance={bal_str} equity={eq_str} "
            f"margin_free={mf_str} trade_allowed={info.trade_allowed}"
        )
        if info.equity < 14.0:
            print("HARD_STOP_WARNING: equity is below $14.00 hard stop!")

        positions = mt5.positions_get() or []
        print(f"OPEN_POSITIONS: {len(positions)}")
        for p in positions:
            side = "BUY" if p.type == mt5.POSITION_TYPE_BUY else "SELL"
            print(
                f"  ticket={security_utils.mask_id(p.ticket)} sym={p.symbol} side={side} vol={p.volume} "
                f"open={p.price_open} cur={p.price_current} sl={p.sl} tp={p.tp} profit={p.profit:.2f}"
            )

        now = dt.datetime.now(dt.timezone.utc)
        start = now - dt.timedelta(days=14)
        deals = mt5.history_deals_get(start, now) or []
        closes = [d for d in deals if d.entry == mt5.DEAL_ENTRY_OUT]
        print(f"RECENT_CLOSED_DEALS_14D: {len(closes)}")
        for d in closes[-10:]:
            t = dt.datetime.fromtimestamp(d.time, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            print(
                f"  deal={security_utils.mask_id(d.ticket)} pos={security_utils.mask_id(d.position_id)} "
                f"sym={d.symbol} vol={d.volume} price={d.price} profit={d.profit:.2f} time={t}"
            )
    finally:
        mt5.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
