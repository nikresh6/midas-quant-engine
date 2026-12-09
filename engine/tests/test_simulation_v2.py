"""Synthetic integration: independent research sleeves, never broker orders."""
from datetime import datetime,timezone
from copy import deepcopy
import pytest
from midas import simulation as sim
from midas import experimental_funds as funds
from midas.storage import Storage


def now(day):
    return datetime.fromisoformat(day+'T22:00:00+00:00')


@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'funds.sqlite'))
    return Storage()


class Broker:
    def get(self,path,**kwargs):
        if path=='/v2/calendar':
            return [{'date':s,'close':'16:00'} for s in ('2026-12-03','2026-12-04','2026-12-07','2026-12-08')
                    if kwargs['params']['start']<=s<=kwargs['params']['end']]
        raise AssertionError('unexpected broker endpoint: '+path)


def assessment(score):
    return {'score':score,'coverage':100,'decision':'buy' if score>=75 else 'watch' if score>=55 else 'pass',
            'parts':[{'key':k,'value':score,'weight':v} for k,v in sim.ALT_WEIGHTS.items()]}


def event(id,symbol,score=60,**extra):
    return {'id':id,'symbol':symbol,'source':'USAspending','title':'Synthetic contract',
            'amount':1e6,'event_date':'2026-12-04','observed_at':'2026-12-04T21:50:00+00:00',
            'test_score':score,**extra}


def test_cash_position_conservation_and_expiry():
    f=sim.empty();f['strategy_id']='test'
    sim.advance(f,'2026-12-03',{},now('2026-12-03'),'2026-12-02')
    assert sim.plan_buy(f,'SPY','2026-12-03',{},.2,5)=='buy_planned'
    sim.advance(f,'2026-12-04',{'SPY':{'open':100.,'close':110.}},now('2026-12-04'),'2026-12-03')
    trade=f['trades'][0];q=trade['qty']
    assert f['cash']==pytest.approx(10000-q*100.1)
    assert f['equity']==pytest.approx(f['cash']+q*110)
    assert trade['adverse_cost']==pytest.approx(q*.1)
    assert sim.plan_binary(f,'SPY','2026-12-04',{},0.)=='sell_planned'
    sim.advance(f,'2026-12-07',{'SPY':{'open':120.,'close':121.}},now('2026-12-07'),'2026-12-04')
    assert f['equity']==pytest.approx(10000+q*(119.88-100.1))
    assert not f['positions'] and len({x['fill_id'] for x in f['trades']})==2
    same=deepcopy(f)
    sim.advance(f,'2026-12-07',{},now('2026-12-07'),'2026-12-04')
    assert f==same
    with pytest.raises(ValueError):sim.advance(f,'2026-12-04',{},now('2026-12-04'))
    assert sim.plan_buy(f,'QQQ','2026-12-07',{},.2,5)=='buy_planned'
    sim.advance(f,'2026-12-08',{'QQQ':{'open':float('nan'),'close':100.}},now('2026-12-08'),'2026-12-07')
    assert f['execution_audit'][0]['result']=='expired_missing_price'


def test_migration_and_atomic_compare_and_swap(store):
    legacy=funds.initialize(store);legacy['alternative']['cash']=9500;legacy['alternative']['equity']=9500
    store.set_state(funds.KEY,legacy)
    state=funds.initialize_family(store,'alternative')
    assert state['primary']['cash']==9500 and state['shadows']['alternative-55-v1']['cash']==10000
    previous=deepcopy(state)
    state['last_session']='2026-12-04'
    snapshot={'family':'alternative','session':'2026-12-04','signals':[]}
    assert store.commit_fund_session('alternative',None,state,snapshot)
    assert not store.commit_fund_session('alternative',None,state,snapshot)
    assert store.get_state(funds.KEY)==legacy
    assert store.get_state('simulation:session:v2:alternative:2026-12-04')==snapshot
    assert funds.initialize_family(store,'alternative')['last_session']=='2026-12-04'
    assert funds.read_funds(store)['alternative']['cash']==9500
    assert funds.initialize_family(store,'quant')['primary']=={**legacy['quant'],'strategy_id':'etf-primary'}


def test_fixed_trend_decision_requires_same_day_provenance(store):
    with store.connect() as db:
        db.execute("INSERT INTO strategy_shadows(strategy_key,symbol,bar_time,close_price,signal,created_at,evidence_policy) VALUES (?,?,?,?,?,?,?)",
                   ('SPY:trend:20:80','SPY','2026-12-04T05:00:00Z',100,1,'2026-12-04T21:40:00','delayed-v3'))
        db.execute("INSERT INTO strategy_shadows(strategy_key,symbol,bar_time,close_price,signal,created_at,evidence_policy) VALUES (?,?,?,?,?,?,?)",
                   ('QQQ:trend:20:80','QQQ','2026-12-04T05:00:00Z',100,1,'2026-12-05T21:40:00','delayed-v3'))
    assert store.fixed_trend_decision('SPY','2026-12-04',now('2026-12-04'))['signal']==1
    assert store.fixed_trend_decision('QQQ','2026-12-04',now('2026-12-04')) is None


def test_two_families_and_shadow_fills_end_to_end(store,monkeypatch):
    broker=Broker()
    monkeypatch.setattr(funds,'prices',lambda broker,symbols,day,now:{s:{'open':100.,'close':105.} for s in symbols})
    monkeypatch.setattr(funds,'collect_sources',lambda now,seen,*args:([event('a','RTX'),event('b','BA',80),
                           event('c','LMT',90,research_only=True),event('d','IBM',30)],{}))
    monkeypatch.setattr('midas.event_scoring.score_event',lambda e,*args:assessment(e['test_score']))
    monkeypatch.setattr('midas.event_scoring.recent_moves',lambda *args:{})
    monkeypatch.setattr('midas.event_learning.resolve',lambda *args:None)
    monkeypatch.delenv('MIDAS_SEC_USER_AGENT',raising=False)
    monkeypatch.setattr(funds,'etf_decision',lambda store,s,session,now:({'signal':1.,'model_id':'frozen'},'signal_buy') if s=='QQQ' else (None,'no_verified_forward_decision'))
    monkeypatch.setattr(store,'fixed_trend_decision',lambda s,session,now:{'signal':1.,'observed_at':now.isoformat()} if s=='SPY' else None)
    assert funds.run_family(store,broker,now('2026-12-04'),'alternative')['status']=='completed'
    a=funds.read_funds(store)
    assert set(a['alternative']['pending'])=={'BA'}
    assert set(a['shadow_portfolios']['alternative-55-v1']['pending'])=={'RTX','BA'}
    assert set(a['shadow_portfolios']['alternative-65-v1']['pending'])=={'BA'}
    assert a['quant']['last_session'] is None
    assert len(a['signal_registry']['alternative']['signals'])==4
    assert funds.run_family(store,broker,now('2026-12-04'),'quant')['status']=='completed'
    assert funds.run_family(store,broker,now('2026-12-07'),'quant')['status']=='completed'
    assert funds.run_family(store,broker,now('2026-12-07'),'alternative')['status']=='completed'
    out=funds.read_funds(store)
    assert set(out['alternative']['positions'])=={'BA'}
    assert set(out['quant']['positions'])=={'QQQ'}
    assert set(out['shadow_portfolios']['etf-trend-20-80-v1']['positions'])=={'SPY'}
    assert len(out['shadow_portfolios']['alternative-55-v1']['trades'])==2
    assert len(out['benchmarks']['etf-benchmark-v1']['positions'])==5
    assert out['comparisons']['etf-primary']['status']=='aligned'
    assert out['comparisons']['alternative-55-v1']['status']=='aligned'
    assert funds.run_family(store,broker,now('2026-12-07'),'alternative')['status']=='already_saved'
    assert funds.read_funds(store)==out
    assert len(store.get_state('simulation:session:v2:alternative:2026-12-04')['signals'])==4


def test_incomplete_benchmark_cannot_create_fake_alpha():
    f=sim.empty();b=sim.empty()
    sim.advance(f,'2026-12-04',{},now('2026-12-04'),'2026-12-03')
    sim.advance_benchmark(b,'quant','2026-12-04',{},now('2026-12-04'),'2026-12-03')
    sim.advance(f,'2026-12-07',{},now('2026-12-07'),'2026-12-04')
    sim.advance_benchmark(b,'quant','2026-12-07',{'SPY':{'open':100.,'close':110.}},now('2026-12-07'),'2026-12-04')
    assert not b['positions']
    assert sim.compare(f,b)['excess_return'] is None


def test_failure_in_alternative_does_not_block_etf(store,monkeypatch):
    monkeypatch.setattr(funds,'daily_fund_readiness',lambda *a:'ready')
    def execute(store,broker,now,family):
        if family=='alternative':raise RuntimeError('synthetic unavailable')
        return {'status':'completed','family':family}
    monkeypatch.setattr(funds,'run_family',execute)
    result=funds.run_job(store,Broker(),now('2026-12-04'))['families']
    assert result['alternative']['status']=='failed'
    assert result['quant']['status']=='completed'


def test_fixed_score_does_not_waive_required_evidence():
    a=assessment(90)
    a['parts']=[p for p in a['parts'] if p['key'] not in ('source',)]
    assert sim.fixed_event_score(a)==(None,80)
    a=assessment(90)
    a['parts']=[p for p in a['parts'] if p['key'] not in ('confirmation','reaction','source')]
    assert sim.fixed_event_score(a)[0] is None
    a=assessment(60)
    a['parts'][0]['weight']=1
    assert sim.fixed_event_score(a)==(60,100)


def test_snapshot_carries_rejected_signal_policy_and_provenance(store,monkeypatch):
    monkeypatch.setattr(funds,'prices',lambda *a:{})
    monkeypatch.setattr(funds,'collect_sources',lambda *a:([event('rejected','RTX',30,url='https://example.invalid/source')],{}))
    monkeypatch.setattr('midas.event_scoring.score_event',lambda e,*args:assessment(e['test_score']))
    monkeypatch.setattr('midas.event_scoring.recent_moves',lambda *args:{})
    monkeypatch.setattr('midas.event_learning.resolve',lambda *args:None)
    monkeypatch.delenv('MIDAS_SEC_USER_AGENT',raising=False)
    funds.run_family(store,Broker(),now('2026-12-04'),'alternative')
    snap=store.get_state('simulation:session:v2:alternative:2026-12-04')
    assert snap['signals'][0]['url']=='https://example.invalid/source'
    assert all(v=='score_or_evidence_gate' for k,v in snap['signals'][0]['decisions'].items() if k in ('alternative-65-v1','alternative-55-v1','alternative-primary'))
    assert all(v=='source_specific_gate' for k,v in snap['signals'][0]['decisions'].items() if k.endswith('v2') or k=='alternative-risk-v1')
    assert snap['policies']['alternative-55-v1']['threshold']==55
