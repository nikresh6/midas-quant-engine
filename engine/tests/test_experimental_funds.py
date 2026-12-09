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


def test_etf_fund_requires_same_session_immutable_decision():
    from midas.experimental_funds import etf_decision
    class Store:
        def __init__(self): self.values={}
        def get_state(self,key): return self.values.get(key)
    s=Store()
    now=datetime(2026,12,4,22,tzinfo=timezone.utc)
    day='2026-12-04'
    latest={'model_id':'m','date':day,'signal':1.}
    s.values['analog-latest:SPY']={'model_id':'m','latest':latest}
    assert etf_decision(s,'SPY',day,now)[1]=='no_verified_forward_decision'
    k='analog-decision:m:SPY:'+day
    s.values[k]={**latest,'created_at':'2026-12-04T21:40:00+00:00'}
    assert etf_decision(s,'SPY',day,now)[1]=='signal_buy'
    s.values['analog-latest:SPY']['status']='EVALUATION_BLOCKED'
    assert etf_decision(s,'SPY',day,now)[1]=='evaluation_blocked'
    del s.values['analog-latest:SPY']['status']
    s.values[k]['created_at']='2026-12-05T21:40:00+00:00'
    assert etf_decision(s,'SPY',day,now)[1]=='no_verified_forward_decision'


def test_fund_job_defers_only_etf_while_alternative_runs(monkeypatch):
    from midas.experimental_funds import daily_fund_readiness,run_job
    class Store:
        def __init__(self): self.values={}; self.job=None; self.claims=[]
        def get_state(self,key):return self.values.get(key)
        def state_once(self,key,value):self.values.setdefault(key,value)
        def job_status(self,key):return self.job
        def claim_job(self,key):self.claims.append(key);return True
        def complete_job(self,*args):pass
    s=Store()
    now=datetime(2026,12,4,22,tzinfo=timezone.utc)
    monkeypatch.setattr('midas.experimental_funds.run_family',lambda store,broker,now,family:{'status':'completed','family':family})
    result=run_job(s,broker=object(),now=now)['families']
    assert result['alternative']['status']=='completed'
    assert result['quant']['reason']=='daily_research_not_started'
    assert len(s.claims)==1 and ':alternative:' in s.claims[0]
    s.job={'status':'running','attempts':1}
    assert daily_fund_readiness(s,now)=='daily_research_pending'
    s.job={'status':'failed','attempts':2}
    assert daily_fund_readiness(s,now)=='daily_research_pending'
    s.job={'status':'failed','attempts':3}
    assert daily_fund_readiness(s,now)=='daily_research_exhausted'
    s.job={'status':'completed','attempts':1}
    assert daily_fund_readiness(s,now)=='ready'


def test_expired_order_reports_reason():
    f=empty()
    f['pending']['LMT']={'side':'buy','session':'2026-12-03','budget':500,'reason':{}}
    advance(f,'2026-12-04',{},datetime(2026,12,4,22,tzinfo=timezone.utc),'2026-12-03')
    assert f['execution_audit'][0]['result']=='expired_missing_price'
    assert not f['trades']
