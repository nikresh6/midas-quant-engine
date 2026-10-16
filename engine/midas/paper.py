"""Evidence-gated Alpaca PAPER orders only, with idempotency and safe exits.

Explicit dual opt-in is required. The controller cannot access live-money URLs.
No strategy is eligible before 60 real forward observations and OOS validation.
"""
from datetime import datetime, timezone
from hashlib import sha256
from zoneinfo import ZoneInfo
import os
from .alpaca import Alpaca
from .storage import Storage

def enabled():
    return (os.getenv("MIDAS_PAPER_ORDERS_ENABLED","false").lower() == "true" and
            os.getenv("MIDAS_AUTO_PAPER_ENABLED","false").lower() == "true")

def submit_once(store, broker, symbol, side, qty, strategy_key, day):
    # Never place another order while a prior order is still in-flight.
    pending = {"new","accepted","pending_new","partially_filled","accepted_for_bidding"}
    if any(o.get("symbol") == symbol and o.get("status") in pending
           for o in broker.orders()):
        return {"status":"pending_broker_order", "symbol":symbol}
    client = "midas-" + sha256(f"{day}:{symbol}:{strategy_key}:{side}".encode()).hexdigest()[:32]
    if not store.claim_paper_intent(client,symbol,side,qty):
        return {"status":"already_submitted", "client_order_id":client}
    try:
        result = broker.paper_order(symbol,side,qty,client)
        store.complete_paper_intent(client,str(result.get("id") or ""),"submitted")
        if side == "buy":
            # Requested maximum, not a fabricated filled quantity. Broker positions
            # remain the source of truth for any subsequent sell.
            store.save_paper_position(symbol,qty,strategy_key)
        return {"status":"submitted", "symbol":symbol, "side":side, "qty":qty,
                "broker_order_id":str(result.get("id") or "")}
    except Exception:
        # Ambiguous broker POST: never blindly retry an identical market order.
        store.complete_paper_intent(client,"","unconfirmed")
        raise

def paper_cycle(now=None):
    if not enabled():
        return {"status":"disabled", "reason":"Explicit paper execution authorization required"}
    now = now or datetime.now(timezone.utc)
    et = now.astimezone(ZoneInfo("America/New_York"))
    if et.weekday() >= 5 or not (10,0) <= (et.hour,et.minute) < (15,30):
        return {"status":"waiting", "reason":"Regular session required"}
    broker, store = Alpaca(), Storage()
    if not broker.clock().get("is_open"):
        return {"status":"waiting", "reason":"Broker reports closed"}
    account = broker.account()
    if account.get("trading_blocked") or account.get("account_blocked"):
        return {"status":"blocked","reason":"Broker restriction"}
    equity, cash = float(account.get("equity") or 0),float(account.get("cash") or 0)
    if equity <= 0 or cash < 0:
        return {"status":"blocked","reason":"Invalid broker balances"}
    capital = min(equity,float(os.getenv("MIDAS_PAPER_CAPITAL_USD","1000")),1000.0)
    if not 0 < capital <= equity:
        return {"status":"blocked","reason":"Invalid paper capital"}
    baseline = store.get_state("paper_baseline_equity")
    if baseline is None:
        baseline = equity
        store.set_state("paper_baseline_equity",equity)
    # $1k sleeve risk: changes in account equity relative to start, NOT a
    # percent of the broker's unrelated $100k demo account balance.
    sleeve_equity = capital + equity - float(baseline)
    peak = max(float(store.get_state("paper_peak_sleeve") or capital),sleeve_equity)
    store.set_state("paper_peak_sleeve",peak)
    drawdown = (sleeve_equity / peak - 1) if peak > 0 else -1.
    kill = os.getenv("MIDAS_PAPER_KILL_SWITCH","false").lower() == "true"
    current = {p["symbol"]:float(p["qty"]) for p in broker.positions() if float(p["qty"]) > 0}
    own = store.paper_positions()
    leaders = store.get_state("shadow_leaders") or []
    by_key = {x["key"]:x for x in leaders}
    # Paper holdings must be actively monitored even if a strategy is demoted.
    for position in own:
        symbol = position["symbol"]
        held = current.get(symbol,0)
        if held <= 0:
            store.save_paper_position(symbol,0,None)
            continue
        candidate = by_key.get(position["strategy_key"])
        disqualified = (not candidate or not candidate["eligible_shadow"] or
                        candidate["signal"] <= 0 or
                        (now - datetime.fromisoformat(candidate["latest_bar"].replace("Z","+00:00"))).total_seconds() > 4*86400)
        if kill or drawdown <= -.10 or disqualified:
            return submit_once(store,broker,symbol,"sell",
                               round(min(position["qty"],held),6),
                               position["strategy_key"],et.strftime("%Y%m%d"))
    if kill:
        return {"status":"blocked","reason":"Emergency stop: no new buys"}
    if drawdown <= -.08:
        return {"status":"blocked","reason":"8% sleeve drawdown: new risk paused",
                "drawdown":round(drawdown,4)}
    # An unmanaged position contaminates sleeve accounting, so don't expand risk.
    if any(symbol not in {p["symbol"] for p in own} for symbol in current):
        return {"status":"blocked","reason":"Manual broker positions exist; review before new Midas orders"}
    champion = None
    for item in leaders:
        if not item["eligible_shadow"] or item["signal"] <= 0:
            continue
        research = store.latest_research_for(item["key"])
        if (not research or not research.get("passed_research_gates") or
                research.get("period") != "daily" or
                research.get("robustness",{}).get("simulations") != 10000):
            continue
        if research.get("symbol") != item["symbol"]:
            continue
        asof = datetime.fromisoformat(item["latest_bar"].replace("Z","+00:00"))
        if (now - asof).total_seconds() > 4 * 86400:
            continue
        if current.get(item["symbol"],0)>0 or store.get_paper_position(item["symbol"]):
            continue
        champion=item
        break
    if not champion:
        return {"status":"cash","reason":"No verified strategy has cleared both OOS and 60-session gates"}
    symbol = champion["symbol"]
    if current.get(symbol,0)>0 or store.get_paper_position(symbol):
        return {"status":"hold","symbol":symbol}
    gross = sum(float(p["market_value"]) for p in broker.positions())
    if gross >= .60 * capital:
        return {"status":"blocked","reason":"60% maximum allocated paper sleeve"}
    quote = broker.latest_trade(symbol)
    budget = min(.20*capital,.60*capital-gross,cash*.95)
    if quote <= 0 or budget < 2:
        return {"status":"blocked","reason":"Insufficient verified buying capacity"}
    qty = round(budget / (quote * 1.01), 6)
    if qty <= 0:
        return {"status":"blocked","reason":"Below minimum execution quantity"}
    return submit_once(store,broker,symbol,"buy",qty,champion["key"],
                       et.strftime("%Y%m%d"))
