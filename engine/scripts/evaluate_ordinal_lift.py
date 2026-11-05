"""Reproduce the dated research record from cached Alpaca get_stock_bars envelopes.

Run with PYTHONPATH=engine, passing cache directory and output JSON path.
"""
import argparse,hashlib,json
from pathlib import Path
import numpy as np
from midas.core import Strategy,signal,to_returns,split_backtest,metrics,backtest,bootstrap_stress
parser=argparse.ArgumentParser()
parser.add_argument("cache",type=Path)
parser.add_argument("output",type=Path)
args=parser.parse_args()
s=Strategy('Ordinal lift','ordinal_lift',12,126)
report={'id':'ordinal_lift:12:126','date':'2026-11-05','method':'Fixed parameters, first 55% of closes training, chronological remainder reused retrospective holdout. Rolling historical labels update causally; no tuning on holdout. Cached Alpaca SIP 1Day closes; adjustment not independently confirmed. No dividends added, no end liquidation. Zero interest cash. Gross buy-and-hold comparator. No forward evidence or fills.','funds':{}}
for sym in ['SPY','QQQ','IWM','TLT','GLD']:
    path=args.cache / ('sip-'+sym+'.json')
    data=json.loads(path.read_bytes()); bars=data['bars'][sym]
    dates=[b['timestamp'][:10] for b in bars]; assert dates==sorted(set(dates))
    p=np.array([b['close'] for b in bars]); i=int(len(p)*.55); cut=i-1
    h=signal(s,p)[:-1]; r=to_returns(p); delayed=np.r_[0,h[:-1]]
    result=split_backtest(s,p)
    d=report['funds'][sym]=dict(bars=len(p),first=dates[0],last=dates[-1],first_oos=dates[i],source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),train=result['train'],oos=result['test'],buy_hold=metrics(r[cut:]),double_cost=metrics(backtest(s,p,16)[cut:]),delayed=metrics((delayed*r-.0008*abs(np.diff(np.r_[0,delayed])))[cut:]),entries=int((np.diff(np.r_[0,h])[cut:]>0).sum()),stress=bootstrap_stress(result['test_returns']))
    print(sym,d['oos']['total_return'],d['buy_hold']['total_return'],d['stress']['sharpe_p05'],flush=True)
args.output.write_text(json.dumps(report,indent=2)+'\n')
