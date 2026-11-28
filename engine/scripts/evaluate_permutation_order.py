"""Reproduce the dated research record from cached Alpaca get_stock_bars envelopes.

Run with PYTHONPATH=engine, passing cache directory and output JSON path.
"""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from midas.core import Strategy,signal,to_returns,split_backtest,metrics,backtest,permutation_entropy4
from midas.pipeline import evaluate
from midas.window_validation import historical_window_evidence
parser=argparse.ArgumentParser()
parser.add_argument("cache",type=Path)
parser.add_argument("output",type=Path)
args=parser.parse_args()
s=Strategy('Permutation order','permutation_order',90,126)
report={'id':'permutation_order:90:126','date':'2026-11-28','method':'Fixed four-return ordinal entropy below 0.90 with positive 126-return drift; at least 96 strict patterns and no tie jitter. Declared before evaluation. First 55% training, chronological reused retrospective holdout. Cached real Alpaca SIP extended through November 27; two overlapping closes per ETF match exactly. Adjustment unverified. Zero interest cash, no separate dividends or terminal liquidation. Binary strategy and controls charged 8bps per change, with 16/32bps and one-extra-bar delay sensitivity. No independent forward evidence or fills.','funds':{}}
for sym in ['SPY','QQQ','IWM','TLT','GLD']:
    path=args.cache / ('sip-'+sym+'.json')
    data=json.loads(path.read_bytes()); bars=data['bars'][sym]
    dates=[b['timestamp'][:10] for b in bars]; assert dates==sorted(set(dates)) and dates[-1]<'2026-11-28'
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
        fresh[t]=np.median(np.diff(np.log(p[t-s.slow:t+1])))>0
        drift[t]=p[t]>p[t-s.slow]
    fresh=fresh[:-1];drift=drift[:-1]
    control=fresh*r-.0008*abs(np.diff(np.r_[0,fresh]))
    drift_control=drift*r-.0008*abs(np.diff(np.r_[0,drift]))
    spydata=json.loads((args.cache/'sip-SPY.json').read_bytes())['bars']['SPY']
    spy=np.array([b['close'] for b in spydata]) if [b['timestamp'][:10] for b in spydata]==dates else None
    d=report['funds'][sym]=dict(bars=len(p),first=dates[0],last=dates[-1],first_oos=dates[i],source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),train=result['train'],oos=result['test'],buy_hold=metrics(passive),double_cost=metrics(backtest(s,p,16)[cut:]),delayed=metrics((delayed*r-.0008*abs(np.diff(np.r_[0,delayed])))[cut:]),entries=int((np.diff(np.r_[0,h])[cut:]>0).sum()),stress=evaluation['robustness'],evaluation=evaluation,control_daily_median=metrics(control[cut:]),control_positive_return=metrics(drift_control[cut:]),cost_32bps=metrics(backtest(s,p,32)[cut:]),windows=historical_window_evidence(p,backtest(s,p),h,cut,dates,spy))
    entropies=[permutation_entropy4(np.diff(np.log(p[t-s.slow:t+1]))) for t in range(s.slow,len(p))]
    valid=[x for x in entropies if x is not None]
    d['entropy_diagnostics']={'valid_windows':len(valid),'invalid_windows':len(entropies)-len(valid),
        'minimum':min(valid) if valid else None,'maximum':max(valid) if valid else None,
        'below_fixed_ceiling':sum(x<s.fast/100 for x in valid),
        'active_signal_closes':int(signal(s,p).sum())}
    print(sym,d['oos']['total_return'],d['buy_hold']['total_return'],d['stress']['sharpe_p05'],flush=True)
args.output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
