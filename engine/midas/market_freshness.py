"""Independent market fingerprint repair, no forward signals or model promotion."""
from datetime import datetime
from zoneinfo import ZoneInfo
from .history import daily_history
from .market_state import historical_twins,build,aligned
from .vintage_recovery import Recovery,load_model

ET=ZoneInfo('America/New_York')
SYMBOLS=('SPY','QQQ','IWM','TLT','GLD')
LATEST='market-state:latest:v3'
ERROR='market-state:error:v3'
FRESH='market-state:freshness:v1'

def completed_session(calendar,now):
    local=now.astimezone(ET)
    day=local.date().isoformat()
    eligible=[r['date'] for r in calendar if r['date']<day]
    for row in calendar:
        if row['date']!=day:continue
        hour,minute=map(int,row['close'][:5].split(':'))
        # The existing daily history adapter only admits same-day bars
        # from 16:30 ET. Preserve that buffer even on early closes.
        if local.hour*60+local.minute>=max(16*60+30,hour*60+minute+30):
            eligible.append(day)
    return max(eligible,default=None)

def refresh(store,broker,now,data,expected):
    dates,_,_=aligned(data)
    if not expected or dates[-1]!=expected:
        raise ValueError('Latest common completed exchange session unavailable')
    cohort=store.get_state('research-history-provider:v3') or 'alpaca_sip'
    key='market-state:model:v4:'+cohort
    prior=load_model(store,key)
    recovery=None
    try:
        twins,model=historical_twins(data,prior)
    except ValueError as exc:
        if prior is None or str(exc)!='Market-state training vintage changed; review before refitting':
            raise
        reviewed=Recovery(store,broker,now)
        reviewed.verify(data)
        _,_,_,model=build(data,prior['training_count'])
        twins,model=historical_twins(data,model)
        recovery=reviewed.publish(key,prior,model,data)
    if prior is None:store.state_once(key,model)
    # Preserve chronological order; an older catch-up cannot replace newer data.
    old=store.get_state(LATEST) or {}
    if any(v.get('asof','')>expected for v in old.values()):
        raise ValueError('Refusing older market fingerprint')
    store.set_state(LATEST,twins)
    store.set_state(ERROR,None)
    store.set_state(FRESH,{'status':'current','expected_session':expected,'asof':expected,
                          'checked_at':now.isoformat(),'cohort':cohort})
    return recovery

def repair_if_stale(store,broker,calendar,now):
    expected=completed_session(calendar,now)
    if expected is None:return {'status':'calendar_unavailable'}
    old=store.get_state(LATEST) or {}
    latest={s:(old.get(s) or {}).get('asof') for s in SYMBOLS}
    if all(v==expected for v in latest.values()):return {'status':'current','asof':expected}
    if any(v and v>expected for v in latest.values()):return {'status':'newer_snapshot'}
    key='research:market-fingerprint:'+expected
    if not store.claim_job(key):return {'status':'awaiting_retry_or_exhausted','expected_session':expected}
    try:
        bars=daily_history(broker,store,SYMBOLS,now,required_session=expected)
        audit=refresh(store,broker,now,bars,expected)
        result={'status':'current','expected_session':expected,'asof':expected,'vintage_recovery':audit}
        store.complete_job(key,'completed',result)
        return result
    except Exception as exc:
        result={'status':'stale','expected_session':expected,'asof_by_symbol':latest,
                'checked_at':now.isoformat(),'error_type':type(exc).__name__,
                'reason':str(exc)[:150] if isinstance(exc,ValueError) else 'Price provider or storage unavailable'}
        store.set_state(FRESH,result)
        store.set_state(ERROR,{'at':now.isoformat(),'type':type(exc).__name__,
                               'expected_session':expected,'status':'stale'})
        store.complete_job(key,'failed',result)
        return result
