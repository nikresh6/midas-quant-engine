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

def run_matching(store, symbol, bars, now, record_signals, recovery=None):
    try:
        return _run_matching(store,symbol,bars,now,record_signals,recovery)
    except Exception:
        # Do not leave yesterday's successful qualification usable when
        # today's data or computation fails. Keep diagnostics for inspection,
        # but never alter frozen models or immutable decision/outcome rows.
        previous=store.get_state(f'analog-latest:{symbol}') or {}
        store.set_state(f'analog-latest:{symbol}',{
            **previous, 'version':VERSION, 'status':'EVALUATION_BLOCKED',
            'historical_gates_passed':False, 'promotion':False,
            'readiness':{'ready':False,'blockers':[
                'Matching evaluation failed. Prior diagnostics are stale; review data and run logs.']},
            'evaluation_failed_at':now.isoformat(),
        })
        raise

def _run_matching(store, symbol, bars, now, record_signals, recovery=None):
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('Timezone-aware observation time required')
    local=now.astimezone(ET)
    # A provider can return today's still-forming daily bar. Do not fit,
    # evaluate, or resolve an immutable outcome against it. Waiting until
    # 16:30 is conservative for both regular and early-close sessions.
    today=local.date().isoformat()
    bars=[b for b in bars if b['t'][:10]<today or
          (b['t'][:10]==today and (local.hour,local.minute)>=(16,30))]
    # Model artifacts freeze the bank, scaler, rule pool and training boundary.
    model_key=f'analog-model:{VERSION}:{symbol}'
    from .vintage_recovery import load_model, digest
    model=load_model(store,model_key)
    if model is None:
        candidate=fit(bars)
        store.state_once(model_key,candidate)
        model=store.get_state(model_key)
    try:
        result=evaluate(bars,model=model)
    except ValueError as exc:
        if recovery is None or str(exc) != 'Frozen training history mismatch; review price vintage before continuing':
            raise
        recovery.verify({symbol:bars})
        candidate=fit(bars,training_count=model['training_count'])
        if (candidate['training_end'] != model['training_end'] or
                candidate['dates'] != model['dates'] or
                candidate['label_end_dates'] != model['label_end_dates']):
            raise ValueError('Vintage recovery found changed frozen session alignment')
        candidate['parent_model_id']=model['id']
        candidate['recovery_version']='verified-vintage-revision-v1'
        candidate['id']=VERSION+'-r-'+digest(candidate)[:24]
        result=evaluate(bars,model=candidate)
        recovery.publish(model_key,model,candidate,{symbol:bars})
        model=candidate
    pointer=store.get_state('vintage-active:'+digest(model_key))
    if pointer:
        audit=store.get_state(pointer['audit_key'])
        result['vintage_recovery']={k:v for k,v in audit.items() if k!='parent_model'}
        result['vintage_recovery']['parent_model_id']=audit['parent_model'].get('id')
        result['vintage_recovery']['audit_key']=pointer['audit_key']
    prefix=f"analog-decision:{model['id']}:{symbol}:"
    lookup={b['t'][:10]:i for i,b in enumerate(bars)}
    for old in store.state_prefix(prefix,limit=1000):
        i=lookup.get(old['date'])
        if i is None or i+2>=len(bars):
            continue
        # Only contemporaneous after-close decisions count. A next-session
        # insert is invalid even before that session's (possibly early) close.
        created=datetime.fromisoformat(old['created_at'])
        if created.tzinfo is None or created.utcoffset() is None:
            continue
        saved=created.astimezone(ET)
        if (saved.date().isoformat()!=old['date'] or saved.weekday()>=5 or
                (saved.hour,saved.minute)<(16,30) or created>now):
            continue
        benchmark=float(bars[i+2]['c'])/float(bars[i+1]['c'])-1
        ret=old['signal']*(benchmark-ROUND_TRIP_COST)
        store.state_once(f"analog-outcome:{model['id']}:{symbol}:{old['date']}",
                         {'date':old['date'],'signal':old['signal'],'return':ret,'benchmark_return':benchmark,
                          'entry_date':bars[i+1]['t'][:10],'exit_date':bars[i+2]['t'][:10]})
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
    try:
        checked=datetime.fromisoformat(ledger.get('checked_at',''))
        ledger_fresh=0<=(now-checked).total_seconds()<=300
    except (ValueError,TypeError):
        ledger_fresh=False
    result['price_adjustment_independently_verified']=bool(verified)
    blockers=[
        *([] if result['historical_gates_passed'] else ['Historical gates failed']),
        *([] if result['forward']['eligible'] else ['Need 60 independent forward sessions and passing forward metrics']),
        *([] if verified else ['Reviewed model approval, price-adjustment and broker verification required']),
        *([] if ledger_fresh and ledger.get('status')=='reconciled' and not ledger.get('pending_orders') else ['Fresh clean broker reconciliation required']),
        *([] if enabled() else ['Both paper execution opt-ins remain disabled'])]
    result['readiness']={'ready':not blockers,'blockers':blockers}
    store.set_state(f'analog-latest:{symbol}',result)
    return result

