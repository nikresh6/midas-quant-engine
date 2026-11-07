"""Reproduce the dated research record from cached Alpaca get_stock_bars envelopes.

Run with PYTHONPATH=engine, passing cache directory and output JSON path.
"""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from midas.core import Strategy,signal,to_returns,split_backtest,metrics,backtest,harmonic_projection
from midas.pipeline import evaluate
from midas.window_validation import historical_window_evidence
parser=argparse.ArgumentParser()
parser.add_argument("cache",type=Path)
parser.add_argument("output",type=Path)
args=parser.parse_args()
s=Strategy('Fixed harmonic phase','harmonic_phase',20,120)
report={'id':'harmonic_phase:20:120','date':'2026-11-07','method':'Fixed parameters, first 55% of closes training, chronological remainder reused retrospective holdout. Fixed-frequency harmonic regression, no tuning on holdout. Cached Alpaca SIP through November 5 plus newly retrieved November 6 bars; two overlapping closes matched exactly per ETF. Adjustment history not independently confirmed. No dividends added, no end liquidation. Zero interest cash. Buy-and-hold charged 8bps at entry. No forward evidence or fills.','funds':{}}
for sym in ['SPY','QQQ','IWM','TLT','GLD']:
    path=args.cache / ('sip-'+sym+'.json')
    data=json.loads(path.read_bytes()); bars=data['bars'][sym]
    dates=[b['timestamp'][:10] for b in bars]; assert dates==sorted(set(dates)) and dates[-1]<'2026-11-07'
    p=np.array([b['close'] for b in bars]); i=int(len(p)*.55); cut=i-1
    h=signal(s,p)[:-1]; r=to_returns(p); delayed=np.r_[0,h[:-1]]
    bars_engine=[{'t':b['timestamp'],'c':b['close']} for b in bars]
    evaluation=evaluate(sym,bars_engine,{'candidates':[s]},'daily',10_000)
    evaluation['source']='Alpaca SIP connector, adjustment unspecified'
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
    for t in range(s.slow-1,len(p)):
        z=np.arange(s.slow)/s.slow
        y=np.log(p[t-s.slow+1:t+1])
        slope=np.polyfit(z,y,1)[0]/s.slow
        fresh[t]=slope>.0016
    fresh=fresh[:-1]
    control=fresh*r-.0008*abs(np.diff(np.r_[0,fresh]))
    spydata=json.loads((args.cache/'sip-SPY.json').read_bytes())['bars']['SPY']
    spy=np.array([b['close'] for b in spydata]) if [b['timestamp'][:10] for b in spydata]==dates else None
    d=report['funds'][sym]=dict(bars=len(p),first=dates[0],last=dates[-1],first_oos=dates[i],source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),train=result['train'],oos=result['test'],buy_hold=metrics(passive),double_cost=metrics(backtest(s,p,16)[cut:]),delayed=metrics((delayed*r-.0008*abs(np.diff(np.r_[0,delayed])))[cut:]),entries=int((np.diff(np.r_[0,h])[cut:]>0).sum()),stress=evaluation['robustness'],evaluation=evaluation,control_trend_only=metrics(control[cut:]),cost_32bps=metrics(backtest(s,p,32)[cut:]),windows=historical_window_evidence(p,backtest(s,p),h,cut,dates,spy))
    projections=np.array([harmonic_projection(p[t-s.slow+1:t+1],s.fast)
                          for t in range(s.slow-1,len(p))])
    eval_times=np.arange(s.slow-1,len(p))
    d['signal_diagnostics']={}
    for label,mask in [('training',eval_times<i),('holdout',eval_times>=i)]:
        points=projections[mask]
        d['signal_diagnostics'][label]=dict(maximum_cycle_fit=float(points[:,0].max()),
            fit_pass_bars=int((points[:,0]>=.35).sum()),
            forecast_pass_bars=int((points[:,1]>.0016).sum()),
            both_pass_bars=int(((points[:,0]>=.35)&(points[:,1]>.0016)).sum()))
    print(sym,d['oos']['total_return'],d['buy_hold']['total_return'],d['stress']['sharpe_p05'],flush=True)
args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
