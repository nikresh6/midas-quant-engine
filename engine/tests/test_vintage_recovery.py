"""Synthetic fixtures only. No test observations are production evidence."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import numpy as np
import pytest
from midas.matching import fit, evaluate
from midas.matching_runtime import run_matching
from midas.vintage_recovery import Recovery, load_model, digest
from midas.diagnostics import research_health
from test_matching import store


def bars(n=902):
    d=datetime(2016,1,4,5,tzinfo=timezone.utc)
    dates=[]
    while len(dates)<n:
        if d.weekday()<5: dates.append(d.isoformat())
        d+=timedelta(days=1)
    prices=100*np.exp(np.cumsum(np.random.default_rng(32).normal(.0003,.012,n)))
    return [{'t':t,'c':float(p),'v':1000} for t,p in zip(dates,prices)]


class Broker:
    def __init__(self,data): self.data=data;self.calls=0
    def daily_bars(self,symbols,**kwargs):
        assert kwargs['feed']=='sip' and kwargs['start'].startswith('2016-01-01')
        self.calls+=1
        return {s:deepcopy(self.data[s]) for s in symbols}


def setup(tmp_path,monkeypatch):
    db=store(tmp_path,monkeypatch);b=bars()
    m=fit(b[:900]);key='analog-model:analog-v1:SPY';db.state_once(key,m)
    old='analog-outcome:'+m['id']+':SPY:2019-01-01'
    db.state_once(old,{'date':'2019-01-01','signal':1.,'return':.01,'benchmark_return':.02})
    revised=deepcopy(b)
    for x in revised:x['c']*=.99
    now=datetime.fromisoformat(b[-1]['t']).replace(hour=22)
    import midas.matching_runtime as runtime
    monkeypatch.setattr(runtime,'evaluate',lambda bars,model:evaluate(bars,model=model,simulations=5))
    return db,b,revised,m,key,old,now


def test_recovery_preserves_parent_and_journal_without_inherited_sessions(tmp_path,monkeypatch):
    db,b,revised,m,key,old,now=setup(tmp_path,monkeypatch)
    broker=Broker({'SPY':revised});recovery=Recovery(db,broker,now)
    result=run_matching(db,'SPY',revised,now,False,recovery)
    new=load_model(db,key)
    assert new['id']!=m['id'] and new['parent_model_id']==m['id']
    assert new['training_count']==m['training_count'] and new['training_end']==m['training_end']
    assert db.get_state(key)==m and db.get_state(old)['return']==.01
    assert result['forward']['sessions']==0 and not result['readiness']['ready']
    assert db.state_prefix('analog-decision:'+new['id']+':SPY:')==[]
    audit=db.get_state(result['vintage_recovery']['audit_key'])
    assert audit['parent_model']==m and audit['paper_authorization'] is False
    assert db.get_state(audit['source_key'])['data']=={'SPY':revised}
    again=run_matching(db,'SPY',revised,now,False,recovery)
    assert again['model_id']==new['id'] and broker.calls==1
    assert again['vintage_recovery']==result['vintage_recovery']
    assert all(len(k)<120 for k in [audit['source_key'],result['vintage_recovery']['audit_key']])


@pytest.mark.parametrize('failure',['refetch','archive','boundary','provider','race'])
def test_recovery_failure_keeps_original_model_and_forward_rows(tmp_path,monkeypatch,failure):
    db,b,revised,m,key,old,now=setup(tmp_path,monkeypatch)
    fetched=deepcopy(revised)
    if failure=='refetch':fetched[100]['c']*=1.001
    if failure=='boundary':
        revised[494]['t']=revised[494]['t'].replace('05:00','06:00')
        # Change the session date without disturbing surrounding ordering.
        m['training_end']='2000-01-01';db.set_state(key,m)
    if failure=='provider':db.set_state('research-history-provider:v3','yahoo_cache')
    if failure=='archive':
        once=db.state_once
        monkeypatch.setattr(db,'state_once',lambda k,v:None if k.startswith('vintage-data:') else once(k,v))
    if failure=='race':monkeypatch.setattr(db,'compare_vintage_pointer',lambda *args:False)
    with pytest.raises(ValueError):
        run_matching(db,'SPY',revised,now,False,Recovery(db,Broker({'SPY':fetched}),now))
    assert db.get_state(key)==m and load_model(db,key)==m
    assert db.get_state(old)['return']==.01
    assert db.get_state('analog-latest:SPY')['status']=='EVALUATION_BLOCKED'
    assert db.get_state('vintage-active:'+digest(key)) is None


def test_reverting_prices_does_not_reuse_original_model_sessions(tmp_path,monkeypatch):
    db,b,revised,m,key,old,now=setup(tmp_path,monkeypatch)
    first=run_matching(db,'SPY',revised,now,False,Recovery(db,Broker({'SPY':revised}),now))
    reverted=run_matching(db,'SPY',b,now,False,Recovery(db,Broker({'SPY':b}),now))
    assert reverted['model_id'] not in (m['id'],first['model_id'])
    assert reverted['forward']['sessions']==0 and db.get_state(old)['return']==.01


def test_fixed_boundary_training_is_independent_of_holdout():
    b=bars();m=fit(b,training_count=495)
    for x in b[495:]:x['c']*=10
    assert fit(b,training_count=495)==m
    with pytest.raises(ValueError):fit(b,training_count=600)


def test_pointer_compare_and_swap_and_corruption_fail_closed(tmp_path,monkeypatch):
    db,b,revised,m,key,old,now=setup(tmp_path,monkeypatch)
    pkey='vintage-active:'+digest(key)
    assert db.compare_vintage_pointer(pkey,None,{'model_digest':'one'})
    assert not db.compare_vintage_pointer(pkey,None,{'model_digest':'two'})
    assert not db.compare_vintage_pointer(pkey,'wrong',{'model_digest':'two'})
    assert db.compare_vintage_pointer(pkey,'one',{'model_digest':'two'})
    with pytest.raises((ValueError,KeyError)):load_model(db,key)
    with pytest.raises(ValueError):db.compare_vintage_pointer('paper-flag',None,{})


def test_completed_partial_job_degrades_health_without_erasing_job(tmp_path,monkeypatch):
    db=store(tmp_path,monkeypatch);now=datetime(2026,12,4,11,tzinfo=timezone.utc)
    db.set_state('scheduler_heartbeat',{'started_at':now.isoformat()})
    key='research:daily:20261203:close:v3';assert db.claim_job(key)
    db.complete_job(key,'completed',{'errors':['Frozen history mismatch']})
    health=research_health(db,now)
    assert health['status']=='degraded' and health['partial_periods']==[key]
    assert health['component_errors'][key]==['Frozen history mismatch']
    assert health['latest_jobs']['daily']['status']=='completed'


def test_manual_verification_cannot_hide_failed_scheduled_cycle(tmp_path,monkeypatch):
    db=store(tmp_path,monkeypatch);now=datetime(2026,12,5,11,tzinfo=timezone.utc)
    db.set_state('scheduler_heartbeat',{'started_at':now.isoformat()})
    close='research:daily:20261204:close:v3'
    check='research:daily:20261205:verification:v3'
    assert db.claim_job(close)
    db.complete_job(close,'completed',{'errors':['Frozen history mismatch']})
    assert db.claim_job(check)
    db.complete_job(check,'completed',{'errors':[]})
    health=research_health(db,now)
    assert health['status']=='degraded'
    assert health['latest_jobs']['daily']['key']==close
    assert health['latest_verification']['key']==check


def test_source_archive_corruption_blocks_recovered_model(tmp_path,monkeypatch):
    db,b,revised,m,key,old,now=setup(tmp_path,monkeypatch)
    result=run_matching(db,'SPY',revised,now,False,Recovery(db,Broker({'SPY':revised}),now))
    db.set_state(result['vintage_recovery']['source_key'],{'data':{}})
    with pytest.raises(ValueError,match='source archive'):
        load_model(db,key)


def test_market_fingerprint_recovery_keeps_original_boundary(tmp_path,monkeypatch):
    from midas.market_state import build,historical_twins
    db=store(tmp_path,monkeypatch)
    data={s:bars(902) for s in ['SPY','QQQ','IWM','TLT','GLD']}
    original={s:b[:900] for s,b in data.items()}
    _,previous=historical_twins(original)
    key='market-state:model:v4:alpaca_sip';db.state_once(key,previous)
    for b in data['TLT']:b['c']*=.99
    now=datetime.fromisoformat(data['SPY'][-1]['t']).replace(hour=22)
    with pytest.raises(ValueError,match='vintage'):historical_twins(data,previous)
    _,_,_,candidate=build(data,previous['training_count'])
    reports,candidate=historical_twins(data,candidate)
    audit=Recovery(db,Broker(data),now).publish(key,previous,candidate,data)
    assert digest(db.get_state(key))==digest(previous) and digest(load_model(db,key))==digest(candidate)
    assert candidate['training_end']==previous['training_end']
    assert all(r['paper_selection_enabled'] is False for r in reports.values())
    assert audit['forward_sessions_inherited']==0


def test_verification_endpoint_does_not_call_funds_or_record_signals(tmp_path,monkeypatch):
    from fastapi.testclient import TestClient
    from midas import api
    db=store(tmp_path,monkeypatch);calls=[]
    monkeypatch.setenv('MIDAS_API_TOKEN','test-token')
    monkeypatch.setattr(api,'Storage',lambda:db)
    monkeypatch.setattr(api,'run_research',lambda period,now,record_forward:calls.append(record_forward) or {'errors':[]})
    monkeypatch.setattr(api,'_fund_job',lambda:pytest.fail('No fund work allowed'))
    client=TestClient(api.app)
    assert client.post('/v1/jobs/verify-research').status_code==401
    response=client.post('/v1/jobs/verify-research',headers={'X-Midas-Token':'test-token'})
    assert response.status_code==202 and response.json()['fund_work'] is False
    assert calls==[False]


def full(rows):
    """Bars with every field the provider sends."""
    return [{**b,'o':b['c'],'h':b['c']*1.01,'l':b['c']*.99,'n':50,'vw':b['c']} for b in rows]


def test_recovery_accepts_volume_still_being_counted_on_the_newest_session(tmp_path,monkeypatch):
    # Trades keep being added after the close, so two correct downloads differ there.
    db,b,revised,m,key,old,now=setup(tmp_path,monkeypatch)
    snapshot=full(revised);later=deepcopy(snapshot)
    later[-1].update(v=1400,n=61,vw=later[-1]['vw']*1.0001)
    result=run_matching(db,'SPY',snapshot,now,False,Recovery(db,Broker({'SPY':later}),now))
    assert result['vintage_recovery'] and load_model(db,key)['parent_model_id']==m['id']
    assert load_model(db,key)['recovery_version']=='verified-vintage-revision-v2'
    audit=db.get_state(result['vintage_recovery']['audit_key'])
    assert audit['verification_rule']=='verified-vintage-revision-v2' and 'newest session' in audit['verification']
    assert audit['paper_authorization'] is False and audit['forward_sessions_inherited']==0
    assert db.get_state(audit['source_key'])['data']=={'SPY':snapshot}
    assert db.get_state(key)==m and db.get_state(old)['return']==.01


@pytest.mark.parametrize('row,change',[(-1,{'c':101.}),(-1,{'o':101.}),(-1,{'h':1e6}),(-1,{'l':.5}),
                                       (-2,{'v':1001}),(-2,{'n':51}),(-2,{'vw':1.}),(100,{'v':1001}),(-1,{'new':1}),(-1,None),(-2,None)])
def test_recovery_still_refuses_any_other_difference(tmp_path,monkeypatch,row,change):
    db,b,revised,m,key,old,now=setup(tmp_path,monkeypatch)
    snapshot=full(revised);later=deepcopy(snapshot)
    if change is None:del later[row]
    else:later[row].update(change)
    with pytest.raises(ValueError,match='Verification refetch differs'):
        run_matching(db,'SPY',snapshot,now,False,Recovery(db,Broker({'SPY':later}),now))
    assert load_model(db,key)==m and db.get_state('vintage-active:'+digest(key)) is None


def test_market_fingerprint_repairs_after_a_dividend_while_volume_grows(tmp_path,monkeypatch):
    from midas import market_freshness as fresh
    from midas.market_state import historical_twins
    db=store(tmp_path,monkeypatch);base={s:full(bars(902)) for s in fresh.SYMBOLS}
    _,previous=historical_twins({s:b[:901] for s,b in base.items()})
    key='market-state:model:v4:alpaca_sip';db.state_once(key,previous)
    now=datetime.fromisoformat(base['SPY'][-1]['t']).replace(hour=22);day=base['SPY'][-1]['t'][:10]
    class Live:
        calls=0
        def daily_bars(self,symbols,**kwargs):
            self.calls+=1;out={}
            for s in symbols:
                rows=deepcopy(base[s])
                for b in rows[:-2]:b['c']*=.997
                rows[-1]['v']+=self.calls*10;rows[-1]['n']+=self.calls
                out[s]=rows
            return out
    result=fresh.repair_if_stale(db,Live(),[{'date':day,'open':'09:30','close':'13:00'}],now)
    assert result['status']=='current' and result['vintage_recovery']['forward_sessions_inherited']==0
    assert db.job_status('research:market-fingerprint:'+day)['status']=='completed'
    assert digest(db.get_state(key))==digest(previous)!=digest(load_model(db,key))
    assert load_model(db,key)['training_end']==previous['training_end']
