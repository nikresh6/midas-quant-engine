"""Daily model persistence and an immutable forward journal, separate from fills."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import numpy as np
from .matching import fit, evaluate, VERSION, ROUND_TRIP_COST
from .core import metrics

ET=ZoneInfo('America/New_York')

def forward_summary(store, model_id, symbol):
    rows=store.state_prefix(f'analog-outcome:{model_id}:{symbol}:',limit=1000)
    values=[x['return'] for x in sorted(rows,key=lambda r:r['date'])]
    active=sum(x['signal']>0 for x in rows)
    m=metrics(values) if len(values)>=30 else None
    benchmark=[x['benchmark_return'] for x in sorted(rows,key=lambda r:r['date'])]
    excess=float(np.prod(1+np.asarray(values))-np.prod(1+np.asarray(benchmark))) if values else None
    return {'sessions':len(values),'active_sessions':active,'required':60,
            'metrics':m,'excess_total_return':excess,'eligible':bool(len(values)>=60 and active>=20 and m and
                m['total_return']>0 and m['sharpe']>.5 and m['max_drawdown']>-.10 and excess>0),
            'kind':'Delayed close-to-close shadow outcomes, not broker fills'}

def run_matching(store, symbol, bars, now, record_signals):
    # Model artifacts freeze the bank, scaler, rule pool and training boundary.
    model_key=f'analog-model:{VERSION}:{symbol}'
    model=store.get_state(model_key)
    if model is None:
        candidate=fit(bars)
        store.state_once(model_key,candidate)
        model=store.get_state(model_key)
    result=evaluate(bars,model=model)
    prefix=f"analog-decision:{model['id']}:{symbol}:"
    lookup={b['t'][:10]:i for i,b in enumerate(bars)}
    for old in store.state_prefix(prefix,limit=1000):
        i=lookup.get(old['date'])
        if i is None or i+2>=len(bars):
            continue
        # Verify this decision was saved before its entry close, never backfill.
        entry=datetime.fromisoformat(bars[i+1]['t'].replace('Z','+00:00')).astimezone(ET).replace(hour=16,minute=0)
        if datetime.fromisoformat(old['created_at'])>=entry:
            continue
        benchmark=float(bars[i+2]['c'])/float(bars[i+1]['c'])-1
        ret=old['signal']*(benchmark-ROUND_TRIP_COST)
        store.state_once(f"analog-outcome:{model['id']}:{symbol}:{old['date']}",
                         {'date':old['date'],'signal':old['signal'],'return':ret,'benchmark_return':benchmark,
                          'entry_date':bars[i+1]['t'][:10],'exit_date':bars[i+2]['t'][:10]})
    local=now.astimezone(ET)
    latest=result['latest']
    # Catchups/weekends/manual replays cannot create past forward decisions.
    if record_signals and local.weekday()<5 and (local.hour,local.minute)>=(16,30) and latest['date']==local.date().isoformat():
        store.state_once(prefix+latest['date'],{**latest,'created_at':now.isoformat()})
    result['forward']=forward_summary(store,model['id'],symbol)
    from .paper_policy import approval_valid
    from .paper import enabled
    approval=store.get_state('paper-execution:approval:v1') or {}
    verified=approval_valid(approval) and approval['model_ids'].get(symbol)==model['id']
    ledger=store.get_state('paper-reconciliation:latest') or {}
    result['price_adjustment_independently_verified']=bool(verified)
    blockers=[
        *([] if result['historical_gates_passed'] else ['Historical gates failed']),
        *([] if result['forward']['eligible'] else ['Need 60 independent forward sessions and passing forward metrics']),
        *([] if verified else ['Reviewed model approval, price-adjustment and broker verification required']),
        *([] if ledger.get('status')=='reconciled' and not ledger.get('pending_orders') else ['Clean broker reconciliation required']),
        *([] if enabled() else ['Both paper execution opt-ins remain disabled'])]
    result['readiness']={'ready':not blockers,'blockers':blockers}
    store.set_state(f'analog-latest:{symbol}',result)
    return result
