"""Synthetic tests for research-only ETF challengers and evidence integrity."""
from datetime import datetime, timedelta, timezone
from copy import deepcopy
import numpy as np
import pytest
from midas import etf_ensemble as e
from midas.core import Strategy
from midas.storage import Storage
from midas import experimental_funds as funds, simulation as sim


def history(n=1200):
    rng=np.random.default_rng(13)
    p=100*np.exp(np.cumsum(rng.normal(0,.009,n)))
    days=[];d=datetime(2020,1,1,tzinfo=timezone.utc)
    while len(days)<n:
        if d.weekday()<5:days.append(d.strftime('%Y-%m-%dT05:00:00Z'))
        d+=timedelta(days=1)
    return [{'t':t,'c':float(v)} for t,v in zip(days,p)]


def strategies():
    return [Strategy('a','trend',10,30),Strategy('b','trend',20,80),Strategy('c','trend',5,25)]


@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'ensemble.sqlite'))
    return Storage()


def sample_time(bars):
    return datetime.fromisoformat(bars[-1]['t'][:10]+'T22:00:00+00:00')+timedelta(hours=1)


def test_correlation_clustering_does_not_count_duplicate_as_independent():
    a=np.tile([0.,0.,1.,1.],100);b=a.copy();c=np.tile([0.,1.,0.,1.],100)
    rows=[{'key':str(i),'family':f,'rank_score':3-i,'status':'eligible'} for i,f in enumerate(('a','b','c'))]
    matrix=np.array([a,b,c])
    groups,pairs=e.clusters(rows,matrix,matrix[:,1:],0)
    assert len(groups)==2
    assert groups[0]['members']==['0','1']
    assert groups[1]['representative']=='2'
    assert pairs[0]['signal_correlation']==pytest.approx(1)


def test_same_family_cluster_even_if_signals_differ():
    a=np.tile([0.,0.,1.,1.],100);b=np.tile([0.,1.,0.,1.],100)
    rows=[{'key':str(i),'family':'trend','rank_score':2-i,'status':'eligible'} for i in range(2)]
    groups,_=e.clusters(rows,np.array([a,b]),np.array([a[1:],b[1:]]),0)
    assert len(groups)==1


def test_multiple_testing_is_deterministic_and_not_naive_independence():
    rng=np.random.default_rng(4);x=rng.normal(0,.01,(4,180))
    p=e.max_stat_pvalues(x,n=99)
    assert p==e.max_stat_pvalues(x,n=99)
    assert all(.05<=v<=1 for v in p)
    assert e.max_stat_pvalues(np.zeros((2,180)),n=99)==[None,None]
    stronger=x.copy();stronger[0]+=.02
    assert e.max_stat_pvalues(stronger,n=99)[0]<p[0]


def test_regime_rule_and_historical_delay():
    matrix=np.array([[1,1,1],[1,1,1],[1,1,1],[0,0,0],[0,0,0]],dtype=float)
    states=np.array(['uptrend','elevated_volatility','defensive_trend'])
    assert e.votes(matrix,states,'majority').tolist()==[1,1,1]
    assert e.votes(matrix,states,'regime').tolist()==[1,0,1]
    assert e.held(np.array([1,0,0,1],dtype=float)).tolist()==[0,1,0]


def test_training_selection_is_invariant_to_holdout_mutation():
    bars=history();modified=deepcopy(bars)
    for b in modified[660:]:b['c']*=1.3
    now=sample_time(bars)
    a=e.fit('SPY',bars,660,strategies(),[],'alpaca_sip',now)
    b=e.fit('SPY',modified,660,strategies(),[],'alpaca_sip',now)
    assert a==b
    assert a['registry_count']==3
    assert a['multiple_testing']['ensemble_pvalue'] is None
    assert all(row['test_first_return_index']==row['fit_prices']-1 for row in a['walk_forward'] if row['status']!='insufficient_history')


def frozen_fixture(bars,now):
    count=660
    p=np.array([b['c'] for b in bars])
    members=[Strategy('a','trend',10,30),Strategy('b','trend',20,80)]
    return {'version':e.VERSION,'model_id':'synthetic-frozen','symbol':'SPY','provider':'alpaca_sip',
            'training_count':count,'training_dates':[b['t'] for b in bars[:count]],
            'normalized_training_prices':(p[:count]/p[0]).tolist(),
            'member_signal_hashes':[e.digest(e.positions(s,p[:count]).tolist()) for s in members],
            'members':[e.spec(s) for s in members],'clusters':[{},{}],'registry_count':2,'status':'frozen'}


def test_vintage_change_blocks_frozen_model_and_uniform_rescale_allowed():
    bars=history();model=frozen_fixture(bars,sample_time(bars))
    a=e.report(model,bars,'alpaca_sip')
    scaled=[{**b,'c':b['c']*2} for b in bars]
    assert e.report(model,scaled,'alpaca_sip')['signals']==a['signals']
    altered=deepcopy(bars);altered[30]['c']*=1.1
    with pytest.raises(ValueError,match='vintage'):e.report(model,altered,'alpaca_sip')
    with pytest.raises(ValueError,match='vintage'):e.report(model,bars,'yahoo_cache')


def test_prospective_freeze_and_no_retroactive_decisions(store,monkeypatch):
    bars=history();now=sample_time(bars);day=bars[-1]['t'][:10]
    monkeypatch.setattr(e,'fit',lambda *a:frozen_fixture(bars,now))
    assert e.run_symbol(store,'SPY',bars,660,strategies(),[],'alpaca_sip',now,False)['status']=='awaiting_live_freeze'
    assert store.get_state(e.model_key('SPY')) is None
    assert e.run_symbol(store,'SPY',bars,660,strategies(),[],'alpaca_sip',now,True)['forward_decision_saved']
    first=e.read_decision(store,'SPY',day,now)
    assert first and first['model_id']=='synthetic-frozen'
    monkeypatch.setattr(e,'fit',lambda *a:pytest.fail('must never refit'))
    e.run_symbol(store,'SPY',bars,660,strategies(),[],'alpaca_sip',now+timedelta(minutes=1),True)
    assert e.read_decision(store,'SPY',day,now+timedelta(minutes=1))==first
    assert e.read_decision(store,'SPY',day,now-timedelta(minutes=1)) is None
    store.set_state(e.latest_key('SPY'),{'status':'blocked'})
    assert e.read_decision(store,'SPY',day,now) is None


def test_late_challenger_benchmark_starts_on_real_common_date():
    f=sim.empty();b=sim.empty()
    b['invested_session']='2026-12-04'
    b['history']=[{'session':d,'equity':v,'complete':True} for d,v in [('2026-12-03',10000),('2026-12-04',10100),('2026-12-07',10200),('2026-12-08',10300)]]
    f['history']=[{'session':'2026-12-07','equity':10000,'complete':True}]
    assert sim.compare(f,b)['status']=='unmatched_or_incomplete'
    f['history'].append({'session':'2026-12-08','equity':10100,'complete':True})
    r=sim.compare(f,b)
    assert r['status']=='aligned' and r['start']=='2026-12-07' and r['sessions']==1


def test_ensemble_intents_are_separate_and_forward_only(store,monkeypatch):
    state=funds.initialize_family(store,'quant')
    day='2026-12-04';now=datetime(2026,12,4,22,tzinfo=timezone.utc)
    for shadow in state['shadows'].values():
        sim.advance(shadow,day,{},now,'2026-12-03')
    monkeypatch.setattr(e,'read_decision',lambda store,s,d,n: {'model_id':'test','signals':{'majority':1.,'regime':0.},
                         'observed_at':now.isoformat(),'regime':'elevated_volatility','votes':[]} if s=='SPY' else None)
    funds.etf_decisions(state,store,now,day)
    a=state['shadows']['etf-ensemble-majority-v1'];b=state['shadows']['etf-ensemble-regime-v1']
    assert set(a['pending'])=={'SPY'} and not b['pending']
    assert not a['positions'] and not state['primary']['pending']
    sim.advance(a,'2026-12-07',{'SPY':{'open':100.,'close':101.}},now+timedelta(days=3),day)
    assert len(a['trades'])==1 and 'SPY' in a['positions']


def test_outcomes_resolve_only_persisted_decisions_with_verified_sessions(store,monkeypatch):
    bars=history();now=sample_time(bars);day=bars[-1]['t'][:10]
    model=frozen_fixture(bars,now)
    monkeypatch.setattr(e,'fit',lambda *a:model)
    e.run_symbol(store,'SPY',bars,660,strategies(),[],'alpaca_sip',now,True)
    next_days=[];d=now
    while len(next_days)<2:
        d+=timedelta(days=1)
        if d.weekday()<5:next_days.append(d.date().isoformat())
    new=bars+[{'t':next_days[0]+'T05:00:00Z','c':100.},{'t':next_days[1]+'T05:00:00Z','c':110.}]
    calendar=[{'date':x} for x in [day]+next_days]
    future=datetime.fromisoformat(next_days[-1]+'T23:00:00+00:00')
    r=e.run_symbol(store,'SPY',new,660,strategies(),[],'alpaca_sip',future,False,calendar=[])
    assert r['forward']['sessions']==0
    r=e.run_symbol(store,'SPY',new,660,strategies(),[],'alpaca_sip',future,False,calendar=calendar)
    assert r['forward']['sessions']==1
    assert r['forward']['policies']['majority']['benchmark_return']==pytest.approx(.1)
    assert r['forward']['policies']['majority']['metrics'] is None
    assert store.get_state(e.decision_key('SPY',next_days[-1])) is None
    r2=e.run_symbol(store,'SPY',new,660,strategies(),[],'alpaca_sip',future,False,calendar=calendar)
    assert r2['forward']==r['forward']


def test_computation_crossing_midnight_cannot_create_a_decision(store,monkeypatch):
    bars=history();now=sample_time(bars);day=bars[-1]['t'][:10]
    monkeypatch.setattr(e,'fit',lambda *a:frozen_fixture(bars,now))
    r=e.run_symbol(store,'SPY',bars,660,strategies(),[],'alpaca_sip',now,True,
                   clock=lambda:now+timedelta(days=1))
    assert r['forward_decision_saved'] is False
    assert store.get_state(e.decision_key('SPY',day)) is None
