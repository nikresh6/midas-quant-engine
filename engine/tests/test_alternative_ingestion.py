"""Offline fixtures only. No live data or broker order requests."""
from datetime import datetime,timezone,date,timedelta
from copy import deepcopy
import pytest
from midas import alternative_ingestion as a
from midas.storage import Storage

NOW=datetime(2026,12,8,22,tzinfo=timezone.utc)
ISSUERS={'XYZ':{'cik':123,'name':'XYZ INC','exchange':'NYSE'}}

@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'alt.sqlite'))
    return Storage()

def index(day='2026-12-08'):
    return ('CIK|Company Name|Form Type|Date Filed|Filename\n'
            f'123|XYZ INC|4|{day}|edgar/data/123/0000000123-26-000001.txt\n'
            f'999|OWNER|4|{day}|edgar/data/123/0000000123-26-000001.txt\n'
            f'999|UNKNOWN|4|{day}|edgar/data/999/0000000999-26-000002.txt\n'
            f'123|XYZ INC|8-K|{day}|edgar/data/123/0000000123-26-000003.txt\n').encode()

def filing():
    return b"""<DOCUMENT><TEXT><XML><ownershipDocument><documentType>4</documentType>
    <issuer><issuerCik>0000000123</issuerCik><issuerTradingSymbol>XYZ</issuerTradingSymbol></issuer>
    <reportingOwner><reportingOwnerId><rptOwnerCik>456</rptOwnerCik></reportingOwnerId>
    <reportingOwnerRelationship><isOfficer>1</isOfficer><officerTitle>CEO</officerTitle></reportingOwnerRelationship></reportingOwner>
    <nonDerivativeTable><nonDerivativeTransaction><securityTitle><value>Common Stock</value></securityTitle>
    <transactionDate><value>2026-12-07</value></transactionDate>
    <transactionCoding><transactionCode>P</transactionCode></transactionCoding>
    <transactionAmounts><transactionShares><value>1000</value></transactionShares><transactionPricePerShare><value>50</value></transactionPricePerShare><transactionAcquiredDisposedCode><value>A</value></transactionAcquiredDisposedCode></transactionAmounts>
    <ownershipNature><directOrIndirectOwnership><value>D</value></directOrIndirectOwnership></ownershipNature>
    </nonDerivativeTransaction></nonDerivativeTable></ownershipDocument></XML></TEXT></DOCUMENT>"""

def test_issuer_map_and_index_deduplicate_owner_rows():
    payload={'fields':['cik','name','ticker','exchange'],'data':[[123,'XYZ INC','XYZ','NYSE'],[456,'OTHER','OTH','OTC']]}
    assert a.parse_issuer_map(payload)==ISSUERS
    data=a.parse_index(index(),date(2026,12,8),ISSUERS)
    assert data['index_form4']==2 and data['index_8k']==1
    assert len(data['rows'])==3 and data['unmatched_accessions']==1

def test_form4_provenance_and_exclusions():
    row=a.parse_index(index(),date(2026,12,8),ISSUERS)['rows'][0]
    e=a.parse_purchase(filing(),row,ISSUERS,NOW)
    assert e['amount']==50000 and e['transaction_dates']==['2026-12-07']
    assert e['publication_date']=='2026-12-08' and e['reporting_owners'][0]['officer']
    assert e['provenance']['accession']=='0000000123-26-000001'
    for raw in (filing().replace(b'<transactionCode>P',b'<transactionCode>A'),
                filing().replace(b'<value>D</value>',b'<value>I</value>'),
                filing().replace(b'Common Stock',b'Preferred Stock'),
                filing().replace(b'0000000123',b'0000000999'),
                filing().replace(b'2026-12-07',b'2026-12-09')):
        assert a.parse_purchase(raw,row,ISSUERS,NOW) is None

def test_8k_is_research_only():
    row=next(r for r in a.parse_index(index(),date(2026,12,8),ISSUERS)['rows'] if r['form']=='8-K')
    e=a.parse_8k(b'ITEM INFORMATION: Entry into a Material Definitive Agreement\n<DOCUMENT>',row,NOW)
    assert e['research_only'] and e['items']==['1.01'] and e['amount']==0
    assert a.parse_8k(b'<DOCUMENT>unverified item 1.01',row,NOW) is None

def test_incremental_sec_cursors_and_retained_events(store,monkeypatch):
    monkeypatch.setattr(a,'recent_weekdays',lambda today:[today])
    class Client:
        blocked=False
        def __init__(self):self.urls=[]
        def get(self,url,cap):
            self.urls.append(url)
            if url.endswith('.idx'):return index()
            if url.endswith('000001.txt'):return filing()
            if url.endswith('000002.txt'):return filing().replace(b'0000000123',b'0000000999')
            return b'ITEM INFORMATION: Entry into a Material Definitive Agreement\n<DOCUMENT>'
    c=Client()
    e,s=a.sec_filings(store,c,ISSUERS,NOW,set())
    assert len(e)==2 and len(c.urls)==4
    assert s['SEC Form 4']['pending_accessions']==0 and s['SEC Form 4']['unmapped_accessions']==1
    e2,_=a.sec_filings(store,c,ISSUERS,NOW+timedelta(hours=1),set())
    assert e2==e and len(c.urls)==4
    e3,_=a.sec_filings(store,c,ISSUERS,NOW+timedelta(hours=2),{x['id'] for x in e})
    assert not e3 and len(c.urls)==4

def test_contract_exact_mapping_and_incremental_cache(store,monkeypatch):
    monkeypatch.setattr(a,'CONTRACT_TARGETS',('XYZ',))
    monkeypatch.setattr(a,'ALIASES',{})
    row={'Recipient Name':'XYZ, INC.','generated_internal_id':'award','Mod':'P1',
         'Action Date':'2026-12-07','Transaction Amount':2000000,'Awarding Agency':'Agency'}
    calls=[]
    class Response:
        def raise_for_status(self):pass
        def json(self):return {'results':[row,{**row,'Recipient Name':'XYZ UNRELATED INC'}],'page_metadata':{'hasNext':False}}
    monkeypatch.setattr(a.requests,'post',lambda *args,**kwargs:(calls.append(kwargs) or Response()))
    e,s=a.contracts(store,ISSUERS,{},NOW)
    assert len(e)==1 and e[0]['publication_date'] is None and e[0]['amount']==2000000
    assert s['batches_fresh_24h']==1
    e2,_=a.contracts(store,ISSUERS,{},NOW+timedelta(hours=1))
    # The defence reader has its own calls and its own test; each name search still runs once.
    assert e2==e and len([c for c in calls if 'recipient_search_text' in c['json']['filters']])==1

def test_congress_empty_and_optional_fallback(monkeypatch):
    class Response:
        def __init__(self,p):self.p=p
        def raise_for_status(self):pass
        def json(self):return self.p
    monkeypatch.delenv('MIDAS_FMP_API_KEY',raising=False)
    monkeypatch.setattr(a.requests,'get',lambda *args,**kwargs:Response({'trades':[]}))
    assert a.congressional(NOW)[1]['status']=='empty'
    monkeypatch.setenv('MIDAS_FMP_API_KEY','fixture')
    row={'disclosureDate':'2026-12-07','transactionDate':'2026-11-05','symbol':'XYZ','type':'Purchase',
         'assetType':'Stock','amount':'$1,001 - $15,000','firstName':'Test','lastName':'Member',
         'link':'https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/2026/123.pdf'}
    monkeypatch.setattr(a.requests,'get',lambda url,**kwargs:Response({'trades':[]} if 'quantengines' in url else [row]))
    events,s=a.congressional(NOW)
    assert len(events)==1 and events[0]['research_only'] and events[0]['disclosure_lag_days']==32
    assert 'FMP house-latest' in s['providers']

def test_point_in_time_facts_excludes_future_filing():
    annual={'start':'2025-01-01','end':'2025-12-31','filed':'2026-02-15','form':'10-K','val':100.,'accn':'old'}
    data={'facts':{'us-gaap':{'Revenues':{'units':{'USD':[annual,{**annual,'filed':'2026-12-09','val':999.}]}},
                            'Assets':{'units':{'USD':[{'end':'2026-09-30','filed':'2026-11-01','form':'10-Q','val':200.}]}}}}}
    result=a.point_in_time_facts(data,date(2026,12,8))
    assert result['revenue']['value']==100 and result['assets']['value']==200
    assert result['net_income'] is None

def test_merge_preserves_first_seen_and_quarantines_revision():
    event={'id':'x','symbol':'XYZ','source':'SEC Form 4','observed_at':NOW.isoformat(),'amount':50000,'event_date':'2026-12-08'}
    revised={**event,'amount':80000,'observed_at':(NOW+timedelta(hours=1)).isoformat()}
    rows,overflow=a.merge_events([event],[revised],NOW+timedelta(hours=1),set())
    assert rows[0]['amount']==50000 and rows[0]['research_only'] and rows[0]['revision_detected']
    assert rows[0]['observed_at']==event['observed_at'] and not overflow
    assert a.merge_events(rows,[],NOW+timedelta(hours=1),{'x'})[0]==[]

def test_hourly_shared_lease_reuses_sources(store,monkeypatch):
    monkeypatch.delenv('MIDAS_SEC_USER_AGENT',raising=False)
    calls=[]
    e={'id':'x','symbol':'XYZ','source':'USAspending','observed_at':NOW.isoformat(),'event_date':'2026-12-08','amount':1e6}
    monkeypatch.setattr(a,'contracts',lambda *args:(calls.append(1) or ([e],{'count':1,'status':'partial','checked_at':NOW.isoformat()})))
    monkeypatch.setattr(a,'congressional',lambda *args:([],{'count':0,'status':'empty','checked_at':NOW.isoformat()}))
    rows,_=a.collect(store,NOW,set(),{})
    rows2,sources=a.collect(store,NOW+timedelta(minutes=10),set(),{})
    assert rows==rows2 and len(calls)==1 and sources['USAspending']['cache_reused']


def test_owner_only_index_verifies_xml_issuer():
    row=next(r for r in a.parse_index(index(),date(2026,12,8),ISSUERS)['rows'] if r['issuer_cik'] is None)
    e=a.parse_purchase(filing(),row,ISSUERS,NOW)
    assert e['symbol']=='XYZ' and e['issuer_cik']==123

def test_liquidity_context_requires_twenty_valid_observations():
    from midas.event_scoring import recent_moves
    class Broker:
        def get(self,*args,**kwargs):
            rows=[{'t':str(date(2026,12,8)-timedelta(days=i))+'T05:00:00Z','c':20.,'v':20000}
                  for i in reversed(range(20))]
            return {'bars':{'XYZ':rows,'ABC':rows[-6:]}}
    ctx={}
    recent_moves(Broker(),{'XYZ','ABC'},date(2026,12,8),NOW,ctx)
    assert ctx['XYZ']['liquidity_proxy_passed'] and ctx['XYZ']['median_daily_dollar_volume_20']==400000
    assert not ctx['ABC']['liquidity_proxy_passed'] and ctx['ABC']['median_daily_dollar_volume_20'] is None
