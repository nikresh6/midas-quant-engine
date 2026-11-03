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
        # Submission is not a fill. Holdings are reconstructed by the ledger.
        return {"status":"submitted", "symbol":symbol, "side":side, "qty":qty,
                "broker_order_id":str(result.get("id") or "")}
    except Exception:
        # Ambiguous broker POST: never blindly retry an identical market order.
        store.complete_paper_intent(client,"","unconfirmed")
        raise

def paper_cycle(now=None):
    """Fail closed until MiDAS-only fills and cash flows can be reconciled.

    The previous implementation derived a $1,000 sleeve drawdown from changes
    in total Alpaca account equity and recorded pending buys as positions.
    Other holdings, deposits, partial fills or cancelled orders could therefore
    contaminate risk limits. The new read-only ledger monitor must still be
    verified against production broker records before execution can resume.
    Do not permit new orders or autonomous exits on an unverified ledger.
    Existing paper positions, if any, require manual broker review.
    """
    if not enabled():
        return {"status":"disabled", "reason":"Explicit paper execution authorization required"}
    if os.getenv("MIDAS_PAPER_KILL_SWITCH","false").lower()=="true":
        return {"status":"blocked","reason":"Paper kill switch active; existing positions require manual review"}
    from .paper_policy import approval_valid, cycle
    store=Storage()
    approval=store.get_state('paper-execution:approval:v1')
    if not approval_valid(approval):
        return {"status":"blocked","reason":(
            "Reviewed paper release approval, independently verified reconciliation "
            "and price adjustments are required. Research never creates this approval.")}
    return cycle(Alpaca(),store,approval,now or datetime.now(timezone.utc))



def submit_limit_once(store, broker, order, day):
    """An intent records authorization, never a filled position."""
    client='midas-'+sha256(f"matched-paper-v1:{day}:{order['symbol']}:{order['side']}".encode()).hexdigest()[:32]
    if not store.claim_paper_intent(client,order['symbol'],order['side'],float(order['qty'])):
        return {'status':'already_submitted','client_order_id':client}
    try:
        result=broker.paper_limit_order(order['symbol'],order['side'],order['qty'],order['limit_price'],client)
        store.complete_paper_intent(client,str(result['id']),'submitted')
        return {'status':'submitted','symbol':order['symbol'],'side':order['side'],
                'broker_order_id':str(result['id'])}
    except Exception:
        store.complete_paper_intent(client,'','unconfirmed')
        raise
