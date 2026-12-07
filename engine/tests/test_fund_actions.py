from datetime import datetime,timezone
import pytest
from midas.experimental_funds import empty,advance
from midas.fund_actions import prepare,snapshot,fetch_actions

CAL=['2026-12-03','2026-12-04','2026-12-07','2026-12-08']
NOW=datetime(2026,12,7,23,tzinfo=timezone.utc)

def held():
    fund=empty()
    fund['cash']=9000
    fund['positions']['LMT']={'qty':10.,'entry':100.,'mark':100.,'entry_session':CAL[0]}
    fund['last_session']=CAL[1]
    snapshot(fund,CAL[1])
    return fund

def dividend():
    return ('cash_dividends',{'id':'div-1','symbol':'LMT','ex_date':CAL[2],
        'payable_date':CAL[3],'process_date':CAL[2],'rate':2.,'currency':'USD','foreign':False})

def split():
    return ('forward_splits',{'id':'split-1','symbol':'LMT','ex_date':CAL[2],
        'process_date':CAL[2],'new_rate':2.,'old_rate':1.})

def test_dividend_accrues_before_sale_and_pays_after_sale():
    fund=held()
    fund['pending']['LMT']={'side':'sell','session':CAL[1],'reason':{}}
    f=prepare(fund,[dividend()],CAL[2],CAL)
    assert f['cash']==9000 and f['dividend_receivables']['div-1']['amount']==20
    advance(f,CAL[2],{'LMT':{'open':98,'close':98}},NOW,CAL[1])
    assert not f['positions']
    assert f['equity']==pytest.approx(f['cash']+20)
    paid=prepare(f,[dividend()],CAL[3],CAL)
    assert paid['cash']==pytest.approx(f['cash']+20) and not paid['dividend_receivables']
    again=prepare(paid,[dividend()],CAL[3],CAL)
    assert again['cash']==paid['cash']
    assert fund['cash']==9000

def test_no_entitlement_on_same_day_purchase():
    f=empty()
    f['pending']['LMT']={'side':'buy','session':CAL[1],'budget':500,'reason':{}}
    prepared=prepare(f,[dividend()],CAL[2],CAL)
    advance(prepared,CAL[2],{'LMT':{'open':98,'close':98}},NOW,CAL[1])
    assert not prepared['dividend_receivables']

def test_split_adjusts_shares_and_cost_basis_once():
    f=held()
    prepared=prepare(f,[split()],CAL[2],CAL)
    assert prepared['positions']['LMT']['qty']==20
    assert prepared['positions']['LMT']['entry']==50
    assert prepared['positions']['LMT']['mark']==50
    assert prepare(prepared,[split()],CAL[2],CAL)['positions']['LMT']['qty']==20
    advance(prepared,CAL[2],{'LMT':{'open':50,'close':50}},NOW,CAL[1])
    assert prepared['equity']==10000
    assert f['positions']['LMT']['qty']==10

def test_late_split_fails_closed():
    f=held()
    f['last_session']=CAL[2]
    with pytest.raises(ValueError,match='Late split'):
        prepare(f,[split()],CAL[3],CAL)
    assert f['positions']['LMT']['qty']==10

def test_late_dividend_uses_recorded_pre_ex_snapshot():
    f=held()
    f['last_session']=CAL[2]
    f['positions']={}
    f['cash']=9980
    f['trades']=[{'symbol':'LMT','session':CAL[2],'side':'sell'}]
    paid=prepare(f,[dividend()],CAL[3],CAL)
    assert paid['cash']==10000

def test_unknown_currency_blocks_without_mutation():
    f=held()
    kind,row=dividend()
    row['currency']=''
    with pytest.raises(ValueError,match='currency'):
        prepare(f,[(kind,row)],CAL[2],CAL)
    assert f['cash']==9000 and 'dividend_receivables' not in f

def test_corporate_action_fetch_empty_and_paginated():
    class Broker:
        def __init__(self):self.calls=0
        def get(self,path,**kw):
            self.calls+=1
            assert path=='/v1/corporate-actions' and kw['data']
            if self.calls==1:return {'corporate_actions':{'cash_dividends':[dividend()[1]]},'next_page_token':'page2'}
            assert kw['params']['page_token']=='page2'
            return {'corporate_actions':{'forward_splits':[split()[1]]}}
    broker=Broker()
    assert fetch_actions(broker,set(),CAL[2])==[] and broker.calls==0
    assert len(fetch_actions(broker,{'LMT'},CAL[2]))==2 and broker.calls==2
