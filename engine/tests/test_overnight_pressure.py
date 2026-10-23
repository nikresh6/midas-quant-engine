"""Synthetic daily fixtures only. No synthetic performance or fills published."""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import numpy as np
import pytest
from midas import core, learning, pipeline, research
from midas.evidence import data_fingerprint
from test_pipeline import setup_store


def candidate(k=3):
    return core.Strategy('pressure','overnight_pressure',k,20)


def observations(n=710):
    rng=np.random.default_rng(908)
    closes=100*np.exp(np.cumsum(rng.normal(.0003,.012,n)))
    opens=np.r_[closes[0],closes[:-1]*np.exp(rng.normal(0,.009,n-1))]
    return closes,opens


def bars(n=710):
    c,o=observations(n)
    first=datetime(2023,1,3,tzinfo=ZoneInfo('America/New_York'))
    return [{'t':(first+timedelta(days=i)).isoformat(),'c':float(c[i]),'o':float(o[i])} for i in range(n)]


def oracle(c,o,k):
    positions=[]
    for t in range(len(c)):
        count=0
        if t>=20:
            for i in range(t-19,t+1):
                if o[i]>c[i-1] and c[i]<o[i]: count+=1
                elif o[i]<c[i-1] and c[i]>o[i]: count-=1
        positions.append(float(t>=20 and count>=k))
    return np.array(positions)


@pytest.mark.parametrize('k',[3,5,7])
def test_scalar_oracle_causality_scale_and_bounded_memory(k):
    c,o=observations()
    actual=core.signal(candidate(k),c,opens=o)
    np.testing.assert_array_equal(actual,oracle(c,o,k))
    assert set(actual)<={0.,1.}
    for end in (19,20,21,125,444):
        np.testing.assert_array_equal(actual[:end],core.signal(candidate(k),c[:end],opens=o[:end]))
    np.testing.assert_array_equal(actual,core.signal(candidate(k),c*3.5,opens=o*3.5))
    np.testing.assert_array_equal(actual[220:],core.signal(candidate(k),c[200:],opens=o[200:])[20:])


def test_count_threshold_ties_and_window_exit():
    c=np.full(50,100.)
    o=c.copy()
    o[1:4]=101.  # Three positive-overnight/negative-daytime events.
    result=core.signal(candidate(),c,opens=o)
    assert not result[:20].any()
    assert result[20]==1 and result[21]==0  # Session 1 leaves the window.
    o[10]=99.  # Opposite event subtracts one; it is not just a raw event count.
    assert not core.signal(candidate(),c,opens=o).any()


def test_equal_close_paths_can_generate_opposite_signals_from_real_opens():
    c=np.full(100,100.)
    assert core.signal(candidate(),c,opens=np.full(100,101.))[-1]==1
    assert core.signal(candidate(),c,opens=np.full(100,99.))[-1]==0
    assert core.signal(candidate(),c,opens=c)[-1]==0


@pytest.mark.parametrize('opens',[None,100.,[100.]*19,[100.]*21,[np.nan]*20,[0.]*20,[np.inf]*20,[[100.]*20]])
def test_missing_invalid_and_unaligned_opens_fail(opens):
    with pytest.raises(ValueError): core.signal(candidate(),np.full(20,100.),opens=opens)


@pytest.mark.parametrize('fast,slow',[(2,20),(5,21),(5.,20),(True,20)])
def test_invalid_parameter_semantics(fast,slow):
    with pytest.raises(ValueError): core.Strategy('bad','overnight_pressure',fast,slow).validate()


@pytest.mark.parametrize('bps',[8,16,32])
def test_next_return_transition_cost_accounting(bps):
    c,o=observations()
    w=oracle(c,o,3)
    net=[]
    for i in range(len(c)-1):
        prior=w[i-1] if i else 0
        net.append(w[i]*(c[i+1]/c[i]-1)-abs(w[i]-prior)*bps/10000)
    np.testing.assert_allclose(core.backtest(candidate(),c,bps,opens=o),net,atol=1e-14)
    split=core.split_backtest(candidate(),c,cost_bps=bps,opens=o)
    cut=int(len(c)*core.TRAIN_SHARE)-1
    assert split['train']==core.metrics(net[:cut])
    np.testing.assert_allclose(split['test_returns'],net[cut:])
    assert core.training_result(candidate(),c,cost_bps=bps,opens=o)==core.metrics(net[:cut])


def test_training_only_slices_both_price_vectors(monkeypatch):
    c,o=observations()
    candidates=[candidate(k) for k in (3,5,7)]
    cut=int(len(c)*core.TRAIN_SHARE)
    seen=[]
    original=core.signal
    def spy(s,prices,*,opens=None):
        seen.append((len(prices),len(opens)))
        np.testing.assert_array_equal(prices,c[:cut])
        np.testing.assert_array_equal(opens,o[:cut])
        return original(s,prices,opens=opens)
    monkeypatch.setattr(core,'signal',spy)
    monkeypatch.setattr(learning,'signal',spy)
    before=learning.walk_forward_optimize(candidates,c,opens=o)
    altered_c,altered_o=c.copy(),o.copy()
    altered_c[cut:]*=np.exp(np.linspace(0,3,len(c)-cut))
    altered_o[cut:]*=.01
    assert before==learning.walk_forward_optimize(candidates,altered_c,opens=altered_o)
    assert seen==[(cut,cut)]*12


def test_training_helper_does_not_use_future_opens_and_rejects_misalignment():
    c,o=observations()
    cut=int(len(c)*core.TRAIN_SHARE)
    before=core.training_result(candidate(),c,opens=o)
    changed=o.copy()
    changed[cut:]*=5
    assert before==core.training_result(candidate(),c,opens=changed)
    for invalid in (None,100.,o[:-1],o[:,None]):
        with pytest.raises(ValueError): core.training_result(candidate(),c,opens=invalid)


@pytest.mark.parametrize('bad',['missing','zero','duplicate_date','naive'])
def test_daily_provider_validation(bad):
    b=bars(40)
    if bad=='missing': b[4].pop('o')
    elif bad=='zero': b[4]['o']=0
    elif bad=='duplicate_date': b[4]['t']=b[3]['t']
    else: b[4]['t']='2023-01-07T00:00:00'
    with pytest.raises(ValueError): core.daily_open_prices(b)


def test_new_york_session_dates_not_utc_dates():
    b=[{'t':'2026-10-20T23:30:00Z','o':100.}, {'t':'2026-10-21T00:30:00Z','o':101.}]
    with pytest.raises(ValueError): core.daily_open_prices(b)


def test_pipeline_plumbing_diagnostics_and_open_fingerprint():
    b=bars()
    idea=research.daily_idea(date(2026,10,23))
    result=pipeline.evaluate('SPY',b,idea,'daily',20)
    c,o=observations()
    expected=learning.walk_forward_optimize(idea['candidates'],c,opens=o)
    assert result['fast']==expected['selected'].fast
    cut=int(len(c)*.55)-1
    for s,t in zip(idea['candidates'],result['optimization']['trials']):
        assert t['out_of_sample']==core.metrics(core.backtest(s,c,opens=o)[cut:])
    assert len(result['gates'])==8
    changed=[dict(row) for row in b]
    changed[-1]['o']*=1.01
    assert data_fingerprint(b)==data_fingerprint(changed)
    assert data_fingerprint(b,True)!=data_fingerprint(changed,True)
    assert result['data_fingerprint']==data_fingerprint(b,True)
    with pytest.raises(ValueError,match='daily-only'):
        pipeline.evaluate('SPY',b,idea,'hourly',20)
    b[-1].pop('o')
    with pytest.raises(ValueError): pipeline.evaluate('SPY',b,idea,'daily',20)


def test_hourly_cycle_excludes_daily_family(monkeypatch):
    called=[]
    class Broker:
        def hourly_bars(self,*args): return {s:[] for s in pipeline.SYMBOLS}
    class Store:
        def add_research(self,*args): pass
        def add_experiment(self,*args): pass
        def event(self,*args): pass
    def evaluate(symbol,data,idea,period,sims):
        assert all(s.family!='overnight_pressure' for s in idea['candidates'])
        called.append(symbol)
        return {'symbol':symbol,'strategy_key':symbol+':trend:20:80',
                'selection_informative':False,'gates':{'min_holdout_trades':False},
                'passed_research_gates':False,'robustness':{'simulations':0,'sharpe_p05':None}}
    monkeypatch.setattr(pipeline,'Alpaca',Broker)
    monkeypatch.setattr(pipeline,'Storage',Store)
    monkeypatch.setattr(pipeline,'evaluate',evaluate)
    pipeline.run_research('hourly',datetime(2026,10,23,13,tzinfo=ZoneInfo('America/New_York')))
    assert len(called)==5


def test_immutable_date_pool_and_no_future_registration():
    old=research.DAILY_IDEA_OVERRIDES['2026-10-16']
    assert old[0]=='variance_ratio' and old[2]==((2,126),(4,126),(8,126))
    with pytest.raises(TypeError): research.DAILY_IDEA_OVERRIDES['2026-10-23']=()
    assert research.latest_dated_idea(date(2026,10,22))['family']=='variance_ratio'
    assert research.latest_dated_idea(date(2026,10,24))['family']=='overnight_pressure'
    pool=research.diversified_idea(date(2026,10,23))['candidates']
    assert len(pool)<=12
    assert {'overnight_pressure','trend','reversion'}<={s.family for s in pool}


def test_shadow_requires_real_opens_and_does_not_backfill(tmp_path,monkeypatch):
    store=setup_store(tmp_path,monkeypatch)
    b=bars(500)
    bad=[{k:v for k,v in row.items() if k!='o'} for row in b]
    with pytest.raises(ValueError): store.observe_shadow('SPY',bad,[candidate()])
    assert store.shadow_leaders()==[]
    assert store.observe_shadow('SPY',b,[candidate()])=={'recorded':1,'resolved':0}
    assert store.observe_shadow('SPY',b,[candidate()])=={'recorded':0,'resolved':0}
    # Catchup can grade prior observations, but creates no backdated signals.
    more=bars(501)
    for row in more: row.pop('o')
    assert store.observe_shadow('SPY',more,[candidate()],record_signals=False)=={'recorded':0,'resolved':1}
    row=store.shadow_leaders(min_observations=60)[0]
    assert row['observations']==1 and row['eligible_shadow'] is False


def test_zero_events_skip_absolute_bootstrap():
    b=bars()
    for row in b: row['o']=row['c']=100.
    r=pipeline.evaluate('SPY',b,{'candidates':[candidate()]},'daily',10000)
    assert r['robustness']['simulations']==0 and r['robustness']['sharpe_p05'] is None
    assert not r['passed_research_gates']


def test_changed_open_cannot_borrow_stress_or_overwrite_history(tmp_path,monkeypatch):
    store=setup_store(tmp_path,monkeypatch)
    b=bars()
    idea={'candidates':[candidate()]}
    old=pipeline.evaluate('SPY',b,idea,'daily',20)
    b[-1]['o']*=1.05
    current=pipeline.evaluate('SPY',b,idea,'daily',20)
    assert old['asof']==current['asof']
    assert store.add_experiment('daily',old)
    assert store.add_experiment('daily',current)
    assert not store.add_experiment('daily',current)
    store.add_research(old)
    latest=store.strategy_dashboard(['SPY'],[candidate()])[0]['evaluations']['daily']
    assert latest['data_fingerprint']==current['data_fingerprint']
    assert 'result' not in latest
