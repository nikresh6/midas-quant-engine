"""Connectivity recovery tests use fixtures, never the production providers."""
from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
import pytest
import requests
from midas import early_contracts as e
from midas.storage import Storage

NOW=datetime(2026,12,10,18,tzinfo=timezone.utc)
LEGACY={'LMT':('LOCKHEED MARTIN CORP',936468)}
ARTICLE='https://www.war.gov/News/Contracts/Contract/Article/123/fixture/'
FEED=b'<rss><channel><item><title>Lockheed Martin awarded contract</title><link>https://news.lockheedmartin.com/2026-12-10-Contract</link><pubDate>Thu, 10 Dec 2026 17:00:00 GMT</pubDate></item></channel></rss>'

@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'recovery.sqlite'))
    return Storage()

def test_defense_timeout_fallback_recovers_official_links(monkeypatch):
    calls=[]
    def fixture(url,hosts,**kw):
        calls.append(url)
        if url==e.DOD_RSS:raise requests.exceptions.ConnectTimeout()
        return ('<a href="'+ARTICLE+'">Official article</a>').encode(),{}
    monkeypatch.setattr(e,'fetch',fixture)
    rows,mode,diagnostic=e.defense_articles(NOW,{'www.war.gov'})
    assert calls==[e.DOD_RSS,e.DOD_LIST] and mode=='official_list'
    assert rows[0]['url']==ARTICLE and diagnostic['error']=='ConnectTimeout'

@pytest.mark.parametrize('code',[401,403,429,500])
def test_defense_http_denial_does_not_fallback(monkeypatch,code):
    calls=[]
    def fixture(url,hosts,**kw):
        calls.append(url)
        raise requests.HTTPError('fixture',response=SimpleNamespace(status_code=code,headers={}))
    monkeypatch.setattr(e,'fetch',fixture)
    with pytest.raises(requests.HTTPError):e.defense_articles(NOW,{'www.war.gov'})
    assert calls==[e.DOD_RSS]

@pytest.mark.parametrize('code',[None,403,429])
def test_lockheed_official_fallback_only_for_timeout(store,monkeypatch,code):
    monkeypatch.delenv('MIDAS_SAM_API_KEY',raising=False)
    calls=[]
    def fixture(url,hosts,**kw):
        calls.append(url)
        if url==e.IR_FEEDS['LMT']:
            if code is None:raise requests.exceptions.ReadTimeout()
            raise requests.HTTPError('fixture',response=SimpleNamespace(status_code=code,headers={'Retry-After':'14400'}))
        if url==e.LMT_NEWSROOM:return FEED,{}
        return b'<rss><channel><title>Empty</title></channel></rss>',{}
    monkeypatch.setattr(e,'fetch',fixture);monkeypatch.setattr(e,'sam_file_rows',lambda *a:None)
    assert e.scan(store,NOW,LEGACY,clock=lambda:NOW)['status']=='completed'
    state=store.get_state(e.KEY)
    info=state['sources'][e.IR+' LMT']
    if code is None:
        assert e.LMT_NEWSROOM in calls and info['count']==1
        assert info['collection_mode']=='official_newsroom_rss'
        assert state['observations'][0]['source']==e.IR
    else:
        assert e.LMT_NEWSROOM not in calls and info['http_status']==code
        assert datetime.fromisoformat(info['retry_at'])>=NOW+timedelta(hours=4)

def test_slower_provider_budget_retains_stream_bound(monkeypatch):
    calls=[]
    class Response:
        status_code=200
        headers={}
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def raise_for_status(self):pass
        def iter_content(self,*args):yield b'payload'
    def fixture(url,**kw):
        calls.append(kw)
        return Response()
    monkeypatch.setattr(e.requests,'get',fixture)
    assert e.fetch(e.SAM_URL,{'api.sam.gov'},params={'api_key':'fixture'})[0]==b'payload'
    assert calls[0]['timeout']==(8,15) and calls[0]['stream'] and not calls[0]['allow_redirects']

def test_defense_being_awarded_wording_requires_exact_recipient_and_identifier():
    article={'url':ARTICLE,**e.stamp('2026-12-10',NOW)}
    text='Lockheed Martin Corp., Fort Worth, Texas, is being awarded a $10,000,000 contract (W91CRB-21-D-5003).'
    rows=e.defense_records(article,[text],{'LOCKHEEDMARTINCORP':'LMT'},{},LEGACY,NOW)
    assert len(rows)==1 and rows[0]['amount']==10000000 and rows[0]['research_only']
