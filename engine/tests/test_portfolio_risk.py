from datetime import datetime,timezone
from copy import deepcopy
import pytest
from midas import simulation as sim, portfolio_risk as r

NOW=datetime(2026,12,8,22,tzinfo=timezone.utc)
DAY='2026-12-08'
def context(vol=.4):
    return {'asof':DAY,'sessions':20,'annualized_volatility_20':vol,'liquidity_proxy_passed':True}

def ledger(sid):
    f=sim.empty();f['strategy_id']=sid
    sim.advance(f,DAY,{},NOW,'2026-12-07')
    return f

def test_size_and_group_reserve():
    f=ledger(r.ALT)
    assert r.plan(f,'LMT',DAY,{},context())=='buy_planned'
    assert f['pending']['LMT']['budget']==pytest.approx(250)
    for s in ('NOC','GD','RTX','BA','LHX'):
        assert r.plan(f,s,DAY,{},context())=='buy_planned'
    assert r.plan(f,'HII',DAY,{},context())=='group_cap'
    assert r.plan(f,'IBM',DAY,{},context(.1))=='buy_planned'
    assert f['pending']['IBM']['budget']==pytest.approx(500)
    assert r.plan(f,'MSFT',DAY,{},context(0))=='volatility_unavailable'

def test_etf_equity_group_cap():
    f=ledger(r.ETF)
    for s in ('SPY','QQQ','IWM'):
        assert r.plan(f,s,DAY,{},context(.1))=='buy_planned'
    assert f['pending']['IWM']['budget']==pytest.approx(500)
    assert r.plan(f,'TLT',DAY,{},context(.1))=='buy_planned'
    assert r.plan(f,'GLD',DAY,{},context(.1))=='buy_planned'
    assert sum(p['budget'] for p in f['pending'].values())==pytest.approx(8000)

def test_open_exposure_and_attribution_reconcile():
    f=ledger(r.ALT)
    assert r.plan(f,'LMT',DAY,{'source':'SEC Form 4'},context(.2))=='buy_planned'
    sim.advance(f,'2026-12-09',{'LMT':{'open':100.,'close':110.}},NOW,DAY)
    a=f['last_attribution'];t=f['trades'][0]
    assert a['status']=='reconciled'
    assert a['net_pnl']==pytest.approx(f['equity']-10000)
    assert a['gross_price_pnl']==pytest.approx(t['qty']*10)
    assert a['execution_cost']==pytest.approx(t['adverse_cost'])
    assert a['positions'][0]['source']=='SEC Form 4'
    f['pending']['LMT']={'side':'sell','session':'2026-12-09','reason':{'source':'Risk management'}}
    previous=f['equity']
    sim.advance(f,'2026-12-10',{'LMT':{'open':120.,'close':121.}},NOW,'2026-12-09')
    a=f['last_attribution']
    assert a['status']=='reconciled' and a['net_pnl']==pytest.approx(f['equity']-previous)
    assert a['positions'][0]['source']=='SEC Form 4'
    assert a['positions'][0]['realized_trade_pnl']==pytest.approx(f['equity']-10000)
    assert f['attribution_totals']['net_pnl']==pytest.approx(f['equity']-10000)

def test_open_guard_when_held_price_missing():
    f=ledger(r.ETF)
    assert r.plan(f,'SPY',DAY,{},context(.1))=='buy_planned'
    sim.advance(f,'2026-12-09',{'SPY':{'open':100.,'close':100.}},NOW,DAY)
    f['pending']['QQQ']={'side':'buy','session':'2026-12-09','budget':2000.,'reason':{}}
    sim.advance(f,'2026-12-10',{'QQQ':{'open':100.,'close':100.}},NOW,'2026-12-09')
    assert 'QQQ' not in f['positions']
    assert f['execution_audit'][0]['result']=='risk_at_open:risk_marks_unavailable'
    assert f['last_attribution']['status']=='incomplete'

def test_raw_discontinuity_quarantine_is_not_a_split_adjustment():
    f=ledger(r.ALT)
    assert r.plan(f,'LMT',DAY,{},context(.2))=='buy_planned'
    sim.advance(f,'2026-12-09',{'LMT':{'open':100.,'close':100.}},NOW,DAY)
    qty=f['positions']['LMT']['qty'];equity=f['equity']
    f['pending']['LMT']={'side':'sell','session':'2026-12-09','reason':{}}
    sim.advance(f,'2026-12-10',{'LMT':{'open':25.,'close':26.}},NOW,'2026-12-09')
    assert f['positions']['LMT']['qty']==qty and f['equity']==equity
    assert not f['valuation_complete'] and f['execution_audit'][0]['result']=='price_quarantined'
    assert f['positions']['LMT']['price_quarantine']['requires_review']
    sim.advance(f,'2026-12-11',{'LMT':{'open':100.,'close':100.}},NOW,'2026-12-10')
    assert not f['valuation_complete']

def test_stop_and_holding_period():
    f=ledger(r.ALT);f['positions']['X']={'entry':100.,'mark':84.,'qty':1.,'entry_session':DAY}
    assert r.exits(f,DAY)[0]['reason']=='close_stop_loss'
    assert f['pending']['X']['side']=='sell'
    f['positions']['X']['mark']=100.;f['pending']={}
    f['history']=[{'session':f'2026-12-{i:02d}','equity':10000.,'complete':True} for i in range(1,21)]
    f['positions']['X']['entry_session']='2026-12-01'
    assert r.exits(f,'2026-12-20')[0]['reason']=='holding_session_expiry'

def test_gap_does_not_claim_attribution():
    f=ledger(r.ALT)
    sim.advance(f,'2026-12-10',{},NOW,'2026-12-09')
    assert f['last_attribution']['status']=='incomplete'
    assert f['attribution_totals']['incomplete_sessions']==1

def test_risk_diagnostics_no_invented_metrics():
    f=ledger(r.ALT);b=ledger('alternative-benchmark-v1')
    out=r.diagnostics(f,b,r.ALT)
    assert out['cash_weight']==1 and out['gross_exposure']==0
    assert out['matched_metrics'] is None and out['drawdown']==0


def test_opening_drawdown_and_persistent_peak_guard():
    f=ledger(r.ETF)
    f['peak_complete_equity']=13000.
    assert r.plan(f,'SPY',DAY,{},context(.1))=='drawdown_pause'
    f['pending']['SPY']={'side':'buy','session':DAY,'budget':1000.,'reason':{}}
    sim.advance(f,'2026-12-09',{'SPY':{'open':100.,'close':100.}},NOW,DAY)
    assert not f['positions']
    assert f['execution_audit'][0]['result']=='risk_at_open:drawdown_pause'
    assert f['peak_complete_equity']==13000.

def test_benchmark_exposure_group_and_first_fill_cost_in_metrics():
    f=ledger('etf-benchmark-v1')
    f['pending']['SPY']={'side':'buy','session':DAY,'budget':1000.,'reason':{}}
    sim.advance(f,'2026-12-09',{'SPY':{'open':100.,'close':100.}},NOW,DAY)
    f['invested_session']='2026-12-09'
    out=r.diagnostics(f,f,'etf-benchmark-v1')
    assert out['group_weights']['equity']>0
    assert out['matched_metrics']['start']==DAY
    assert out['matched_metrics']['return']<0
