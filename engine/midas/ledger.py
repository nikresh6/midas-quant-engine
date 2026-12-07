"""Rebuild the capped paper sleeve from broker evidence, never account equity.

Read-only reconciliation. It cannot authorize orders or clear the execution freeze.
"""
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
CAP=Decimal('1000')
TERMINAL={'filled','canceled','expired','rejected'}
def amount(value, positive=False):
    try: v=Decimal(str(value))
    except (InvalidOperation, ValueError): raise ValueError('Invalid broker numeric value')
    if not v.is_finite() or (positive and v<=0): raise ValueError('Invalid broker amount')
    return v

def reconcile(intents, orders, activities, positions):
    clients={i['client_id']:i for i in intents}
    if len(clients)!=len(intents): raise ValueError('Duplicate intent ID')
    owned_symbols={i['symbol'] for i in intents}
    mapped={}
    for o in orders:
        client=o.get('client_order_id')
        if client not in clients: raise ValueError('Unexpected order returned for intent')
        i=clients[client]
        if o['symbol']!=i['symbol'] or o['side']!=i['side']:
            raise ValueError('Order does not match recorded intent')
        if i.get('broker_id') and i['broker_id']!=o['id']:
            raise ValueError('Broker order ID mismatch')
        if amount(o['qty'],True)!=amount(i['qty'],True):
            raise ValueError('Order quantity differs from intent')
        if o['id'] in mapped: raise ValueError('Duplicate broker order')
        mapped[o['id']]=o
    if {o['client_order_id'] for o in mapped.values()}!=set(clients):
        raise ValueError('Unresolved broker intent')
    cash=CAP; holdings={}; seen={}; filled={k:Decimal(0) for k in mapped}
    for a in sorted(activities,key=lambda x:(x.get('transaction_time') or x.get('date') or '',x['id'])):
        if a['id'] in seen:
            if seen[a['id']]!=a: raise ValueError('Conflicting broker activity')
            continue
        seen[a['id']]=a
        typ=a.get('activity_type')
        if typ=='FILL':
            oid=a.get('order_id')
            if oid not in mapped:
                if a.get('symbol') in owned_symbols:
                    raise ValueError('External trading overlaps sleeve symbol')
                continue
            o=mapped[oid];sym=o['symbol']
            if a.get('symbol')!=sym or a.get('side')!=o['side']:
                raise ValueError('Fill metadata mismatch')
            qty=amount(a['qty'],True);price=amount(a['price'],True)
            filled[oid]+=qty
            if filled[oid]>amount(o['qty'],True): raise ValueError('Overfilled order')
            if o['side']=='buy':
                cash-=qty*price;holdings[sym]=holdings.get(sym,Decimal(0))+qty
            elif o['side']=='sell':
                holdings[sym]=holdings.get(sym,Decimal(0))-qty;cash+=qty*price
            else: raise ValueError('Short or unsupported side')
            if cash<0 or holdings[sym]<0: raise ValueError('Cash or no-short limit violated')
        elif a.get('symbol') in owned_symbols:
            if typ!='DIV': raise ValueError('Unsupported sleeve corporate action or cash flow')
            # Payment-date holdings do not prove ex-date entitlement. The
            # activity alone cannot allocate a mixed-account dividend to this
            # sleeve. Block until entitlement-level reconciliation is built.
            raise ValueError('Dividend ownership requires verified entitlement evidence')
        elif typ not in ('CSD','CSW','DIV'):
            # Account-level fees without ownership attribution cannot be silently ignored.
            raise ValueError('Unattributed account activity requires review (type: '+
                             (typ if isinstance(typ,str) and typ.isascii() and typ.isalnum() and len(typ)<=24 else 'unknown')+')')
    for oid,o in mapped.items():
        if filled[oid]!=amount(o.get('filled_qty',0)): raise ValueError('Missing or stale fill activities')
    broker={p['symbol']:p for p in positions}
    if len(broker)!=len(positions): raise ValueError('Duplicate position')
    equity=cash
    for sym in owned_symbols:
        qty=holdings.get(sym,Decimal(0))
        b=broker.get(sym)
        actual=amount(b['qty']) if b else Decimal(0)
        if actual!=qty: raise ValueError('Broker position differs from owned fills')
        if qty:
            equity+=qty*amount(b['current_price'],True)
    pending=[o['id'] for o in mapped.values() if o['status'] not in TERMINAL]
    return {'status':'reconciled','capital_cap':float(CAP),'cash':float(cash),
            'equity':float(equity),'positions':{k:float(v) for k,v in holdings.items() if v},
            'pending_orders':pending,'order_count':len(mapped),
            'source':'Broker fill activities and attributable dividends',
            'execution_authorized':False}

def monitor(broker, store, now=None):
    now=now or datetime.now(timezone.utc)
    try:
        intents=store.paper_intents()
        clients={i['client_id'] for i in intents}
        if any(o.get('client_order_id') not in clients for o in broker.open_orders()):
            raise ValueError('Unowned open broker order requires review')
        orders=[broker.order_by_client_id(i['client_id']) for i in intents]
        result=reconcile(intents,orders,broker.account_activities(),broker.positions())
        # A failed/restarted monitor must not reset a previously observed high water mark.
        peak=store.advance_paper_peak(result['equity'])
        dd=result['equity']/peak-1
        result.update(observed_peak=peak,drawdown=dd,
                      risk_scale=0. if dd<=-.10 else .5 if dd<=-.08 else 1.,
                      valuation_kind='Broker current marks, not an intraday high-water guarantee')
    except Exception as exc:
        result={'status':'blocked','reason':type(exc).__name__+': '+str(exc)[:180],
                'execution_authorized':False}
    if result['status']=='blocked':
        result['next_action']='Review the paper account activity type and ownership in Alpaca; do not approve execution until attribution is verified.'
    result['checked_at']=now.isoformat()
    store.set_state('paper-reconciliation:latest',result)
    return result

