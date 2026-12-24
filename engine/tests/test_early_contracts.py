from datetime import datetime,timezone,timedelta
import pytest
from midas import early_contracts as e
from midas.storage import Storage

NOW=datetime(2026,12,9,19,tzinfo=timezone.utc)
ISSUERS={'BA':{'name':'THE BOEING COMPANY','cik':12927}}
LEGACY={'BA':('THE BOEING COMPANY',12927)}
NAMES={'THEBOEINGCOMPANY':'BA'}

@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'early.sqlite'))
    return Storage()

def test_timestamps_do_not_invent_publication_time():
    assert e.stamp('2026-12-09',NOW)['publication_at'] is None
    assert e.stamp('Wed, 09 Dec 2026 18:00:00 GMT',NOW)['publication_at']=='2026-12-09T18:00:00+00:00'
    assert e.stamp('2026-12-09T18:00:00',NOW) is None
    assert e.stamp('2026-12-09T20:00:00Z',NOW) is None

def test_defense_contract_requires_exact_issuer_and_single_award():
    article={'url':'https://www.war.gov/News/Contracts/Contract/Article/123/test/',**e.stamp('2026-12-09',NOW)}
    text='The Boeing Company, Seattle, Washington, was awarded a $50,000,000 modification (P00001) to contract W91CRB-21-D-5003. Fiscal 2026 funds in the amount of $2,000,000 will be obligated at time of award.'
    rows=e.defense_records(article,[text,text.replace('The Boeing Company','Unknown Boeing LLC'),'CORRECTION: '+text,text+' (N61340-26-C-1017)'],NAMES,ISSUERS,LEGACY,NOW)
    assert len(rows)==1
    r=rows[0]
    assert r['contract_number']=='W91CRB21D5003' and r['modification']=='P00001'
    assert r['amount']==50_000_000 and r['incremental_obligation']==2_000_000
    assert r['event_date'] is None and r['research_only'] and not r['first_public_disclosure_verified']

def test_sam_award_date_separate_and_no_secret_url():
    raw={'noticeId':'1234567890123456','type':'Award Notice','postedDate':'2026-12-09','award':{'date':'2026-12-01','number':'W91CRB21D5003','amount':'50000000','awardee':{'name':'THE BOEING COMPANY'}}}
    row=e.sam_records({'opportunitiesData':[raw,{**raw,'type':'Solicitation'}]},NAMES,ISSUERS,LEGACY,NOW)[0]
    assert row['publication_date']=='2026-12-09' and row['event_date']=='2026-12-01'
    assert row['publication_at'] is None and row['incremental_obligation'] is None
    assert row['url']=='https://sam.gov/opp/1234567890123456/view'

def test_linking_never_combines_amounts_or_modifications():
    a={'id':'a','source':e.DOD,'symbol':'BA','contract_number':'W91CRB21D5003','publication_date':'2026-12-09','publication_at':None,'observed_at':NOW.isoformat(),'amount':50}
    b={**a,'id':'b','source':e.SAM,'publication_date':'2026-12-08','amount':60}
    tx={'id':'tx','source':'USAspending','symbol':'BA','amount':20,'provenance':{'contract_number':'W91CRB-21-D-5003','modification':'P00002'}}
    groups=e.link_evidence([a,b],[tx,tx,{**tx,'id':'other','symbol':'LMT'}])
    assert len(groups)==1 and groups[0]['earliest_reported_date']=='2026-12-08'
    assert groups[0]['earliest_reported_timestamp'] is None and groups[0]['verification_transactions']==[{'event_id':'tx','modification':'P00002','action_date':None,'obligation':20,'observed_at':None}]
    assert 'amount' not in groups[0] and not groups[0]['first_public_disclosure_verified']

def test_revision_and_first_seen():
    a={'id':'a','observed_at':NOW.isoformat(),'amount':50,'research_only':True}
    later=NOW+timedelta(hours=1)
    rows,_=e.merge([a],[{**a,'observed_at':later.isoformat(),'amount':75}],later)
    assert rows[0]['amount']==50 and rows[0]['observed_at']==NOW.isoformat() and rows[0]['revision_detected']

def test_scan_is_bounded_and_separate(store,monkeypatch):
    monkeypatch.delenv('MIDAS_SAM_API_KEY',raising=False)
    calls=[]
    def fixture(url,hosts,**kwargs):
        calls.append(url)
        return b'<rss><channel><title>Fixture</title></channel></rss>',{}
    monkeypatch.setattr(e,'fetch',fixture);monkeypatch.setattr(e,'sam_file_rows',lambda *a:None)
    r=e.scan(store,NOW,LEGACY,clock=lambda:NOW)
    assert r['status']=='completed' and len(calls)==3
    state=store.get_state(e.KEY)
    assert state['sources'][e.SAM]['status']=='setup_required'
    assert e.scan(store,NOW,LEGACY,clock=lambda:NOW)['status']=='already_running_or_complete'
    assert len(calls)==3
    e.scan(store,NOW+timedelta(minutes=30),LEGACY,clock=lambda:NOW+timedelta(minutes=30))
    assert len(calls)==4
    assert store.get_state('simulation:family:v2:alternative') is None

def test_untrusted_rss_links_and_xml_rejected():
    assert e.rss(b'<rss><channel><item><title>Award</title><link>https://other.example/x</link><pubDate>Wed, 09 Dec 2026 18:00:00 GMT</pubDate></item></channel></rss>',NOW,{'www.war.gov'})==[]
    with pytest.raises(ValueError):e.rss(b'<!DOCTYPE rss><rss/>',NOW,{'www.war.gov'})
