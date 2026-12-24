"""The official daily award file, and polite retries for sources that do not answer."""
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
import csv
import io
import time
import pytest
import requests
from midas import early_contracts as e
from midas.storage import Storage
NOW=datetime(2026,12,23,18,tzinfo=timezone.utc)
LEGACY={'LMT':('LOCKHEED MARTIN CORPORATION',936468),'RTX':('RTX CORPORATION',101829)}
HEAD=['NoticeId','Title','PostedDate','Type','AwardNumber','AwardDate','Award$','Awardee','Description']
RSS=b'<rss><channel><title>Fixture</title></channel></rss>'

@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False);monkeypatch.delenv('MIDAS_SAM_API_KEY',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'award-file.sqlite'))
    return Storage()

def notice(n,day,awardee='LOCKHEED MARTIN CORPORATION',amount='4671966.00',kind='Award Notice',number=None):
    return [f'{n:032x}','Radar, "spare" parts',day+' 12:07:29',kind,number or f'SPRMM1-27-F-{n:04d}',day+'T00:00:00-05:00',amount,awardee,'Two lines \u2013\nof text']

def document(rows,head=HEAD):
    out=io.StringIO();w=csv.writer(out,lineterminator='\n');w.writerow(head);w.writerows(rows)
    return out.getvalue().encode('cp1252')

class Site:
    """Serves the file like the real one: byte ranges, an ETag, and 304 when nothing changed."""
    def __init__(self,body,etag='"a"',code=None):self.body,self.etag,self.code,self.asked,self.read=body,etag,code,[],0
    def get(self,url,headers=None,**k):
        assert url==e.SAM_FILE_URL and k['stream'] and not k['allow_redirects'] and 'api_key' not in str((url,k))
        self.asked.append(headers);site=self
        code=self.code or (304 if (headers or {}).get('If-None-Match')==self.etag else 206)
        class Answer:
            status_code=code;headers={'ETag':site.etag}
            def __enter__(self):return self
            def __exit__(self,*a):pass
            def raise_for_status(self):
                if code>=400:raise requests.HTTPError('x',response=SimpleNamespace(status_code=code,headers={}))
            def iter_content(self,size):
                last=int(headers['Range'].split('-')[1])+1
                for i in range(0,min(last,len(site.body)),997):
                    site.read+=997;yield site.body[i:min(i+997,last)]
        return Answer()

def scan(store,monkeypatch,site,now=NOW):
    monkeypatch.setattr(e,'fetch',lambda *a,**k:(RSS,{}));monkeypatch.setattr(e.requests,'get',site.get)
    assert e.scan(store,now,LEGACY,clock=lambda:now)['status']=='completed'
    state=store.get_state(e.KEY)
    return state,state['sources'][e.SAM_FILE]

def test_only_the_newest_days_are_read_and_matched_exactly(store,monkeypatch):
    rows=[notice(1,'2026-12-23'),notice(2,'2026-12-22','Raytheon Company Largo FL 33777 USA','$2,108,524.70'),notice(3,'2026-12-22','LOCKHEED MARTIN CORPORATION','999999'),
          notice(4,'2026-12-22',kind='Solicitation'),notice(5,'2026-12-21','SMITH LOCKHEED MARTIN CORPORATION')]
    site=Site(document(rows+[notice(100+n,'2026-12-01') for n in range(3000)]))
    state,report=scan(store,monkeypatch,site)
    found={o['symbol']:o for o in state['observations']}
    assert set(found)=={'LMT','RTX'} and len(state['observations'])==2
    assert found['RTX']['amount']==2108524.70 and found['RTX']['provenance']['recipient_name']=='Raytheon Company'
    x=found['LMT']
    assert x['source']==e.SAM and x['publication_date']=='2026-12-23' and x['publication_at'] is None and x['observed_at']==NOW.isoformat() and x['event_date']=='2026-12-23'
    assert x['research_only'] and x['contract_number']=='SPRMM127F0001' and x['url'].startswith('https://sam.gov/opp/')
    assert report['status']=='partial' and report['newest_notice']=='2026-12-23' and report['returned_records']==4 and not report['pagination_truncated']
    assert site.read<40_000<len(site.body), 'the old part of the file is never downloaded'

@pytest.mark.parametrize('text,ok',[
    ('LOCKHEED MARTIN CORPORATION ',True),('Lockheed Martin Corporation Grand Prairie TX 75051 USA',True),('RTX CORPORATION 1300 WALT WHITMAN RD Melville NY 11747-3001 USA',True),
    ('RAYTHEON COMPANY Herndon VA USA',True),('LOCKHEED MARTIN CORPORATION SERVICES LLC Dallas TX 75051 USA',False),('LOCKHEED MARTIN CORPORATION AND PARTNERS Dallas TX 75051 USA',False),
    ('LOCKHEED MARTIN CORP D/B/A SOMEONE Moorestown NJ 08057 USA',False),('RTX CORPORATIONS Dallas TX 75051 USA',False),('RAYTHEON COMPANY of Canada',False),('',False),(None,False)])
def test_a_name_counts_only_alone_or_before_an_address(text,ok):
    names=e.name_map({},LEGACY)
    assert bool(e.exact_recipient(text,names)) is ok

def test_an_unchanged_file_is_not_read_twice_and_a_new_one_adds_only_new_notices(store,monkeypatch):
    first=Site(document([notice(1,'2026-12-23')]));state,_=scan(store,monkeypatch,first)
    seen=state['observations'][0]
    later=NOW+timedelta(hours=1);scan(store,monkeypatch,first,later)
    assert len(first.asked)==1, 'asked again only after six hours'
    morning=datetime(2026,12,24,13,tzinfo=timezone.utc);state,report=scan(store,monkeypatch,first,morning)
    assert first.asked[-1]['If-None-Match']=='"a"' and report['status']=='not_modified' and state['observations']==[seen]
    noon=morning+timedelta(hours=7);second=Site(document([notice(2,'2026-12-24'),notice(1,'2026-12-23')]),'"b"')
    state,report=scan(store,monkeypatch,second,noon)
    assert len(state['observations'])==2 and seen in state['observations'], 'the first record is never rewritten'
    assert report['since']=='2026-12-22' and report['missed_after'] is None

def test_the_search_and_the_file_describe_one_notice_once(store):
    names=e.name_map({},LEGACY);row=notice(1,'2026-12-23')
    def record(award):return e.sam_records({'opportunitiesData':[{'type':'Award Notice','noticeId':row[0],'postedDate':'2026-12-23','award':award}]},names,{},LEGACY,NOW)
    a=record({'number':row[4],'amount':4671966,'date':'2026-12-23','awardee':{'name':'LOCKHEED MARTIN CORPORATION'}})
    b=record({'number':row[4],'amount':'4671966.00','date':row[5],'awardee':{'name':'LOCKHEED MARTIN CORPORATION'}})
    merged,_=e.merge(a,b,NOW)
    assert len(merged)==1 and 'revision_detected' not in merged[0]

def test_a_long_outage_is_a_reported_gap(store,monkeypatch):
    scan(store,monkeypatch,Site(document([notice(1,'2026-12-23')])))
    back=datetime(2027,1,11,18,tzinfo=timezone.utc)
    _,report=scan(store,monkeypatch,Site(document([notice(2,'2027-01-11'),notice(1,'2026-12-23')]),'"b"'),back)
    assert report['missed_after']=='2026-12-23' and 'were not read' in report['note'] and report['since']=='2027-01-04'

def test_a_file_that_stopped_updating_is_not_called_working(store,monkeypatch):
    _,report=scan(store,monkeypatch,Site(document([notice(1,'2026-12-10')])))
    assert report['status']=='unavailable' and report['newest_notice']=='2026-12-10'

def test_the_size_limit_is_said_out_loud(store,monkeypatch):
    monkeypatch.setattr(e,'MAX_FILE_BYTES',5000)
    state,report=scan(store,monkeypatch,Site(document([notice(n,'2026-12-23') for n in range(1,200)])))
    assert report['pagination_truncated'] and 'size limit' in report['note'] and 0<len(state['observations'])<199

@pytest.mark.parametrize('body,reason',[(b'<html>maintenance</html>','format'),(document([],HEAD[:4]),'format'),(document([]),'format')])
def test_an_unexpected_file_is_a_failure_not_an_empty_day(store,monkeypatch,body,reason):
    _,report=scan(store,monkeypatch,Site(body))
    assert report['status']=='unavailable' and reason in report['diagnostic']

def test_a_stalled_download_stops_at_its_deadline():
    with pytest.raises(TimeoutError):list(e.text_lines([b'a\n']*3,time.monotonic()-1,100,[]))

def attempts(store,monkeypatch,failure,hours,source=e.SAM):
    monkeypatch.setenv('MIDAS_SAM_API_KEY','fixture-secret');asked=[]
    def fetch(url,hosts,**k):
        if url!=e.SAM_URL:return RSS,{}
        asked.append(k['params']['offset']);raise failure
    monkeypatch.setattr(e,'fetch',fetch);monkeypatch.setattr(e,'sam_file_rows',lambda *a:None)
    start=datetime(2026,12,23,12,5,tzinfo=timezone.utc)
    for n in range(hours*2):
        at=start+timedelta(minutes=30*n);e.scan(store,at,LEGACY,clock=lambda:at)
    assert 'fixture-secret' not in str(store.get_state(e.KEY))
    return asked

def test_a_timeout_is_retried_the_same_day_within_the_free_limit(store,monkeypatch):
    assert 3<=len(attempts(store,monkeypatch,requests.exceptions.ReadTimeout(),15))<=6

@pytest.mark.parametrize('code',[403,429])
def test_a_refusal_or_limit_is_waited_out(store,monkeypatch,code):
    failure=requests.HTTPError('x',response=SimpleNamespace(status_code=code,headers={}))
    assert len(attempts(store,monkeypatch,failure,11))==1

def test_a_page_already_read_survives_a_failure_on_the_next(store,monkeypatch):
    monkeypatch.setenv('MIDAS_SAM_API_KEY','fixture-secret')
    import json
    one={'type':'Award Notice','noticeId':'a'*32,'postedDate':'2026-12-23','award':{'number':'SPRMM1-27-F-0001','amount':'2000000','date':'2026-12-23','awardee':{'name':'RTX CORPORATION'}}}
    def fetch(url,hosts,**k):
        if url!=e.SAM_URL:return RSS,{}
        if k['params']['offset']:raise requests.exceptions.ReadTimeout()
        return json.dumps({'totalRecords':150,'opportunitiesData':[one]+[{}]*99}).encode(),{}
    monkeypatch.setattr(e,'fetch',fetch);monkeypatch.setattr(e,'sam_file_rows',lambda *a:None)
    e.scan(store,NOW,LEGACY,clock=lambda:NOW);state=store.get_state(e.KEY)
    assert len(state['observations'])==1 and state['sources'][e.SAM]['pagination_truncated'] and state['sources'][e.SAM]['status']=='partial'

def test_the_pentagon_refusal_is_respected_and_the_last_good_answer_kept(store,monkeypatch):
    feed=(b'<rss><channel><item><title>Contracts for Dec. 22, 2026</title><link>https://www.war.gov/News/Contracts/Contract/Article/4684469/contracts/</link>'
          b'<description>Now live on War.gov.</description><pubDate>Tue, 22 Dec 2026 22:00:17 GMT</pubDate></item></channel></rss>')
    page=b'<p>Lockheed Martin Corporation, Fort Worth, Texas, was awarded a $50,000,000 contract. (N00019-27-C-0001)</p>'
    asked=[];closed=[False]
    def fetch(url,hosts,**k):
        assert not k.get('headers'), 'the reader never disguises itself'
        if 'war.gov' not in url:return RSS,{}
        asked.append(url)
        if url==e.DOD_RSS:return feed,{}
        if closed[0]:raise requests.HTTPError('x',response=SimpleNamespace(status_code=403,headers={}))
        return page,{}
    monkeypatch.setattr(e,'fetch',fetch);monkeypatch.setattr(e,'sam_file_rows',lambda *a:None)
    start=datetime(2026,12,23,12,5,tzinfo=timezone.utc);e.scan(store,start,LEGACY,clock=lambda:start)
    good=store.get_state(e.KEY);assert good['sources'][e.DOD]['status']=='partial' and len(good['observations'])==1
    closed[0]=True;asked.clear();first=start+timedelta(hours=25)
    for n in range(28):
        at=first+timedelta(minutes=30*n);e.scan(store,at,LEGACY,clock=lambda:at)
    report=store.get_state(e.KEY)['sources'][e.DOD]
    assert len(asked)==2, 'one feed read and one page, then nothing until the next day'
    assert report['http_status']==403 and report['latest_list']=='2026-12-22' and report['last_success_at']==start.isoformat()
    assert store.get_state(e.KEY)['observations']==good['observations']
