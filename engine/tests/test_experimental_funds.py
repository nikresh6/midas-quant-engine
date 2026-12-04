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

def test_run_job_initializes_even_before_close():
    from midas.experimental_funds import run_job,KEY
    class Store:
        def __init__(self):self.values={}
        def get_state(self,key):return self.values.get(key)
        def state_once(self,key,value):self.values.setdefault(key,value)
    s=Store()
    result=run_job(store=s,now=datetime(2026,12,4,14,tzinfo=timezone.utc))
    assert result['status']=='waiting_for_close'
    assert s.get_state(KEY)['alternative']['equity']==10000
