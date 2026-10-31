from copy import deepcopy
import pytest
from midas.ledger import reconcile,monitor
from midas.alpaca import Alpaca,AlpacaError
from midas.paper import submit_once

def fixture():
    i=[dict(client_id='midas-1',symbol='SPY',side='buy',qty=2,broker_id='o1',status='submitted')]
    o=[dict(client_order_id='midas-1',symbol='SPY',side='buy',qty='2',id='o1',filled_qty='1',status='partially_filled')]
    a=[dict(id='a1',activity_type='FILL',order_id='o1',symbol='SPY',side='buy',qty='1',price='100',transaction_time='2026-10-30T15:00:00Z')]
    p=[dict(symbol='SPY',qty='1',current_price='105')]
    return i,o,a,p

def test_partial_fill_is_only_one_share_and_duplicate_activity_idempotent():
    i,o,a,p=fixture()
    r=reconcile(i,o,a+a,p)
    assert r['cash']==900 and r['equity']==1005
    assert r['positions']=={'SPY':1}
    assert r['pending_orders']==['o1']

def test_canceled_without_fill_creates_no_position():
    i,o,a,p=fixture();o[0].update(status='canceled',filled_qty='0')
    r=reconcile(i,o,[],[])
    assert r['positions']=={} and r['cash']==1000

def test_payment_date_holdings_do_not_prove_dividend_entitlement():
    i,o,a,p=fixture()
    a.append(dict(id='d1',activity_type='DIV',symbol='SPY',net_amount='2',date='2026-10-31'))
    with pytest.raises(ValueError,match='entitlement'):
        reconcile(i,o,a,p)

@pytest.mark.parametrize('case',['missing_fill','external_position','overfill','unresolved','external_fill','split','nan','fee','negative_cash'])
def test_fail_closed(case):
    i,o,a,p=fixture()
    if case=='missing_fill':a=[]
    if case=='external_position':p[0]['qty']='2'
    if case=='overfill':a[0]['qty']='3'
    if case=='unresolved':o=[]
    if case=='external_fill':a[0]['order_id']='foreign'
    if case=='split':a.append(dict(id='s1',activity_type='SPLIT',symbol='SPY'))
    if case=='nan':p[0]['current_price']='NaN'
    if case=='fee':a.append(dict(id='f1',activity_type='FEE',net_amount='-1'))
    if case=='negative_cash':a[0]['price']='1100'
    with pytest.raises(ValueError):reconcile(i,o,a,p)

def test_activity_pagination_repeated_token_rejected():
    b=object.__new__(Alpaca)
    b.get=lambda *args,**kw:[{'id':str(i)} for i in range(100)]
    with pytest.raises(AlpacaError):b.account_activities()

def test_submission_never_records_unfilled_position():
    class Store:
        def claim_paper_intent(self,*args):return True
        def complete_paper_intent(self,*args):pass
        def save_paper_position(self,*args):raise AssertionError('Cannot invent fills')
    class Broker:
        def orders(self):return []
        def paper_order(self,*args):return {'id':'order1'}
    assert submit_once(Store(),Broker(),'SPY','buy',1,'key','2026-10-30')['status']=='submitted'

def test_dividend_before_owned_position_blocks():
    i,o,a,p=fixture()
    a.insert(0,dict(id='d0',activity_type='DIV',symbol='SPY',net_amount='2',date='2026-10-29'))
    with pytest.raises(ValueError,match='ownership'):reconcile(i,o,a,p)

def test_monitor_drawdown_persists_peak_and_reduces_at_eight_percent():
    i,o,a,p=fixture()
    class Store:
        def __init__(self):self.states={'paper-sleeve:high-water':{'equity':1100}}
        def advance_paper_peak(self,equity):
            peak=max(1000,equity,self.states['paper-sleeve:high-water']['equity'])
            self.states['paper-sleeve:high-water']={'equity':peak}
            return peak
        def paper_intents(self):return i
        def get_state(self,k):return self.states.get(k)
        def set_state(self,k,v):self.states[k]=v
    class Broker:
        def open_orders(self):return o
        def order_by_client_id(self,c):return o[0]
        def account_activities(self):return a
        def positions(self):return p
    db=Store();broker=Broker()
    r=monitor(broker,db)
    assert r['observed_peak']==1100 and r['risk_scale']==.5
    p[0]['current_price']='80'
    assert monitor(broker,db)['risk_scale']==0
    assert db.get_state('paper-sleeve:high-water')['equity']==1100
    a.clear()
    assert monitor(broker,db)['status']=='blocked'
    assert db.get_state('paper-sleeve:high-water')['equity']==1100

def test_no_short_sale():
    i,o,a,p=fixture()
    i[0]['side']=o[0]['side']=a[0]['side']='sell'
    with pytest.raises(ValueError,match='no-short'):reconcile(i,o,a,[])

def test_conflicting_duplicate_activity_rejected():
    i,o,a,p=fixture()
    other=deepcopy(a[0]);other['price']='101'
    with pytest.raises(ValueError,match='Conflicting'):reconcile(i,o,a+[other],p)

