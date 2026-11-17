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
s=Strategy('News relief','news_relief',21,126)
report={'id':'news_relief:21:126','date':'2026-11-17','method':'Fixed parameters, first 55% of closes training, chronological remainder reused retrospective holdout. Asymmetry restrictions, minimum sign sample and risk threshold fixed before evaluation, no tuning on holdout. One newly completed session since the previous report. Actual cached Alpaca SIP through November 6 extended with newly retrieved November 9 through 16 bars; two overlapping closes per ETF match exactly. Adjustment history not independently confirmed. No dividends added, no end liquidation. Zero interest cash. Buy-and-hold charged 8bps at entry. No forward evidence or fills.','funds':{}}
for sym in ['SPY','QQQ','IWM','TLT','GLD']:
    path=args.cache / ('sip-'+sym+'.json')
    data=json.loads(path.read_bytes()); bars=data['bars'][sym]
    dates=[b['timestamp'][:10] for b in bars]; assert dates==sorted(set(dates)) and dates[-1]<'2026-11-17'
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
    # Symmetric ARCH-like control: no negative/positive slope distinction.
    for t in range(s.slow,len(p)):
        changes=p[t-s.slow+1:t+1]/p[t-s.slow:t]-1
        lag=changes[:-1];y=changes[1:]**2;neg=lag<0
        drift[t]=changes.mean()>0
        scale=np.mean(lag**2)
        if neg.sum()<s.fast or (~neg).sum()<s.fast or scale<=1e-24:continue
        side=lag[neg if changes[-1]<0 else ~neg]
        if abs(changes[-1])>max(abs(side)):continue
        x=lag**2/scale;A=np.column_stack([np.ones(len(x)),x])
        beta,_,rank,_=np.linalg.lstsq(A,y/scale,rcond=None)
        pred=scale*(beta[0]+beta[1]*changes[-1]**2/scale)
        fresh[t]=(rank==2 and beta[0]>=0 and beta[1]>=0 and changes.mean()>0 and 0<pred<.8*y.mean())
    fresh=fresh[:-1];drift=drift[:-1]
    control=fresh*r-.0008*abs(np.diff(np.r_[0,fresh]))
    drift_control=drift*r-.0008*abs(np.diff(np.r_[0,drift]))
    spydata=json.loads((args.cache/'sip-SPY.json').read_bytes())['bars']['SPY']
    spy=np.array([b['close'] for b in spydata]) if [b['timestamp'][:10] for b in spydata]==dates else None
    d=report['funds'][sym]=dict(bars=len(p),first=dates[0],last=dates[-1],first_oos=dates[i],source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),train=result['train'],oos=result['test'],buy_hold=metrics(passive),double_cost=metrics(backtest(s,p,16)[cut:]),delayed=metrics((delayed*r-.0008*abs(np.diff(np.r_[0,delayed])))[cut:]),entries=int((np.diff(np.r_[0,h])[cut:]>0).sum()),stress=evaluation['robustness'],evaluation=evaluation,control_symmetric_risk=metrics(control[cut:]),control_drift_only=metrics(drift_control[cut:]),cost_32bps=metrics(backtest(s,p,32)[cut:]),windows=historical_window_evidence(p,backtest(s,p),h,cut,dates,spy))
    print(sym,d['oos']['total_return'],d['buy_hold']['total_return'],d['stress']['sharpe_p05'],flush=True)
args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
