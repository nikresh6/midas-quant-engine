from datetime import datetime,timezone,timedelta
from types import SimpleNamespace
import pytest
import requests
from midas import alternative_ingestion as a, alternative_history as h, market_freshness as m
from midas.history import daily_history
from midas.alpaca import AlpacaError
from midas.storage import Storage

NOW=datetime(2026,12,9,19,tzinfo=timezone.utc)

@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'reliability.sqlite'))
    return Storage()

def test_sec_cooldown_persists_across_clients_and_archive(store,monkeypatch):
    calls=[]
    class Response:
        status_code=429
        headers={'Retry-After':'7200'}
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def raise_for_status(self):
            raise requests.HTTPError('fixture',response=self)
    monkeypatch.setattr(a.requests.Session,'get',lambda *args,**kw:(calls.append(1) or Response()))
    monkeypatch.setenv('MIDAS_SEC_USER_AGENT','Test fixture test@example.com')
    with pytest.raises(requests.HTTPError):
        a.SECClient(a.sec_agent(),store,NOW).get(a.SEC_MAP,100)
    client=a.SECClient(a.sec_agent(),store,NOW+timedelta(hours=1))
    assert client.blocked and client.access['http_status']==429
    with pytest.raises(a.SECBackoff):client.get(a.SEC_MAP,100)
    assert len(calls)==1
    assert h.run_step(store,None,NOW+timedelta(minutes=10))['status']=='source_deferred'
    assert not a.SECClient(a.sec_agent(),store,NOW+timedelta(hours=3)).blocked

def test_historical_daily_missing_uses_official_full_index_only_on_404():
    day=NOW.date()-timedelta(days=100)
    class Client:
        blocked=False
        def __init__(self,code):self.code=code;self.urls=[]
        def get(self,url,cap):
            self.urls.append(url)
            if len(self.urls)==1:raise requests.HTTPError('fixture',response=SimpleNamespace(status_code=self.code))
            return ('CIK|Company Name|Form Type|Date Filed|Filename\n'+
                    f'123|XYZ|4|{day}|edgar/data/123/0000000123-26-000001.txt\n').encode()
    c=Client(404)
    result=a.historical_index(c,day,{'XYZ':{'cik':123}})
    assert result['index_form4']==1 and len(c.urls)==2 and '/full-index/' in c.urls[1]
    for code in (403,429,500):
        c=Client(code)
        with pytest.raises(requests.HTTPError):a.historical_index(c,day,{})
        assert len(c.urls)==1

def test_market_session_calendar_and_stale_repair_isolated(store,monkeypatch):
    calendar=[{'date':'2026-12-08','open':'09:30','close':'16:00'},
              {'date':'2026-12-09','open':'09:30','close':'16:00'}]
    assert m.completed_session(calendar,NOW)=='2026-12-08'
    assert m.completed_session(calendar,NOW+timedelta(hours=4))=='2026-12-09'
    old={s:{'asof':'2026-11-27'} for s in m.SYMBOLS}
    store.set_state(m.LATEST,old)
    def stale(*args,**kw):
        assert kw['required_session']=='2026-12-08'
        raise AlpacaError('fixture stale')
    monkeypatch.setattr(m,'daily_history',stale)
    result=m.repair_if_stale(store,None,calendar,NOW)
    assert result['status']=='stale' and store.get_state(m.LATEST)==old
    assert store.get_state(m.FRESH)['expected_session']=='2026-12-08'
    assert store.job_status('research:market-fingerprint:2026-12-08')['status']=='failed'
    assert m.repair_if_stale(store,None,calendar,NOW)['status']=='awaiting_retry_or_exhausted'

def test_current_market_fingerprint_does_not_recompute(store):
    calendar=[{'date':'2026-12-08','open':'09:30','close':'16:00'}]
    store.set_state(m.LATEST,{s:{'asof':'2026-12-08'} for s in m.SYMBOLS})
    assert m.repair_if_stale(store,None,calendar,NOW)['status']=='current'

def test_exact_session_requires_refetch_not_stale_cache(store):
    from midas.history import HISTORY_VERSION
    from test_history import fixture_bars,NOW as earlier
    bars=fixture_bars()
    store.set_state('history:'+HISTORY_VERSION+':SPY',{'cutoff':'2026-10-22','bars':bars[:-1]})
    calls=[]
    class Broker:
        def daily_bars(self,symbols,**kw):
            calls.append(kw)
            return {'SPY':[b for b in bars if b['t']>=kw['start']]}
    assert daily_history(Broker(),store,['SPY'],earlier,required_session='2026-10-22')['SPY']==bars
    assert len(calls)==1
