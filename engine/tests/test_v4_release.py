"""Offline release contracts against the actual API and persisted SQLite data."""
from copy import deepcopy
from datetime import datetime,timezone
from fastapi.testclient import TestClient
import pytest
from midas import experimental_funds as funds, fund_presentation as view, simulation as sim
from midas.storage import Storage

@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.delenv('APCA_API_KEY_ID',raising=False)
    monkeypatch.delenv('APCA_API_SECRET_KEY',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'v4.sqlite'))
    monkeypatch.setenv('MIDAS_API_TOKEN','fixture-token')
    monkeypatch.setenv('MIDAS_LOCAL_VALIDATION','true')
    monkeypatch.setenv('MIDAS_PAPER_ORDERS_ENABLED','false')
    monkeypatch.setenv('MIDAS_AUTO_PAPER_ENABLED','false')
    return Storage()

def test_projection_handles_null_legacy_fields_and_caps_fill_copy(store):
    old=funds.initialize(store)
    old['updated_at']=None
    old['events']=[{'id':'old','symbol':'RTX','assessment':None,'source_assessment':{'opportunity_score':None}}]
    old['alternative']['seen']=['old']
    old['alternative']['trades']=[{'session':'2026-12-07','reason':{'title':'fixture','fundamentals':{'large':'x'*10000}}} for _ in range(40)]
    store.set_state(funds.KEY,old)
    store.set_state(funds.SCAN_KEY,{'checked_at':'2026-12-08T22:00:00+00:00','events':[{'id':'new','symbol':'BA','assessment':None},{'id':'new','symbol':'BA'}],'sources':{'SEC 8-K':{'status':'partial'}}})
    out=view.project(store)
    assert out['unscored_findings_count']==2
    assert out['source_model_summary']['unscored']==1
    assert len(out['discovery_events'])==1
    assert len(out['alternative']['trades'])==30 and out['alternative']['retained_trade_count']==40
    assert 'fundamentals' not in out['alternative']['trades'][0]['reason']
    assert 'seen' not in out['alternative']
    assert store.get_state(funds.KEY)==old

def test_authenticated_api_and_session_audit_are_read_only(store):
    from midas.api import app
    old=funds.initialize(store)
    old['events']=[{'id':'x','symbol':'BA','assessment':None}]
    store.set_state(funds.KEY,old)
    state=funds.initialize_family(store,'alternative')
    state['last_session']='2026-12-08'
    row={'family':'alternative','session':'2026-12-08','signals':[{'signal_id':'x'}],
         'ledgers':{'alternative-primary':{'fills':[],'execution_audit':[],'valuation_complete':True}},
         'forward_evidence_delta':{'admission':[{'event_id':'x','status':'admitted'}]}}
    assert store.commit_fund_session('alternative',None,state,row)
    with TestClient(app) as client:
        token={'x-midas-token':'fixture-token'}
        for path in ('/v1/overview','/v1/research/forward-evidence/alternative/2026-12-08','/v1/research/etf-ensemble/SPY','/v1/research/alternative-history/2026-12-08'):
            assert client.get(path).status_code==401
        result=client.get('/v1/overview',headers=token)
        assert result.status_code==200
        data=result.json()
        assert data['research_ready'] is True, data.get('errors')
        assert data['paper_execution_enabled'] is False
        assert data['experimental_funds']['presentation_version']=='fund-overview-v4'
        assert data['experimental_funds']['unscored_findings_count']==1
        audit=client.get('/v1/research/forward-evidence/alternative/2026-12-08',headers=token)
        assert audit.status_code==200 and audit.json()['signals']==row['signals']
        assert client.get('/v1/research/forward-evidence/alternative/2026-02-31',headers=token).status_code==400
        assert client.get('/v1/research/forward-evidence/quant/2026-12-08',headers=token).status_code==404
        assert client.get('/v1/research/etf-ensemble/INVALID',headers=token).status_code==404
        assert client.get('/health').json()['version']=='5.0.0'
    assert store.get_state('simulation:session:v2:alternative:2026-12-08')==row
    assert store.get_state(funds.KEY)==old

def test_fund_projection_failure_does_not_hide_independent_research(store,monkeypatch):
    from midas.api import app
    def broken(_):raise ValueError('fixture')
    monkeypatch.setattr(view,'project',broken)
    with TestClient(app) as client:
        data=client.get('/v1/overview',headers={'x-midas-token':'fixture-token'}).json()
    assert data['research_ready'] is True
    assert data['fund_projection_status']=='unavailable' and data['experimental_funds'] is None
    assert data['paper_execution_enabled'] is False

def test_local_browser_acceptance_never_starts_external_fund_bootstrap(store,monkeypatch):
    from midas.api import initialize_funds_on_start
    monkeypatch.setenv('MIDAS_LOCAL_VALIDATION','true')
    def forbidden(*args,**kwargs):raise AssertionError('Local validation may not start background work')
    monkeypatch.setattr('threading.Thread',forbidden)
    initialize_funds_on_start()
