#!/usr/bin/env python3
"""Read-only MetaTrader 5 check for Exness Bot (Boom). Never places, modifies, or closes orders."""
import os
import sys
import datetime as dt
import MetaTrader5 as mt5

EXPECTED_LOGIN = 223914937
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
    ok, src = attach_readonly()
    if not ok:
        print(f"MT5_ATTACH: FAILED ({src})")
        print("ACTION: Sign into MetaTrader 5 desktop (Exness Real #223914937) on this PC and re-run.")
        return 1

    try:
        info = mt5.account_info()
        if info is None:
            print(f"MT5_ATTACH: CONNECTED ({src}) BUT account_info() returned None: {mt5.last_error()}")
            return 1

        print(f"MT5_ATTACH: OK ({src})")
        print(
            f"ACCOUNT: login={info.login} (expected={EXPECTED_LOGIN}, match={info.login == EXPECTED_LOGIN}) "
            f"server={info.server} currency={info.currency} "
            f"balance={info.balance:.2f} equity={info.equity:.2f} "
            f"margin_free={info.margin_free:.2f} trade_allowed={info.trade_allowed}"
        )
        if info.equity < 14.0:
            print("HARD_STOP_WARNING: equity is below $14.00 hard stop!")

        positions = mt5.positions_get() or []
        print(f"OPEN_POSITIONS: {len(positions)}")
        for p in positions:
            side = "BUY" if p.type == mt5.POSITION_TYPE_BUY else "SELL"
            print(
                f"  ticket={p.ticket} sym={p.symbol} side={side} vol={p.volume} "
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
                f"  deal={d.ticket} pos={d.position_id} sym={d.symbol} vol={d.volume} "
                f"price={d.price} profit={d.profit:.2f} time={t}"
            )
    finally:
        mt5.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
