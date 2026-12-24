from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
import pytest
import requests
from midas import early_contracts as e, alternative_ingestion as a
from midas.storage import Storage
NOW=datetime(2026,12,10,18,tzinfo=timezone.utc)
LEGACY={'BA':('THE BOEING COMPANY',12927)}

@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'source-repair.sqlite'))
    return Storage()

def test_sam_zone_less_date_never_becomes_exact_time():
    assert e.sam_stamp('2026-12-10 12:30:00',NOW)=={'publication_date':'2026-12-10','publication_at':None,'publication_precision':'date_only'}
    assert e.sam_stamp('2026-12-10T12:30:00Z',NOW)['publication_at']=='2026-12-10T12:30:00+00:00'
    assert e.sam_stamp('2026-12-10 99:30:00',NOW) is None
    assert e.sam_stamp('2026-12-11 12:30:00',NOW) is None

@pytest.mark.parametrize('code,expected',[(404,'empty'),(401,'unavailable'),(403,'unavailable'),(429,'unavailable')])
def test_sam_http_diagnostic_no_credential_leak(store,monkeypatch,code,expected):
    secret='fixture-secret'
    monkeypatch.setenv('MIDAS_SAM_API_KEY',secret)
    def fixture(url,hosts,**kwargs):
        if url==e.SAM_URL:
            raise requests.HTTPError('url?api_key='+secret,response=SimpleNamespace(status_code=code))
        return b'<rss><channel><title>Fixture</title></channel></rss>',{}
    monkeypatch.setattr(e,'fetch',fixture);monkeypatch.setattr(e,'sam_file_rows',lambda *a:None)
    assert e.scan(store,NOW,LEGACY,clock=lambda:NOW)['status']=='completed'
    state=store.get_state(e.KEY)
    info=state['sources'][e.SAM]
    assert info['status']==expected and info['http_status']==code and 'HTTP '+str(code) in info['note']
    assert secret not in str(state)
    if code in (403,429):assert info['retry_at']

def test_feed_diagnostics_distinguish_old_or_filtered_from_empty():
    stats={}
    rows=e.rss(b'<rss><channel><item><title>Old</title><link>https://www.war.gov/x</link><pubDate>2020-01-01</pubDate></item></channel></rss>',NOW,{'www.war.gov'},stats)
    assert rows==[] and stats['feed_returned_items']==1 and stats['invalid_or_old_items']==1

def test_existing_sec_client_respects_new_shared_block(store,monkeypatch):
    c1=a.SECClient('Fixture test@example.com',store,NOW)
    c2=a.SECClient('Fixture test@example.com',store,NOW)
    calls=[]
    class Response:
        status_code=403
        headers={'Retry-After':'691200'}
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def raise_for_status(self):raise requests.HTTPError('fixture',response=self)
    monkeypatch.setattr(a.requests.Session,'get',lambda *args,**kw:(calls.append(1) or Response()))
    with pytest.raises(requests.HTTPError):c1.get(a.SEC_MAP,100)
    with pytest.raises(a.SECBackoff):c2.get(a.SEC_MAP,100)
    assert len(calls)==1
    b=store.get_state(a.SEC_BACKOFF_KEY)
    assert b['endpoint']=='/files/company_tickers_exchange.json'
    assert datetime.fromisoformat(b['retry_at'])==NOW+timedelta(days=8)
