from datetime import datetime,timezone
from midas.experimental_funds import empty,advance,parse_form4

def test_forward_only_and_cost():
    f=empty();now=datetime(2026,12,4,22,tzinfo=timezone.utc)
    f['pending']['LMT']={'side':'buy','session':'2026-12-03','budget':500,'reason':{'title':'test'}}
    advance(f,'2026-12-03',{'LMT':{'open':100,'close':105}},now,'2026-12-02')
    assert not f['positions']
    advance(f,'2026-12-04',{'LMT':{'open':100,'close':105}},now,'2026-12-03')
    assert f['positions']['LMT']['entry']>100 and 0<=f['cash']<10000
    assert len(f['trades'])==1
    advance(f,'2026-12-04',{},now,'2026-12-03')
    assert len(f['trades'])==1

def test_no_backfill():
    f=empty();f['pending']['LMT']={'side':'buy','session':'2026-12-01','budget':500,'reason':{}}
    advance(f,'2026-12-04',{'LMT':{'open':100,'close':105}},datetime.now(timezone.utc),'2026-12-03')
    assert not f['positions'] and not f['trades']

def test_form4_excludes_awards():
    raw=b'<ownershipDocument><issuer><issuerTradingSymbol>LMT</issuerTradingSymbol></issuer><nonDerivativeTable><nonDerivativeTransaction><transactionCoding><transactionCode>A</transactionCode></transactionCoding><transactionAmounts><transactionShares><value>1000</value></transactionShares><transactionPricePerShare><value>200</value></transactionPricePerShare></transactionAmounts></nonDerivativeTransaction></nonDerivativeTable></ownershipDocument>'
    assert parse_form4(raw,'LMT')==0


def test_init_preserves_existing_fund():
    from midas.experimental_funds import initialize,KEY
    class Store:
        def __init__(self):self.values={}
        def get_state(self,key):return self.values.get(key)
        def state_once(self,key,value):self.values.setdefault(key,value)
    s=Store()
    a=initialize(s)
    assert a['alternative']['cash']==10000 and a['quant']['cash']==10000
    a['alternative']['cash']=9500
    assert initialize(s)['alternative']['cash']==9500

def test_run_job_initializes_even_before_close(monkeypatch):
    from midas.experimental_funds import run_job,KEY
    class Store:
        def __init__(self):self.values={}
        def get_state(self,key):return self.values.get(key)
        def state_once(self,key,value):self.values.setdefault(key,value)
    s=Store()
    monkeypatch.setattr('midas.experimental_funds.discovery',lambda store,now:{'status':'discovery_completed'})
    result=run_job(store=s,now=datetime(2026,12,4,14,tzinfo=timezone.utc))
    assert result['status']=='discovery_completed'
    assert s.get_state(KEY)['alternative']['equity']==10000


def test_congress_stale_never_trades(monkeypatch):
    from midas.experimental_funds import congressional
    class Response:
        def raise_for_status(self):pass
        def json(self):return {'trades':[{'id':'a','ticker':'NVDA','politician':'Example','asset_type':'Stock','transaction_type':'purchase','amount_range':'$1,001 - $15,000','disclosure_date':'2026-11-01','transaction_date':'2026-10-01'}]}
    monkeypatch.setattr('midas.experimental_funds.requests.get',lambda *a,**k:Response())
    events,source=congressional(datetime(2026,12,5,22,tzinfo=timezone.utc))
    assert events==[] and source['status']=='stale'

def test_congress_fresh_research_only(monkeypatch):
    from midas.experimental_funds import congressional
    class Response:
        def raise_for_status(self):pass
        def json(self):return {'trades':[{'id':'a','ticker':'NVDA','politician':'Example','asset_type':'Stock','transaction_type':'purchase','amount_range':'$15,001 - $50,000','disclosure_date':'2026-12-04','transaction_date':'2026-11-01'}]}
    monkeypatch.setattr('midas.experimental_funds.requests.get',lambda *a,**k:Response())
    events,source=congressional(datetime(2026,12,5,22,tzinfo=timezone.utc))
    assert events[0]['research_only'] and events[0]['amount']==15001 and source['status']=='partial'

def test_fallback_congress_when_primary_stale(monkeypatch):
    from midas.experimental_funds import congressional
    class Response:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def raise_for_status(self):pass
        def json(self):return {'trades':[]}
        def iter_content(self,chunk_size):
            yield b'filing_date,transaction_date,ticker,security_type,transaction_type,amount_min_usd,filer_name,filing_url\n2026-12-04,2026-11-01,NVDA,stock,Purchase,15001,Example,https://example.org/filing\n'
    monkeypatch.setattr('midas.experimental_funds.requests.get',lambda *a,**k:Response())
    events,source=congressional(datetime(2026,12,5,22,tzinfo=timezone.utc))
    assert source['provider']=='CapitolStockWatch' and source['primary_status']=='stale'
    assert len(events)==1 and events[0]['research_only'] and events[0]['amount']==15001

def test_invalid_fallback_never_creates_reports(monkeypatch):
    from midas.experimental_funds import congressional
    class Response:
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def raise_for_status(self):pass
        def json(self):return {'trades':[]}
        def iter_content(self,chunk_size):yield b'<html>oops</html>'
    monkeypatch.setattr('midas.experimental_funds.requests.get',lambda *a,**k:Response())
    events,source=congressional(datetime(2026,12,5,22,tzinfo=timezone.utc))
    assert not events and source['status']=='stale' and source['fallback_error']=='ValueError'
