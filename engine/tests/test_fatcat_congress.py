from datetime import datetime,timezone,timedelta
from copy import deepcopy
import pytest
from midas import alternative_ingestion as a
NOW=datetime(2026,12,10,19,tzinfo=timezone.utc)
ROW={'id':123,'trade_date':'2026-11-30','filing_date':'2026-12-08',
     'dates_inconsistent':False,'action':'purchase','ticker':'XYZ','asset_type':'ST',
     'option':None,'amount':{'kind':'range','min_usd':1001,'max_usd':15000,'disclosed':'$1,001–$15,000'},
     'transcribed':False,'counted_in_totals':True,'member':{'name':'Fixture'},
     'source_url':'https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/2026/123.pdf'}
def payload(rows):
    return {'data':rows,'meta':{'data_as_of':(NOW-timedelta(hours=14)).isoformat(),'pagination':{'next':None}}}

def test_fatcat_actual_schema_normalizes_without_midpoint_or_trade_eligibility():
    events,detail=a.fatcat_congress(payload([ROW,ROW]),NOW)
    assert len(events)==1 and detail['latest_disclosure']=='2026-12-08'
    e=events[0]
    assert e['research_only'] and e['amount']==1001 and e['amount_kind']=='reported_range_lower_bound'
    assert '$1,001–$15,000' in e['title'] and e['provenance']['provider']=='FatCat Watch'
    assert e['url']==ROW['source_url'] and e['observed_at']==NOW.isoformat()

def test_fatcat_rejects_invalid_dates_scans_and_nonstock():
    rows=[{**ROW,'transcribed':True},{**ROW,'dates_inconsistent':True},{**ROW,'trade_date':'2026-12-09'},
          {**ROW,'asset_type':'OP'},{**ROW,'source_url':'https://example.com/filing'},
          {**ROW,'filing_date':'2026-11-01','trade_date':'2026-10-30'}]
    assert not a.fatcat_congress(payload(rows),NOW)[0]
    p=payload([ROW]);p['meta']['data_as_of']=(NOW-timedelta(days=3)).isoformat()
    with pytest.raises(ValueError):a.fatcat_congress(p,NOW)

def test_live_preferred_source_avoids_failed_fallbacks(monkeypatch):
    good=a.fatcat_congress(payload([ROW]),NOW)
    monkeypatch.setattr(a,'fetch_fatcat_congress',lambda now:good)
    def unexpected(*args,**kwargs):raise AssertionError('fallback should not run')
    monkeypatch.setattr(a.requests,'get',unexpected)
    events,info=a.congressional(NOW,True)
    assert events==good[0] and info['providers']==['FatCat Watch']
