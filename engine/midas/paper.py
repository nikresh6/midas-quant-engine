"""Paper-only portfolio controller. No live order URLs, no leverage, no shorting.

Execution requires both independent user flags, 60 real forward observations,
research validation and strict risk controls. It never liquidates manual holdings.
"""
from datetime import datetime, timezone
from hashlib import sha256
from zoneinfo import ZoneInfo
import os
from .alpaca import Alpaca
from .storage import Storage

def _enabled():
    return os.getenv("MIDAS_PAPER_ORDERS_ENABLED","false").lower() == "true" and \
           os.getenv("MIDAS_AUTO_PAPER_ENABLED","false").lower() == "true"

def paper_cycle(now=None):
    if not _enabled():
        return {"status": "disabled", "reason": "Both paper execution flags must be explicitly enabled"}
    now = now or datetime.now(timezone.utc)
    eastern = now.astimezone(ZoneInfo("America/New_York"))
    if eastern.weekday() >= 5 or not (10, 0) <= (eastern.hour,eastern.minute) < (15, 30):
        return {"status": "waiting", "reason": "Regular trading hours required"}
    broker = Alpaca()
    if not broker.clock().get("is_open"):
        return {"status": "waiting", "reason": "Alpaca reports market closed"}
    store = Storage()
    account = broker.account()
    if account.get("trading_blocked") or account.get("account_blocked"):
        return {"status": "blocked", "reason": "Broker restricts trading"}
    equity = float(account.get("equity") or 0)
    cash = float(account.get("cash") or 0)
    if equity <= 0 or cash < 0:
        return {"status": "blocked", "reason": "Invalid account or cash"}
    peak = max(equity, float(store.get_state("paper_peak_equity") or equity))
    store.set_state("paper_peak_equity", peak)
    drawdown = equity / peak - 1
    if drawdown <= -.08:
        return {"status": "blocked", "reason": "8% portfolio drawdown pause", "drawdown": drawdown}
    # This is a small sleeve within Alpaca's default $100k demo account.
    capital = min(equity, float(os.getenv("MIDAS_PAPER_CAPITAL_USD","1000")))
    if capital <= 0 or capital > equity:
        return {"status": "blocked", "reason": "Invalid paper capital"}
    holdings = {p["symbol"]:float(p["qty"]) for p in broker.positions() if float(p["qty"]) > 0}
    leaders = store.shadow_leaders(min_observations=60,limit=30)
    candidate = None
    for item in leaders:
        if not item["eligible_shadow"]:
            continue
        recent = store.latest_research_for(item["key"])
        if not recent or not recent.get("passed_research_gates"):
            continue
        # Reject stale signals and any unverified / unmatched research instrument.
        if recent.get("symbol") != item["symbol"]:
            continue
        signal_time = datetime.fromisoformat(item["latest_bar"].replace("Z","+00:00"))
        if (now - signal_time).total_seconds() > 4 * 86400:
            continue
        candidate = item
        break
    if not candidate:
        return {"status": "cash", "reason": "No strategy has passed both independent forward and OOS gates"}
    symbol = candidate["symbol"]
    owned = store.get_paper_position(symbol)
    current_qty = holdings.get(symbol,0)
    desired_long = candidate["signal"] > 0
    if desired_long and (owned or current_qty > 0):
        return {"status":"hold", "reason":"Position already exists", "symbol":symbol}
    if not desired_long and not owned:
        return {"status":"cash", "reason":"Strategy flat; no Midas-owned shares to sell"}
    side = "buy" if desired_long else "sell"
    if side == "buy":
        # Unowned manual positions are excluded; never use margin.
        gross_paper_value = sum(min(float(p["market_value"]), capital) for p in broker.positions()
                                if p["symbol"] in ("SPY","QQQ","IWM","TLT","GLD"))
        if gross_paper_value >= capital * .60:
            return {"status":"blocked", "reason":"60% aggregate exposure limit"}
        price = float(broker.latest_trade(symbol))
        budget = min(capital * .20, capital * .60 - gross_paper_value, cash * .95)
        if price <= 0 or budget < 2:
            return {"status":"blocked", "reason":"Insufficient confirmed quote or budget"}
        qty = round(budget / price,6)
    else:
        qty = min(float(owned["qty"]),current_qty)
        if qty <= 0:
            return {"status":"blocked", "reason":"Midas-owned quantity unavailable"}
    date = eastern.strftime("%Y%m%d")
    client = "midas-" + sha256(f"{date}:{symbol}:{candidate['key']}:{side}".encode()).hexdigest()[:32]
    if not store.claim_paper_intent(client,symbol,side,qty):
        return {"status":"already_submitted","client_order_id":client}
    try:
        order = broker.paper_order(symbol,side,qty,client)
        store.complete_paper_intent(client, str(order.get("id") or ""), "submitted")
        if side == "buy":
            store.save_paper_position(symbol,qty,candidate["key"])
        else:
            store.save_paper_position(symbol,0,None)
        return {"status":"submitted","symbol":symbol,"side":side,"qty":qty,
                "broker_order_id":str(order.get("id") or "")}
    except Exception:
        # Fail closed: ambiguous POST failure is never blindly retried.
        store.complete_paper_intent(client,"","unconfirmed")
        raise
