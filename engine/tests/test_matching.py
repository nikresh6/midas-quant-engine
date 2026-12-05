"""Synthetic test data only. No artificial outcomes enter production."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
import numpy as np
import pytest
from midas.matching import fit,choose,features,prices_and_dates,rule_positions,evaluate
from midas.matching_runtime import run_matching
from midas.storage import Storage

def bars(n=900):
    p=100*np.exp(np.cumsum(np.random.default_rng(32).normal(.0003,.012,n)))
    d=datetime(2020,1,1,tzinfo=timezone.utc)
    dates=[]
    while len(dates)<n:
        if d.weekday()<5: dates.append(d.replace(hour=4).isoformat())
        d+=timedelta(days=1)
    return [{'t':t,'c':float(v)} for t,v in zip(dates,p)]

def test_model_and_scaler_never_use_holdout():
    b=bars();a=fit(b)
    changed=deepcopy(b)
    for x in changed[495:]:x['c']*=100
    assert fit(changed)==a
    assert max(a['label_end_dates'])<=a['training_end']

def test_prefix_invariance_and_analogue_separation():
    b=bars();m=fit(b);p,d=prices_and_dates(b)
    for t in (600,700,899):
        a=choose(m,p,d,t)
        assert choose(m,p[:t+1],d[:t+1],t)==a
        assert all(x['label_end']<d[t] for x in a['matches'])
        ids=[m['anchors'][m['dates'].index(x['date'])] for x in a['matches']]
        assert all(abs(a-b)>=10 for i,a in enumerate(ids) for b in ids[i+1:])
        assert a['signal'] in (0.,1.)

def test_unknown_state_abstains():
    b=bars();m=fit(b);p,d=prices_and_dates(b)
    p[-1]*=100
    a=choose(m,p,d,len(p)-1)
    assert a['signal']==0 and a['match_count']<8

def test_no_positive_score_abstains():
    b=bars();m=fit(b);p,d=prices_and_dates(b)
    m['outcomes']=[[-.1]*5 for _ in m['outcomes']]
    assert choose(m,p,d,899)['signal']==0

def test_features_exact():
    p=np.arange(1.,101.)
    x=features(p,99)
    assert x[0]==pytest.approx(100/80-1)
    assert x[1]==pytest.approx(100/37-1)
    assert x[3]==0

def test_invalid_and_training_date_rejected():
    b=bars()
    bad=deepcopy(b);bad[4]['t']=bad[3]['t']
    with pytest.raises(ValueError):fit(bad)
    p,d=prices_and_dates(b);m=fit(b)
    with pytest.raises(ValueError):choose(m,p,d,400)

def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.delenv('MIDAS_ENV',raising=False)
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'matching.db'))
    return Storage()

def test_forward_immutable_delayed_and_no_catchup(tmp_path,monkeypatch):
    db=store(tmp_path,monkeypatch);b=bars(902)
    # Keep stress tests small here; production defaults remain 10,000.
    import midas.matching_runtime as runtime
    real=runtime.evaluate
    monkeypatch.setattr(runtime,'evaluate',lambda bars,model:real(bars,model=model,simulations=5))
    now=datetime.fromisoformat(b[899]['t']).replace(hour=22)
    r=run_matching(db,'SPY',b[:900],now,False)
    prefix=f"analog-decision:{r['model_id']}:SPY:"
    assert db.state_prefix(prefix)==[]
    r=run_matching(db,'SPY',b[:900],now,True)
    assert len(db.state_prefix(prefix))==1
    frozen=db.get_state('analog-model:analog-v1:SPY')
    run_matching(db,'SPY',b[:900],now,True)
    assert len(db.state_prefix(prefix))==1
    r=run_matching(db,'SPY',b[:901],now+timedelta(days=1),False)
    assert r['forward']['sessions']==0
    r=run_matching(db,'SPY',b,datetime.fromisoformat(b[-1]['t']).replace(hour=22),False)
    assert r['forward']['sessions']==1
    assert db.get_state('analog-model:analog-v1:SPY')==frozen
    assert not r['readiness']['ready']
    r=run_matching(db,'SPY',b,now+timedelta(days=7),False)
    assert r['forward']['sessions']==1

def test_evaluation_counts_delayed_returns():
    b=bars();r=evaluate(b,simulations=5)
    assert r['historical']['observations']==900-495-2
    assert not r['promotion']
    assert r['price_adjustment_independently_verified'] is False

def test_persistent_insert_is_once(tmp_path,monkeypatch):
    db=store(tmp_path,monkeypatch)
    assert db.state_once('test:key',{'v':1})
    assert not db.state_once('test:key',{'v':2})
    assert db.get_state('test:key')=={'v':1}

def test_labels_use_full_bar_delay_and_costs():
    b=bars();m=fit(b);p,d=prices_and_dates(b)
    pos=rule_positions(p[:m['training_count']])
    t=m['anchors'][0]
    oracle=[]
    for rule in pos:
        product=1.
        for j in range(5):
            product*=1+rule[t+j]*(p[t+j+2]/p[t+j+1]-1-.0016)
        oracle.append(product-1)
    np.testing.assert_allclose(m['outcomes'][0],oracle)

def test_no_backward_decision_on_weekend(tmp_path,monkeypatch):
    db=store(tmp_path,monkeypatch);b=bars()
    import midas.matching_runtime as runtime
    real=runtime.evaluate
    monkeypatch.setattr(runtime,'evaluate',lambda bars,model:real(bars,model=model,simulations=5))
    now=datetime.fromisoformat(b[-1]['t']).replace(hour=22)+timedelta(days=2)
    r=run_matching(db,'SPY',b,now,True)
    assert db.state_prefix(f"analog-decision:{r['model_id']}:SPY:")==[]
    assert r['forward']['sessions']==0

def test_api_exposes_matching_and_keeps_orders_disabled(tmp_path,monkeypatch):
    db=store(tmp_path,monkeypatch)
    db.set_state('analog-latest:SPY',{'model_id':'example','promotion':False})
    from midas import api
    monkeypatch.setenv('MIDAS_API_TOKEN','test-token')
    class NoBroker:
        def __init__(self):raise api.AlpacaError('No test broker')
    monkeypatch.setattr(api,'Alpaca',NoBroker)
    r=api.overview(x_midas_token='test-token')
    assert r['market_matching']['SPY']['model_id']=='example'
    assert r['paper_execution_enabled'] is False

def test_daily_pipeline_invokes_matching_without_enabling_orders(monkeypatch):
    from midas import pipeline, matching_runtime, ledger
    calls=[]
    class Broker:
        def daily_bars(self,symbols,days):return {s:[] for s in symbols}
    class Store:
        def get_state(self,*args):return None
        def observe_shadow(self,*args,**kwargs):return {'recorded':0,'resolved':0}
        def add_research(self,*args):pass
        def add_experiment(self,*args):pass
        def shadow_leaders(self,**kwargs):return []
        def set_state(self,*args):pass
        def event(self,*args):pass
    def match(store,symbol,bars,now,record,**kwargs):
        calls.append((symbol,record))
        return {'model_id':'test','forward':{'sessions':0}}
    monkeypatch.setattr(pipeline,'Alpaca',Broker)
    monkeypatch.setattr(pipeline,'Storage',Store)
    monkeypatch.setattr(pipeline,'daily_history',lambda *args:{s:[] for s in pipeline.SYMBOLS})
    monkeypatch.setattr(matching_runtime,'run_matching',match)
    monkeypatch.setattr(ledger,'monitor',lambda *args:{'status':'blocked'})
    monkeypatch.setattr(pipeline,'evaluate',lambda symbol,*args:{
        'symbol':symbol,'strategy_key':symbol+':test','selection_informative':False,
        'gates':{'min_holdout_trades':False},'passed_research_gates':False,
        'robustness':{'sharpe_p05':None,'simulations':0}})
    r=pipeline.run_research('daily',datetime(2026,10,30,22,tzinfo=timezone.utc),record_forward=False)
    assert calls==[(s,False) for s in pipeline.SYMBOLS]
    assert len(r['market_matching'])==5

def test_paper_peak_never_resets_after_decline(tmp_path,monkeypatch):
    db=store(tmp_path,monkeypatch)
    assert db.advance_paper_peak(1100)==1100
    assert db.advance_paper_peak(980)==1100
    assert db.advance_paper_peak(1200)==1200


@pytest.mark.parametrize('hour',[13,20])
def test_incomplete_exit_bar_does_not_become_immutable_outcome(tmp_path,monkeypatch,hour):
    db=store(tmp_path,monkeypatch);b=bars(902)
    import midas.matching_runtime as runtime
    real=runtime.evaluate
    monkeypatch.setattr(runtime,'evaluate',lambda bars,model:real(bars,model=model,simulations=5))
    first=datetime.fromisoformat(b[899]['t']).replace(hour=22)
    r=run_matching(db,'SPY',b[:900],first,True)
    now=datetime.fromisoformat(b[-1]['t']).replace(hour=hour)
    r=run_matching(db,'SPY',b,now,False)
    assert r['forward']['sessions']==0
    r=run_matching(db,'SPY',b,now.replace(hour=22),False)
    assert r['forward']['sessions']==1

@pytest.mark.parametrize('kind',['next_session','before_close','naive'])
def test_invalid_record_creation_cannot_count_forward(tmp_path,monkeypatch,kind):
    db=store(tmp_path,monkeypatch);b=bars(902)
    import midas.matching_runtime as runtime
    real=runtime.evaluate
    monkeypatch.setattr(runtime,'evaluate',lambda bars,model:real(bars,model=model,simulations=5))
    first=datetime.fromisoformat(b[899]['t']).replace(hour=22)
    r=run_matching(db,'SPY',b[:900],first,True)
    key=f"analog-decision:{r['model_id']}:SPY:{b[899]['t'][:10]}"
    record=db.get_state(key)
    created=first+timedelta(days=1) if kind=='next_session' else first.replace(hour=14)
    if kind=='naive':created=first.replace(tzinfo=None)
    record['created_at']=created.isoformat();db.set_state(key,record)
    r=run_matching(db,'SPY',b,datetime.fromisoformat(b[-1]['t']).replace(hour=22),False)
    assert r['forward']['sessions']==0

def test_naive_observation_time_rejected_before_model_write(tmp_path,monkeypatch):
    db=store(tmp_path,monkeypatch)
    with pytest.raises(ValueError,match='Timezone-aware'):
        run_matching(db,'SPY',bars(),datetime(2026,10,30),False)
    assert db.get_state('analog-model:analog-v1:SPY') is None

@pytest.mark.parametrize('stamp,blocked',[(None,True),('bad',True),('2026-10-30T22:00:00',True),('2026-10-30T21:54:59+00:00',True),('2026-10-30T22:00:01+00:00',True),('2026-10-30T21:55:00+00:00',False)])
def test_readiness_requires_recent_aware_reconciliation(tmp_path,monkeypatch,stamp,blocked):
    db=store(tmp_path,monkeypatch)
    from midas import matching_runtime as runtime
    db.set_state('analog-model:analog-v1:SPY',{'id':'test'})
    db.set_state('paper-reconciliation:latest',{'status':'reconciled','pending_orders':[],'checked_at':stamp})
    monkeypatch.setattr(runtime,'evaluate',lambda *args,**kwargs:{'latest':{'date':'2026-10-30'},'historical_gates_passed':False})
    r=run_matching(db,'SPY',[],datetime(2026,10,30,22,tzinfo=timezone.utc),False)
    assert ('Fresh clean broker reconciliation required' in r['readiness']['blockers'])==blocked

@pytest.mark.parametrize('change',['price','truncated','boundary_date','missing_hash','count'])
def test_frozen_training_vintage_mismatch_rejected(change):
    b=bars();m=fit(b)
    if change=='price':b[100]['c']*=1.001
    if change=='truncated':b=b[1:]
    if change=='boundary_date':m['training_end']='1999-01-01'
    if change=='missing_hash':del m['training_sha256']
    if change=='count':m['training_count']=True
    with pytest.raises(ValueError,match='Frozen training history mismatch'):
        evaluate(b,model=m,simulations=5)

def test_appending_history_preserves_original_training_boundary():
    b=bars(902);m=fit(b[:900])
    r=evaluate(b,model=m,simulations=5)
    assert r['model_id']==m['id'] and r['training_count']==495

def test_failed_vintage_invalidates_previous_report_without_journal_writes(tmp_path,monkeypatch):
    db=store(tmp_path,monkeypatch);b=bars(902)
    import midas.matching_runtime as runtime
    real=runtime.evaluate
    monkeypatch.setattr(runtime,'evaluate',lambda bars,model:real(bars,model=model,simulations=5))
    now=datetime.fromisoformat(b[899]['t']).replace(hour=22)
    r=run_matching(db,'SPY',b[:900],now,True)
    model=db.get_state('analog-model:analog-v1:SPY')
    decisions=db.state_prefix(f"analog-decision:{r['model_id']}:SPY:")
    # Simulate a previously qualified stored report to prove invalidation.
    r['historical_gates_passed']=True;r['readiness']={'ready':True,'blockers':[]}
    db.set_state('analog-latest:SPY',r)
    revised=deepcopy(b);revised[100]['c']*=.999
    later=datetime.fromisoformat(b[-1]['t']).replace(hour=22)
    with pytest.raises(ValueError,match='Frozen training history mismatch'):
        run_matching(db,'SPY',revised,later,True)
    blocked=db.get_state('analog-latest:SPY')
    assert blocked['status']=='EVALUATION_BLOCKED'
    assert blocked['historical_gates_passed'] is False
    assert blocked['readiness']['ready'] is False
    assert db.get_state('analog-model:analog-v1:SPY')==model
    assert db.state_prefix(f"analog-decision:{r['model_id']}:SPY:")==decisions
    assert db.state_prefix(f"analog-outcome:{r['model_id']}:SPY:")==[]
    # Recovery uses the original vintage; no refit or borrowed sessions.
    recovered=run_matching(db,'SPY',b,later,False)
    assert recovered['model_id']==model['id']
    assert recovered['forward']['sessions']==1
    assert 'evaluation_failed_at' not in recovered
