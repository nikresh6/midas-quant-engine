"""Corporate action accounting for simulated funds only.

Alpaca market-data corporate actions are keyed by process date, which can
lag the effective date. Never guess entitlement or retrospectively rewrite a
fill or NAV. Unsupported or ambiguous actions block the affected fund.
"""
from copy import deepcopy
from datetime import date,timedelta
from math import isfinite

SUPPORTED={'cash_dividends','capital_gains_distributions','forward_splits','reverse_splits'}

def number(value):
    if isinstance(value,bool):raise ValueError('Invalid corporate action amount')
    result=float(value)
    if not isfinite(result) or result<=0:raise ValueError('Invalid corporate action amount')
    return result

def iso(value):
    if not isinstance(value,str):raise ValueError('Missing corporate action date')
    return date.fromisoformat(value).isoformat()

def relevant_symbols(fund,session):
    cutoff=str(date.fromisoformat(session)-timedelta(days=90))
    return set(fund.get('positions',{}))|set(fund.get('pending',{}))|{
        t['symbol'] for t in fund.get('trades',[]) if t.get('session','')>=cutoff
    }

def fetch_actions(broker,symbols,session):
    if not symbols:return []
    start=str(date.fromisoformat(session)-timedelta(days=90))
    token=None;seen=set();actions=[]
    for _ in range(3):
        params={'symbols':','.join(sorted(symbols)),'start':start,'end':session,
                'data_quality':'all','limit':1000,'sort':'asc'}
        if token:params['page_token']=token
        payload=broker.get('/v1/corporate-actions',data=True,params=params)
        groups=payload.get('corporate_actions')
        if not isinstance(groups,dict):raise ValueError('Invalid corporate action response')
        for kind,rows in groups.items():
            if not isinstance(rows,list):raise ValueError('Invalid corporate action group')
            for row in rows:
                if not isinstance(row,dict):raise ValueError('Invalid corporate action record')
                actions.append((kind,row))
        token=payload.get('next_page_token')
        if not token:return actions
        if token in seen:raise ValueError('Repeated corporate action page')
        seen.add(token)
    raise ValueError('Incomplete corporate action response')

def event_symbol(row):
    return row.get('symbol') or row.get('old_symbol') or row.get('source_symbol') or row.get('acquiree_symbol')

def entitled(fund,symbol,ex,session,calendar):
    # A purchase at the ex-date open does not earn the distribution.
    prior=[d for d in calendar if d<ex]
    prior_session=max(prior) if prior else None
    if ex==session:
        pos=fund.get('positions',{}).get(symbol)
        if pos and pos['entry_session']<ex:
            if fund.get('last_session')!=prior_session:
                raise ValueError('Prior-session holdings not verified')
            return number(pos['qty'])
        return 0.
    snapshots=fund.get('entitlement_snapshots',{})
    if prior_session and prior_session in snapshots:
        return float(snapshots[prior_session].get(symbol,0.))
    trades=fund.get('trades',[])
    pos=fund.get('positions',{}).get(symbol)
    if len(trades)<500 and not any(t.get('symbol')==symbol and t.get('session','')<ex for t in trades) and not (pos and pos['entry_session']<ex):
        return 0.
    raise ValueError('Historical ex-date entitlement unavailable')

def prepare(fund,actions,session,calendar):
    """Return a copy with verified changes or raise without modifying the fund."""
    updated=deepcopy(fund)
    known=set(updated.get('corporate_action_ids',[]))
    receivables=updated.setdefault('dividend_receivables',{})
    audit=updated.setdefault('corporate_action_log',[])
    symbols=relevant_symbols(updated,session)
    eligible=[]
    for kind,row in actions:
        symbol=event_symbol(row)
        if symbol not in symbols:
            if not symbol and row:raise ValueError('Corporate action symbol unavailable')
            continue
        uid=row.get('id')
        if not isinstance(uid,str) or not uid:raise ValueError('Corporate action ID missing')
        if uid in known:continue
        ex=iso(row.get('ex_date') or row.get('effective_date') or row.get('payable_date'))
        if ex>session:continue
        if row.get('process_date') and iso(row['process_date'])>session:continue
        qty=entitled(updated,symbol,ex,session,calendar)
        if not qty:continue
        if kind not in SUPPORTED:raise ValueError('Unsupported corporate action: '+kind)
        if not row.get('ex_date'):raise ValueError('Ex-date missing')
        eligible.append((ex,kind,uid,symbol,qty,row))
    # Distribution and split on the same ex-date require separate rate review.
    grouped={}
    for ex,kind,uid,symbol,qty,row in eligible:
        grouped.setdefault((ex,symbol),set()).add(kind)
    if any(len(kinds)>1 and kinds&{'forward_splits','reverse_splits'} for kinds in grouped.values()):
        raise ValueError('Concurrent split and distribution need review')
    for ex,kind,uid,symbol,qty,row in sorted(eligible,key=lambda x:(x[0],x[2])):
        if uid in known:continue
        if kind in ('forward_splits','reverse_splits'):
            if ex!=session:raise ValueError('Late split needs ledger reconciliation')
            if row.get('due_bill_redemption_date'):raise ValueError('Due-bill split needs review')
            if row.get('new_symbol') and row['new_symbol']!=symbol:raise ValueError('Symbol-changing split needs review')
            ratio=number(row['new_rate'])/number(row['old_rate'])
            pos=updated['positions'][symbol]
            pos['qty']*=ratio
            pos['entry']/=ratio
            if pos.get('mark') is not None:pos['mark']/=ratio
            audit.append({'id':uid,'symbol':symbol,'type':kind,'ex_date':ex,'ratio':ratio,'recorded_session':session})
        else:
            if row.get('due_bill_on_date') or row.get('due_bill_off_date') or row.get('foreign'):
                raise ValueError('Foreign or due-bill dividend needs review')
            if row.get('currency')!='USD':raise ValueError('Non-USD or unknown dividend currency')
            payable=iso(row.get('payable_date'))
            if payable<ex:raise ValueError('Invalid dividend payment date')
            rate=number(row['rate']) if kind=='cash_dividends' else number(
                sum(float(row.get(k) or 0) for k in ('long_term_rate','short_term_rate')))
            amount=qty*rate
            if not isfinite(amount):raise ValueError('Invalid dividend entitlement')
            receivables[uid]={'symbol':symbol,'amount':amount,'ex_date':ex,'payable_date':payable}
            audit.append({'id':uid,'symbol':symbol,'type':kind,'ex_date':ex,'amount':amount,'recorded_session':session,'payable_date':payable})
        known.add(uid)
    for uid,record in list(receivables.items()):
        if record['payable_date']<=session:
            updated['cash']+=number(record['amount'])
            audit.append({'id':uid,'symbol':record['symbol'],'type':'dividend_payment','amount':record['amount'],'recorded_session':session})
            del receivables[uid]
    updated['corporate_action_ids']=sorted(known)
    updated['corporate_action_log']=audit[-500:]
    updated['accounting_status']='checked'
    updated.pop('accounting_blocker',None)
    return updated

def snapshot(fund,session):
    snapshots=fund.setdefault('entitlement_snapshots',{})
    snapshots[session]={s:p['qty'] for s,p in fund['positions'].items()}
    fund['entitlement_snapshots']={d:snapshots[d] for d in sorted(snapshots)[-400:]}
