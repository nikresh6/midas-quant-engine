"""Offline fixtures for targeted public SEC discovery and shared cooldown."""
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
import json
import pytest
import requests
from midas import alternative_ingestion as a
from midas.storage import Storage
from test_alternative_ingestion import filing
NOW=datetime(2026,12,10,18,tzinfo=timezone.utc)
ISSUERS={'XYZ':{'cik':123,'name':'XYZ INC','exchange':'NYSE'}}
ACC='0000000123-26-000001'
ACC8='0000000123-26-000003'

def payload(cik=123):
    return {'cik':cik,'filings':{'recent':{'accessionNumber':[ACC,ACC8,'0000000123-26-000004','0000000123-26-000005'],'form':['4','8-K','10-Q','8-K/A'],'filingDate':['2026-12-08','2026-12-10','2026-12-09','2026-12-10'],'items':['','1.01,8.01','','1.01']}}}

def feed(form='4',acc=ACC,cik=123):
    return (f'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>{form} - XYZ INC (0000000123) (Issuer)</title><id>urn:tag:sec.gov,2008:accession-number={acc}</id><link rel="alternate" href="https://www.sec.gov/Archives/edgar/data/{cik}/{acc.replace("-","")}/{acc}-index.htm"/><summary type="html">&lt;b&gt;Filed:&lt;/b&gt; 2026-12-08</summary></entry></feed>').encode()

@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'sec-targeted.sqlite'))
    return Storage()

def test_submissions_metadata_requires_exact_cik_and_form():
    rows,latest=a.submissions_rows(payload(),123,ISSUERS,NOW)
    assert {r['form'] for r in rows}=={'4','8-K'}
    assert latest=='2026-12-09'
    assert rows[1]['submission_items']=='1.01,8.01'
    assert rows[0]['path']==f'edgar/data/123/{ACC}.txt'
    with pytest.raises(ValueError):a.submissions_rows(payload(456),123,ISSUERS,NOW)

def test_atom_requires_official_link_and_filing_date():
    rows,n=a.atom_rows(feed(),'4',ISSUERS,NOW)
    assert n==1 and rows[0]['accession']==ACC
    assert a.atom_rows(feed().replace(b'www.sec.gov',b'other.example'),'4',ISSUERS,NOW)[0]==[]
    assert a.atom_rows(feed().replace(b'Filed:',b'Updated:'),'4',ISSUERS,NOW)[0]==[]
    assert a.atom_rows(feed('4/A'),'4',ISSUERS,NOW)[0]==[]

def test_live_discovery_deduplicates_and_avoids_8k_archive_fetch(store,monkeypatch):
    monkeypatch.setattr(a,'CONTRACT_TARGETS',('XYZ',))
    monkeypatch.setattr(a,'recent_weekdays',lambda today:[today])
    class Client:
        blocked=False
        def __init__(self):self.urls=[]
        def get(self,url,cap):
            self.urls.append(url)
            if url==a.SEC_FEEDS['4']:return feed()
            if url==a.SEC_FEEDS['8-K']:return b'<feed xmlns="http://www.w3.org/2005/Atom"/>'
            if url==a.SEC_SUBMISSIONS.format(cik=123):return json.dumps(payload()).encode()
            if url.endswith(ACC+'.txt'):return filing()
            raise AssertionError('unexpected request '+url)
    c=Client()
    events,info=a.sec_filings(store,c,ISSUERS,NOW,set(),live=True)
    assert {r['id'] for r in events}=={'form4:'+ACC,'8k:'+ACC8}
    assert len(c.urls)==4
    assert next(r for r in events if r['source']=='SEC 8-K')['provenance']['issuer_mapping']=='SEC submissions CIK and item metadata'
    assert info['SEC Form 4']['live_discovery']['queued']==2
    events2,_=a.sec_filings(store,c,ISSUERS,NOW+timedelta(minutes=10),set(),live=True)
    assert events2==events and len(c.urls)==4

def test_live_discovery_stops_after_first_denial(store,monkeypatch):
    monkeypatch.setattr(a,'CONTRACT_TARGETS',('XYZ',))
    class Client:
        blocked=False
        def __init__(self):self.urls=[]
        def get(self,url,cap):
            self.urls.append(url);self.blocked=True
            raise requests.HTTPError('restricted',response=SimpleNamespace(status_code=403))
    c=Client()
    rows,info=a.live_discovery(store,c,ISSUERS,NOW,float('inf'))
    assert not rows and len(c.urls)==1 and info['attempted']==1

def test_denial_body_extracts_only_fixed_reason_and_reference(store,monkeypatch):
    class Response:
        status_code=403
        headers={}
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def iter_content(self,*args):yield b'Your Request Originates from an Undeclared Automated Tool Reference #18.abcdef.123456 hidden@example.com'
        def raise_for_status(self):raise requests.HTTPError('fixture',response=self)
    monkeypatch.setattr(a.requests.Session,'get',lambda *args,**kw:Response())
    c=a.SECClient('Fixture test@example.com',store,NOW)
    with pytest.raises(requests.HTTPError):c.get(a.SEC_MAP,100)
    b=store.get_state(a.SEC_BACKOFF_KEY)
    assert b['reason']=='undeclared automated tool' and b['reference']=='18.abcdef.123456'
    assert 'hidden@example.com' not in str(b)

def test_live_and_archive_same_accession_counted_once(store,monkeypatch):
    from test_alternative_ingestion import index
    monkeypatch.setattr(a,'CONTRACT_TARGETS',('XYZ',))
    monkeypatch.setattr(a,'recent_weekdays',lambda today:[today-timedelta(days=2)])
    class Client:
        blocked=False
        def __init__(self):self.urls=[]
        def get(self,url,cap):
            self.urls.append(url)
            if url==a.SEC_FEEDS['4']:return feed()
            if url==a.SEC_FEEDS['8-K']:return b'<feed xmlns="http://www.w3.org/2005/Atom"/>'
            if url==a.SEC_SUBMISSIONS.format(cik=123):return json.dumps(payload()).encode()
            if url.endswith('.idx'):return index()
            if url.endswith(ACC+'.txt'):return filing()
            if url.endswith('000002.txt'):return filing().replace(b'0000000123',b'0000000999')
            raise AssertionError('unexpected request '+url)
    c=Client()
    events,info=a.sec_filings(store,c,ISSUERS,NOW,set(),live=True)
    assert len(events)==2
    assert sum(url.endswith(ACC+'.txt') for url in c.urls)==1
    f=info['SEC Form 4']
    assert f['index_accessions']==2 and f['live_accessions']==1
    assert f['queued_accessions']==2 and f['processed_accessions']==2
