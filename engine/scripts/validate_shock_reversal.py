"""Read a real Alpaca connector JSON export; never generate prices or orders.

From engine: PYTHONPATH=. python scripts/validate_shock_reversal.py export.json
The immutable specification is dated 2026-10-17. Every registered ETF is reported,
not selected on holdout returns. Sparse evidence retains the pipeline's gates.
"""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from midas.core import TRAIN_SHARE, backtest, metrics, signal
from midas.pipeline import SYMBOLS, evaluate
from midas.research import daily_idea


def validate(path):
    raw=path.read_bytes()
    exported=json.loads(raw)
    idea=daily_idea(date(2026,10,17))
    results=[]
    for symbol in SYMBOLS:
        records=exported['bars'][symbol]
        bars=[{'t':b['timestamp'],'c':b['close']} for b in records]
        if len({b['t'] for b in bars})!=len(bars) or bars!=sorted(bars,key=lambda b:b['t']):
            raise ValueError(symbol+': needs unique chronological bars')
        if not bars or bars[-1]['t'][:10]>'2026-10-16':
            raise ValueError(symbol+': dated check cannot include bars after 2026-10-16')
        prices=np.asarray([b['c'] for b in bars])
        result=evaluate(symbol,bars,idea,'daily',10_000)
        cutoff=int(len(prices)*TRAIN_SHARE)
        lower=cutoff-1
        chosen=next(s for s in idea['candidates'] if s.fast==result['fast'])
        positions=signal(chosen,prices)
        # Additional full-bar latency sensitivity, not a claim of actual fills.
        delayed_held=np.r_[0.,positions[:-2]]
        costs=np.abs(np.diff(np.r_[0.,delayed_held]))*.0008
        delayed_net=delayed_held*(prices[1:]/prices[:-1]-1)-costs
        results.append({
            'symbol':symbol,'selected':{'family':chosen.family,'fast':chosen.fast,'slow':chosen.slow},
            'first_bar':bars[0]['t'],'last_bar':bars[-1]['t'],'bars':len(bars),
            'training_last_close':bars[cutoff-1]['t'],'first_oos_return_ends':bars[cutoff]['t'],
            'training_prices':cutoff,
            **{k:result[k] for k in ('train','out_of_sample','baseline_oos','folds','robustness',
                                    'gates','passed_research_gates','selection_informative',
                                    'selection_status','holdout_active_bars','holdout_entries',
                                    'activity_status','signal')},
            'optimization':result['optimization'],
            'oos_cost_sensitivity':{str(bps):metrics(backtest(chosen,prices,cost_bps=bps)[lower:])
                                    for bps in (8,16,32)},
            'oos_one_extra_bar_latency':metrics(delayed_net[lower:]),
        })
    return {'hypothesis_date':'2026-10-17','status':'RESEARCH_ONLY',
            'source':'Alpaca connector IEX daily export',
            'source_sha256':sha256(raw).hexdigest(),'request':exported.get('request'),
            'note':'No asset is selected from these OOS results. No orders or fills. No adjustment guarantee from connector.',
            'results':results}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('export',type=Path)
    args=parser.parse_args()
    print(json.dumps(validate(args.export),indent=2,allow_nan=False))
