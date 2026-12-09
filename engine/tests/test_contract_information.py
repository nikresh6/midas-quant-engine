from datetime import datetime,timezone,timedelta
import pytest
from midas import contract_information as c, early_contracts as early, alternative_ingestion as ingest
from midas.storage import Storage

NOW=datetime(2026,12,9,22,tzinfo=timezone.utc)
PUB=datetime(2026,12,9,19,tzinfo=timezone.utc)
OBS=PUB+timedelta(minutes=15)
CAL=[{'date':'2026-12-08','open':'09:30','close':'16:00'},
     {'date':'2026-12-09','open':'09:30','close':'16:00'}]
LEGACY={'BA':('THE BOEING COMPANY',12927)}

def event(**kwargs):
    return {'id':'fixture','symbol':'BA','issuer_cik':12927,'source':early.DOD,
            'contract_number':'W91CRB21D5003','modification':'P00001',
            'amount':1e9,'incremental_obligation':3e8,'publication_date':'2026-12-09',
            'publication_at':PUB.isoformat(),'publication_precision':'provider_timestamp',
            'observed_at':OBS.isoformat(),'url':'https://www.war.gov/News/Contracts/Contract/Article/1/test',
            'provenance':{'provider':early.DOD,'mapping':'exact reviewed issuer name'},**kwargs}

@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'contract-score.sqlite'))
    return Storage()

def good_news():return {'status':'no_match_in_bounded_search','hits':[]}
def good_price():return {'status':'measured','through_decision':{'excess_return':.001}}
def good_rev():return {'annual_revenue':1e10,'filed':'2026-02-10'}

def test_weights_and_candidate_remains_research_only():
    r=c.score(event(),NOW,[],good_news(),good_price(),good_rev())
    assert sum(c.WEIGHTS.values())==100 and r['coverage']==100
    assert r['research_candidate'] and r['opportunity_score']>=75
    assert not r['qualified'] and not r['trade_eligible'] and not r['first_public_disclosure_verified']
    assert r['timing']['discovery_latency_minutes']==15
    assert c.score(event(publication_at=None,publication_precision='date_only'),NOW,[],good_news(),good_price(),good_rev())['opportunity_score'] is None
    assert not c.score(event(),NOW,[],{'status':'unavailable'},good_price(),good_rev())['research_candidate']
    assert not c.score(event(),NOW,[{'id':'older'}],good_news(),good_price(),good_rev())['research_candidate']
    assert not c.score(event(),NOW,[],good_news(),{'status':'measured','through_decision':{'excess_return':.04}},good_rev())['research_candidate']
    assert c.score(event(incremental_obligation=None),NOW,[],good_news(),good_price(),good_rev())['opportunity_score'] is None

def test_action_date_never_establishes_prior_reporting():
    row=event()
    tx={'id':'transaction','source':'USAspending','symbol':'BA','event_date':'2026-12-01',
        'observed_at':(OBS+timedelta(minutes=1)).isoformat(),
        'provenance':{'contract_number':'W91CRB-21-D-5003','modification':'P00001'}}
    assert c.prior_records(row,[],[tx],NOW)==[]
    tx['observed_at']=(OBS-timedelta(minutes=1)).isoformat()
    assert c.prior_records(row,[],[tx,tx],NOW)[0]['publication_date'] is None
    assert len(c.prior_records(row,[],[tx,tx],NOW))==1
    other=event(id='older',modification='P00002',observed_at=(OBS-timedelta(hours=1)).isoformat())
    assert c.prior_records(row,[other],[],NOW)==[]

def test_news_seendate_not_publication_and_mirrored_origin_excluded():
    row=event()
    payload={'articles':[
        {'title':'Award W91CRB-21-D-5003','url':'https://example.com/news/123','seendate':'20261209T181500Z'},
        {'title':'Official','url':'https://www.defense.gov/News/Contracts/Contract/Article/1/test','seendate':'20261209T191500Z'},
        {'title':'Future','url':'https://example.com/future','seendate':'20261210T191500Z'}]}
    hits,bad,truncated=c.news_hits(payload,row,PUB-timedelta(days=7),NOW)
    assert len(hits)==1 and hits[0]['publication_at'] is None
    assert hits[0]['exact_id_in_visible_metadata'] and bad==1 and not truncated

def test_price_reaction_requires_aligned_completed_bars():
    def bar(end,close):return {'t':(end-timedelta(minutes=5)).isoformat(),'c':close,'v':100}
    last=datetime(2026,12,9,21,tzinfo=timezone.utc)
    payload={'bars':{'BA':[bar(PUB,100),bar(last,102),bar(NOW+timedelta(minutes=5),999)],
                     'SPY':[bar(PUB,100),bar(last,101)]}}
    r=c.reaction_from_bars(payload,'BA',PUB,OBS,NOW,CAL)
    assert r['status']=='measured' and r['through_decision']['excess_return']==pytest.approx(.01)
    assert r['through_discovery'] is None
    payload['bars']['SPY'].pop()
    assert c.reaction_from_bars(payload,'BA',PUB,OBS,NOW,CAL)['status']=='unavailable'
    assert c.reaction_from_bars(payload,'BA',last+timedelta(minutes=1),NOW,NOW,CAL)['status']=='unavailable'

def test_revenue_excludes_same_day_and_future_filings():
    r=event()
    data={'BA':{'issuer_cik':12927,'facts':{'revenue':{'value':100,'filed':'2026-12-09','period_end':'2025-12-31'}}}}
    assert c.revenue_at(data,r,NOW) is None
    data['BA']['facts']['revenue']['filed']='2026-02-01'
    assert c.revenue_at(data,r,NOW)['annual_revenue']==100

def test_session_atomic_and_separate_forward_cohorts(store,monkeypatch):
    store.set_state(early.KEY,{'observations':[event(),event(id='duplicate',observed_at=(OBS+timedelta(minutes=1)).isoformat())]})
    monkeypatch.setattr(c,'news_check',lambda *args:good_news())
    monkeypatch.setattr(c,'reaction',lambda *args:good_price())
    monkeypatch.setattr(c.ingest,'fundamentals',lambda *args:({'BA':{'issuer_cik':12927,'facts':{'revenue':{'value':1e10,'filed':'2026-02-01','period_end':'2025-12-31'}}}},{}))
    result=c.run_step(store,None,CAL,NOW,LEGACY,clock=lambda:NOW)
    assert result['status']=='completed' and result['assessed']==1 and result['research_candidates']==1
    journal=store.get_state(c.JOURNAL+'2026-12-09')
    assert journal['assessments'][0]['assessment']['trade_eligible'] is False
    state=store.get_state(c.KEY)
    assert len(state['forward']['pending'])==1 and state['forward']['pending'][0]['source']=='Early contract candidate'
    assert c.run_step(store,None,CAL,NOW,LEGACY,clock=lambda:NOW)['status']=='already_saved'
    assert store.get_state('simulation:family:v2:alternative') is None
    assert not store.commit_contract_score_session(None,{**state,'last_session':'2026-12-10'},{**journal,'session':'2026-12-10'})
    assert store.get_state(c.JOURNAL+'2026-12-10') is None

def test_dated_disclosure_not_backfilled_as_candidate(store):
    store.set_state(early.KEY,{'observations':[event(publication_at=None,publication_precision='date_only')]})
    r=c.run_step(store,None,CAL,NOW,LEGACY,clock=lambda:NOW)
    assert r['status']=='completed' and r['research_candidates']==0
    assert store.get_state(c.KEY)['forward']['pending'][0]['source']=='Early contract unscored'


def test_queue_reserves_fresh_slots_and_preserves_controls():
    old=[(str(i),event(id=str(i),publication_at=None,publication_precision='date_only')) for i in range(10)]
    fresh=[('fresh'+str(i),event(id='fresh'+str(i))) for i in range(8)]
    chosen=c.select_groups(old+fresh,NOW)
    assert len(chosen)==8 and sum(g.startswith('fresh') for g,_ in chosen)==6
    assert c.select_groups(old+fresh,NOW,0)==[]
    assert c.group({'contract_number':'W91CRB21D5003'}) is None
