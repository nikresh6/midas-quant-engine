from copy import deepcopy
from datetime import datetime,timezone
import pytest
from midas.paper_policy import plan,qualified,approval_valid,cycle
from midas.alpaca import Alpaca,AlpacaError
NOW=datetime(2026,10,30,17,tzinfo=timezone.utc)
def fixture():
    ledger={'status':'reconciled','pending_orders':[],'equity':1000,'cash':1000,'risk_scale':1.,'positions':{}}
    a={'release':'matched-paper-v1','approved':True,'broker_reconciliation_verified':True,
       'price_adjustments_verified':True,'execution_policy_verified':True,'account_id':'paper-test','verification_reference':'test-fixture','model_ids':{'SPY':'m1'}}
    r={'SPY':{'model_id':'m1','version':'analog-v1','last_bar':'2026-10-29',
        'historical_gates_passed':True,'gates':{k:True for k in ('positive_return','drawdown','stress','beats_fixed_rule','sufficient_activity')},'stress':{'simulations':10000},
        'latest':{'signal':1.,'date':'2026-10-29','model_id':'m1'},'forward':{'sessions':60,'active_sessions':20,'excess_total_return':.005,
        'metrics':{'total_return':.01,'sharpe':1.,'max_drawdown':-.02}}}}
    quotes={'SPY':{'bid':99.9,'ask':100.,'timestamp':NOW.isoformat()}}
    return ledger,r,a,quotes

def run(parts,account_cash=1000):
    return plan(*parts,'2026-10-29',NOW,account_cash)

def test_cap_cash_budget_and_limit_price():
    p=run(fixture());o=p['orders'][0]
    assert float(o['qty'])*float(o['limit_price'])<=200
    assert o['side']=='buy'
    assert run(fixture(),account_cash=0)['orders']==[]

@pytest.mark.parametrize('case',['59_sessions','wrong_model','failed_gate','stale_session','small_stress','bad_forward'])
def test_no_qualification_no_buy(case):
    parts=fixture();r=parts[1]['SPY']
    if case=='59_sessions':r['forward']['sessions']=59
    if case=='wrong_model':r['model_id']='m2'
    if case=='failed_gate':r['gates']['stress']=False
    if case=='stale_session':r['last_bar']='2026-10-28'
    if case=='small_stress':r['stress']['simulations']=200
    if case=='bad_forward':r['forward']['metrics']['total_return']=-.1
    assert run(parts)['orders']==[]

@pytest.mark.parametrize('case',['approval','pending','stale_quote','future_quote','wide_quote','bad_ledger'])
def test_hard_blockers(case):
    parts=fixture();l,r,a,q=parts
    if case=='approval':a['approved']=False
    if case=='pending':l['pending_orders']=['order']
    if case=='stale_quote':q['SPY']['timestamp']='2026-10-30T16:50:00+00:00'
    if case=='future_quote':q['SPY']['timestamp']='2026-10-30T17:01:00+00:00'
    if case=='wide_quote':q['SPY']['bid']=90
    if case=='bad_ledger':l['status']='blocked'
    with pytest.raises(ValueError):run(parts)

def test_half_risk_and_stop_only_sell_owned_shares():
    parts=fixture();l=parts[0]
    l.update(positions={'SPY':2},cash=800,risk_scale=.5)
    p=run(parts)
    assert p['phase']=='reduce' and 0<float(p['orders'][0]['qty'])<=2
    l['risk_scale']=0
    assert run(parts)['orders'][0]['qty']=='2.000000'

def test_no_spending_unfilled_sale_proceeds():
    parts=fixture();parts[0].update(positions={'SPY':3},cash=0)
    p=run(parts)
    assert all(o['side']=='sell' for o in p['orders'])

def test_broker_limit_post_requires_both_flags(monkeypatch):
    b=object.__new__(Alpaca)
    monkeypatch.setenv('MIDAS_PAPER_ORDERS_ENABLED','true')
    monkeypatch.setenv('MIDAS_AUTO_PAPER_ENABLED','false')
    with pytest.raises(AlpacaError):b.paper_limit_order('SPY','buy','1','100','midas-test')

def test_limit_order_paper_endpoint_only(monkeypatch):
    monkeypatch.setenv('MIDAS_PAPER_ORDERS_ENABLED','true')
    monkeypatch.setenv('MIDAS_AUTO_PAPER_ENABLED','true')
    calls=[]
    class Response:
        ok=True
        def json(self):return {'id':'test'}
    class Session:
        def post(self,url,**kwargs):calls.append((url,kwargs));return Response()
    b=object.__new__(Alpaca);b.session=Session()
    b.paper_limit_order('SPY','buy','1.25','100.20','midas-test')
    assert calls[0][0]=='https://paper-api.alpaca.markets/v2/orders'
    assert calls[0][1]['json']['type']=='limit'

def test_cycle_never_retries_ambiguous_submission(monkeypatch):
    import midas.paper_policy as policy
    from midas import paper
    l,r,a,q=fixture()
    class Store:
        def __init__(self):self.locked=False
        def get_state(self,k):return r['SPY']
        def state_once(self,*args):
            if self.locked:return False
            self.locked=True;return True
    class Broker:
        def clock(self):return {'timestamp':NOW.isoformat(),'is_open':True}
        def account(self):return {'id':'paper-test','currency':'USD','cash':1000}
        def get(self,*args,**kw):return [{'date':'2026-10-29'}]
        def latest_quote(self,*args):return q['SPY']
    monkeypatch.setattr(policy,'monitor',lambda *args:l)
    calls=[]
    def submit(*args):
        calls.append(1)
        raise TimeoutError('ambiguous POST')
    monkeypatch.setattr(paper,'submit_limit_once',submit)
    db=Store();b=Broker()
    with pytest.raises(TimeoutError):cycle(b,db,a,NOW)
    assert cycle(b,db,a,NOW)['status']=='already_attempted'
    assert len(calls)==1

def test_risk_cancels_pending_orders_before_another_order(monkeypatch):
    import midas.paper_policy as policy
    l,r,a,q=fixture();l.update(pending_orders=['owned'],risk_scale=0.)
    class Broker:
        def clock(self):return {'timestamp':NOW.isoformat(),'is_open':True}
        def account(self):return {'id':'paper-test','currency':'USD'}
        def cancel_paper_order(self,oid):assert oid=='owned'
    monkeypatch.setattr(policy,'monitor',lambda *args:l)
    assert cycle(Broker(),object(),a,NOW)['status']=='risk_cancellation_requested'

def test_kill_switch_blocks_before_broker_or_storage(monkeypatch):
    from midas import paper
    monkeypatch.setenv('MIDAS_PAPER_ORDERS_ENABLED','true')
    monkeypatch.setenv('MIDAS_AUTO_PAPER_ENABLED','true')
    monkeypatch.setenv('MIDAS_PAPER_KILL_SWITCH','true')
    assert paper.paper_cycle(NOW)['status']=='blocked'

def test_approval_requires_verified_execution_and_named_account():
    _,_,a,_=fixture()
    a['execution_policy_verified']=False
    assert not approval_valid(a)
    a['execution_policy_verified']=True;a['account_id']=''
    assert not approval_valid(a)


@pytest.mark.parametrize('gate',['positive_return','drawdown','stress','beats_fixed_rule','sufficient_activity'])
def test_missing_required_gate_blocks_new_buy(gate):
    parts=fixture();del parts[1]['SPY']['gates'][gate]
    assert run(parts)['orders']==[]

@pytest.mark.parametrize('field',['total_return','sharpe','max_drawdown','excess_total_return'])
@pytest.mark.parametrize('value',[float('inf'),float('-inf'),float('nan'),None,'1.0',True])
def test_nonfinite_or_malformed_forward_metrics_block(field,value):
    parts=fixture();f=parts[1]['SPY']['forward']
    (f if field=='excess_total_return' else f['metrics'])[field]=value
    assert run(parts)['orders']==[]

@pytest.mark.parametrize('field',['sessions','active_sessions','simulations'])
@pytest.mark.parametrize('value',[float('inf'),60.5,'10000',True,None,-1])
def test_counts_must_be_nonnegative_integers(field,value):
    parts=fixture();r=parts[1]['SPY']
    (r['stress'] if field=='simulations' else r['forward'])[field]=value
    assert run(parts)['orders']==[]

@pytest.mark.parametrize('field,value',[('model_id','other'),('date','2026-10-28'),('signal',True),('signal',2),('signal',float('inf'))])
def test_latest_signal_bound_to_same_model_session(field,value):
    parts=fixture();parts[1]['SPY']['latest'][field]=value
    assert run(parts)['orders']==[]

@pytest.mark.parametrize('field',['forward','latest','gates','stress'])
def test_malformed_evidence_container_blocks(field):
    parts=fixture();parts[1]['SPY'][field]=[]
    assert run(parts)['orders']==[]

def test_impossible_activity_and_drawdown_block():
    parts=fixture();r=parts[1]['SPY'];r['forward']['active_sessions']=61
    assert run(parts)['orders']==[]
    r['forward']['active_sessions']=20;r['forward']['metrics']['max_drawdown']=.01
    assert run(parts)['orders']==[]

def test_invalid_evidence_still_allows_verified_holding_reduction():
    parts=fixture();parts[0].update(positions={'SPY':2},cash=800)
    parts[1]['SPY']['gates']={}
    result=run(parts)
    assert result['phase']=='reduce' and result['orders'][0]['side']=='sell'
    assert result['orders'][0]['qty']=='2.000000'
