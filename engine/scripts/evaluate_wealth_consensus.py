"""Reproduce the dated research record from cached Alpaca get_stock_bars envelopes.

Run with PYTHONPATH=engine, passing cache directory and output JSON path.
"""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from midas.core import Strategy,signal,to_returns,split_backtest,metrics,backtest
from midas.pipeline import evaluate
from midas.window_validation import historical_window_evidence
parser=argparse.ArgumentParser()
parser.add_argument("cache",type=Path)
parser.add_argument("output",type=Path)
args=parser.parse_args()
s=Strategy('Wealth consensus','wealth_consensus',11,126)
report={'id':'wealth_consensus:11:126','date':'2026-11-18','method':'Fixed 11 allocation experts, 126 returns, vote strictly above 0.55, all fixed before evaluation. First 55% training and chronological reused retrospective holdout. Cached Alpaca SIP through November 6 extended with newly retrieved November 9 through 17 closes; two overlapping closes per ETF match exactly. Adjustment history unconfirmed. Zero interest cash, no separately added dividends or terminal liquidation. Virtual frictionless expert wealth is a signal feature only. Actual binary strategy and controls charged 8bps per allocation change, with 16/32bps and one-extra-bar delay stress. No forward observations or fills.','funds':{}}
for sym in ['SPY','QQQ','IWM','TLT','GLD']:
    path=args.cache / ('sip-'+sym+'.json')
    data=json.loads(path.read_bytes()); bars=data['bars'][sym]
    dates=[b['timestamp'][:10] for b in bars]; assert dates==sorted(set(dates)) and dates[-1]<'2026-11-18'
    p=np.array([b['close'] for b in bars]); i=int(len(p)*.55); cut=i-1
    h=signal(s,p)[:-1]; r=to_returns(p); delayed=np.r_[0,h[:-1]]
    bars_engine=[{'t':b['timestamp'],'c':b['close']} for b in bars]
    evaluation=evaluate(sym,bars_engine,{'candidates':[s]},'daily',10_000)
    evaluation['source']='Alpaca SIP connector, adjustment unspecified'
    evaluation['data_coverage']['adjustment']='unspecified by connector'
    evaluation['validation_provenance']['price_adjustment_requested']='unspecified by connector'
    # Keep stress aggregates; the deterministic runner reproduces all individual checks.
    for robustness in [evaluation['training_robustness']] + [
            trial['training_robustness'] for trial in evaluation['optimization']['trials']]:
        checks=robustness.get('historical_checks',{})
        if 'scenarios' in checks:
            checks['scenario_details_omitted']=len(checks.pop('scenarios'))
    result=split_backtest(s,p)
    passive=r[cut:].copy(); passive[0]-=.0008
    fresh=np.zeros(len(p))
    drift=np.zeros(len(p))
    for t in range(s.slow,len(p)):
        changes=p[t-s.slow+1:t+1]/p[t-s.slow:t]-1
        grid=np.linspace(0,1,s.fast)
        logs=np.log1p(grid[:,None]*changes[None,:]).sum(axis=1)
        fresh[t]=grid[np.argmax(logs)]>.55
        drift[t]=p[t]>p[t-s.slow]
    fresh=fresh[:-1];drift=drift[:-1]
    control=fresh*r-.0008*abs(np.diff(np.r_[0,fresh]))
    drift_control=drift*r-.0008*abs(np.diff(np.r_[0,drift]))
    spydata=json.loads((args.cache/'sip-SPY.json').read_bytes())['bars']['SPY']
    spy=np.array([b['close'] for b in spydata]) if [b['timestamp'][:10] for b in spydata]==dates else None
    d=report['funds'][sym]=dict(bars=len(p),first=dates[0],last=dates[-1],first_oos=dates[i],source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),train=result['train'],oos=result['test'],buy_hold=metrics(passive),double_cost=metrics(backtest(s,p,16)[cut:]),delayed=metrics((delayed*r-.0008*abs(np.diff(np.r_[0,delayed])))[cut:]),entries=int((np.diff(np.r_[0,h])[cut:]>0).sum()),stress=evaluation['robustness'],evaluation=evaluation,control_winner_only=metrics(control[cut:]),control_positive_buyhold=metrics(drift_control[cut:]),cost_32bps=metrics(backtest(s,p,32)[cut:]),windows=historical_window_evidence(p,backtest(s,p),h,cut,dates,spy))
    print(sym,d['oos']['total_return'],d['buy_hold']['total_return'],d['stress']['sharpe_p05'],flush=True)
args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
