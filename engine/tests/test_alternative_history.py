from datetime import date,datetime,timedelta,timezone
from copy import deepcopy
import pytest
from midas import alternative_history as h, alternative_alpha as a
from midas.storage import Storage

NOW=datetime(2026,12,8,22,tzinfo=timezone.utc)

def test_fixed_sample_and_chronological_plan(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'archive.sqlite'))
    s=Storage();p=h.initialize(s,NOW)
    assert len(p['dates'])>=68 and p['dates']==sorted(set(p['dates']))
    assert all(date.fromisoformat(d).weekday()==1 for d in p['dates'])
    assert p==h.initialize(s,NOW+timedelta(days=40))
    assert p['folds'][p['dates'][0]]=='development'
    assert p['folds'][p['dates'][-1]]=='historical_test'
    index={'rows':[{'form':'4','accession':str(i)} for i in range(100)]}
    assert h.sample_rows(index,'2024-01-09')==h.sample_rows({'rows':list(reversed(index['rows']))},'2024-01-09')
    assert len(h.sample_rows(index,'2024-01-09'))==16

def fixture():
    sessions=[];day=date(2025,1,1)
    while len(sessions)<60:
        if day.weekday()<5:sessions.append(str(day))
        day+=timedelta(days=1)
    filing=sessions[25]
    event={'id':'form4:a','symbol':'XYZ','issuer_cik':123,'source':'SEC Form 4','amount':2e6,
            'event_date':filing,'publication_date':filing,'observed_at':NOW.isoformat(),
            'provenance':{'provider':'SEC EDGAR','accession':'a'},
            'transaction_dates':[sessions[24]],'reporting_owners':[{'owner_cik':'2','officer':True,'officer_title':'CEO'}]}
    bars={'XYZ':{d:{'o':100+i*.02,'c':100+i*.03,'v':10000} for i,d in enumerate(sessions)},
          'SPY':{d:{'o':100.,'c':100.,'v':10000} for d in sessions}}
    facts={'XYZ':{'facts':{k:{'value':v,'filed':sessions[20],'period_end':sessions[10]} for k,v in
                         {'revenue':1e8,'net_income':2e7,'operating_cash_flow':2e7}.items()}}}
    return sessions,filing,event,bars,facts

def test_historical_buffer_and_no_future_price_features():
    sessions,filing,e,bars,facts=fixture()
    a1=h.study([e],bars,sessions,filing,NOW,'development',facts)[0]
    changed=deepcopy(bars)
    for d in sessions[27:]:changed['XYZ'][d]['c']*=1.1
    a2=h.study([e],changed,sessions,filing,NOW,'development',facts)[0]
    assert a1['assessment']==a2['assessment']
    assert a1['hypothetical_decision_session']==sessions[26]
    assert a1['outcomes']['5']['entry_session']==sessions[27]
    assert a1['outcomes']['5']['exit_session']==sessions[31]
    assert a1['outcomes']['5']!=a2['outcomes']['5']
    assert a1['retrieved_at']==NOW.isoformat() and not a1['prospective']

def test_missing_historical_outcomes_are_not_zero():
    sessions,filing,e,bars,facts=fixture()
    del bars['XYZ'][sessions[28]]
    row=h.study([e],bars,sessions,filing,NOW,'historical_test',facts)[0]
    assert row['outcomes']['1'] is not None and row['outcomes']['5'] is None
    p={'dates':[filing]}
    summary=h.summarize(p,[{'filing_date':filing,'status':'complete','results':[row]}])
    assert summary['prospective_observations']==0
    assert summary['cohorts']['all']['horizons']['5']['unresolved_events']==1
    assert summary['cohorts']['all']['horizons']['5']['mean_excess_return'] is None

def test_archive_does_not_accept_contract_action_as_publication():
    sessions,filing,e,bars,facts=fixture()
    e['source']='USAspending'
    assert h.study([e],bars,sessions,filing,NOW,'development',facts)==[]


def test_summary_compares_rejected_and_qualified_without_inventing_returns():
    sessions,filing,e,bars,facts=fixture()
    row=h.study([e],bars,sessions,filing,NOW,'development',facts)[0]
    rejected=deepcopy(row);rejected['event_id']='rejected'
    rejected['assessment']['qualified']=False
    rejected['assessment']['opportunity_score']=40
    s=h.summarize({'dates':[filing]},[{'filing_date':filing,'status':'complete','results':[row,rejected]}])
    r=s['cohorts']['all']['horizons']['5']
    assert r['all_resolved']['events']==2
    assert r['nonqualified_resolved']['events']>=1
    assert r['opportunity_bands']['0-54']['events']==1
