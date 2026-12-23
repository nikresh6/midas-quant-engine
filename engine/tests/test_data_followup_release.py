"""Isolated acceptance of the follow-up release; never contacts production."""
from datetime import datetime,timezone,timedelta
import requests
import pytest
from fastapi.testclient import TestClient
from midas import early_contracts as e, contract_information as c, experimental_funds as funds, fund_presentation
from midas.storage import Storage

NOW=datetime(2026,12,9,23,tzinfo=timezone.utc)
CAL=[{'date':'2026-12-08','open':'09:30','close':'16:00'},
     {'date':'2026-12-09','open':'09:30','close':'16:00'}]
URL='https://www.war.gov/News/Contracts/Contract/Article/123/fixture/'

@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.delenv('APCA_API_KEY_ID',raising=False)
    monkeypatch.delenv('APCA_API_SECRET_KEY',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'followup.sqlite'))
    monkeypatch.setenv('MIDAS_API_TOKEN','fixture-token')
    monkeypatch.setenv('MIDAS_LOCAL_VALIDATION','true')
    monkeypatch.setenv('MIDAS_PAPER_ORDERS_ENABLED','false')
    monkeypatch.setenv('MIDAS_AUTO_PAPER_ENABLED','false')
    return Storage()

def test_official_fallback_requires_explicit_article_publication(monkeypatch):
    calls=[]
    def fixture(url,hosts,**kwargs):
        calls.append(url)
        if url==e.DOD_RSS:raise requests.HTTPError('missing',response=type('R',(),{'status_code':404})())
        return ('<a href="'+URL+'">Contracts</a><a href="https://untrusted.example/News/Contracts/Contract/Article/1/x/">Ignore</a>').encode(),{}
    monkeypatch.setattr(e,'fetch',fixture)
    items,mode,diagnostic=e.defense_articles(NOW,{'www.war.gov'})
    assert mode=='official_list' and diagnostic['http_status']==404 and len(items)==1
    assert e.article_timing(items[0],b'<p>Dec 9 2026</p>',NOW) is None
    raw=b'<meta property="article:published_time" content="2026-12-09T22:00:00Z">'
    assert e.article_timing(items[0],raw,NOW)['publication_at']=='2026-12-09T22:00:00+00:00'
    assert len(calls)==2

def test_no_fallback_on_access_restriction(monkeypatch):
    calls=[]
    def fixture(url,hosts,**kwargs):
        calls.append(url)
        raise requests.HTTPError('restricted',response=type('R',(),{'status_code':403})())
    monkeypatch.setattr(e,'fetch',fixture)
    with pytest.raises(requests.HTTPError):e.defense_articles(NOW,{'www.war.gov'})
    assert calls==[e.DOD_RSS]

def test_after_close_disclosures_wait_for_a_completed_reaction_session(store):
    row={'id':'fresh','source':e.DOD,'symbol':'BA','contract_number':'W91CRB21D5003',
         'publication_at':'2026-12-09T22:00:00+00:00','publication_date':'2026-12-09',
         'publication_precision':'provider_timestamp','observed_at':'2026-12-09T22:05:00+00:00'}
    store.set_state(e.KEY,{'observations':[row]})
    result=c.run_step(store,None,CAL,NOW,{},clock=lambda:NOW)
    assert result['status']=='completed' and result['assessed']==0 and result['queue_deferred']==1
    assert store.get_state(c.KEY)['waiting_for_regular_session']==1
    assert not store.get_state(c.KEY)['seen']
    assert store.get_state(c.JOURNAL+'2026-12-09')['waiting_for_regular_session']==1

def test_authenticated_followup_audit_and_projection_preserve_funds(store,monkeypatch):
    old=funds.initialize(store)
    store.set_state(funds.KEY,old)
    before=store.get_state(funds.KEY)
    state=c.initial()
    store.state_once(c.KEY,state)
    session='2026-12-09'
    saved={**state,'last_session':session}
    journal={'version':c.VERSION,'session':session,'assessments':[],'research_only':True}
    assert store.commit_contract_score_session(None,saved,journal)
    from midas.api import app
    token={'x-midas-token':'fixture-token'}
    with TestClient(app) as client:
        path='/v1/research/contract-information/'
        assert client.get(path+session).status_code==401
        assert client.get(path+'2026-02-31',headers=token).status_code==400
        assert client.get(path+'2026-12-08',headers=token).status_code==404
        assert client.get(path+session,headers=token).json()==journal
        data=client.get('/v1/overview',headers=token).json()
        assert data['research_ready'] and not data['paper_execution_enabled']
        assert data['experimental_funds']['contract_information_advantage']['trade_eligible'] is False
        assert data['experimental_funds']['alternative']['equity']==10000
        assert data['experimental_funds']['quant']['equity']==10000
        assert client.get('/health').json()['release']=='5.0-adaptive-research'
        def fail(*args):raise ValueError('fixture')
        monkeypatch.setattr(e,'presentation',fail)
        monkeypatch.setattr(c,'presentation',fail)
        data=client.get('/v1/overview',headers=token).json()
        assert data['experimental_funds']['early_disclosure']['status']=='unavailable'
        assert data['experimental_funds']['contract_information_advantage']['status']=='unavailable'
        assert data['experimental_funds']['alternative']['equity']==10000
    assert store.get_state(funds.KEY)==before
    assert store.get_state(c.JOURNAL+session)==journal
