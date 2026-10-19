"""Evaluate frozen 2026-10-19 month-open timing from a real Alpaca JSON export.

From engine: PYTHONPATH=. python scripts/validate_month_open.py export.json
No network requests, orders or production writes. Never synthesize timestamps.
All five existing ETFs are reported, without OOS asset selection.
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
    idea=daily_idea(date(2026,10,19))
    results=[]
    for symbol in SYMBOLS:
        records=exported['bars'][symbol]
        bars=[{'t':b['timestamp'],'c':b['close']} for b in records]
        if not bars or len({b['t'] for b in bars})!=len(bars) or bars!=sorted(bars,key=lambda b:b['t']):
            raise ValueError(symbol+': requires unique chronological bars')
        if any(b['t'][:10]>'2026-10-16' for b in bars):
            raise ValueError(symbol+': no later closed session was available for this dated check')
        prices=np.asarray([b['c'] for b in bars])
        timestamps=[b['t'] for b in bars]
        result=evaluate(symbol,bars,idea,'daily',10_000)
        cutoff=int(len(prices)*TRAIN_SHARE)
        lower=cutoff-1
        chosen=next(s for s in idea['candidates'] if s.fast==result['fast'])
        positions=signal(chosen,prices,timestamps=timestamps)
        # One extra bar of latency is a diagnostic, not an executable fill model.
        delayed_held=np.r_[0.,positions[:-2]]
        delayed_cost=np.abs(np.diff(np.r_[0.,delayed_held]))*.0008
        delayed_net=delayed_held*(prices[1:]/prices[:-1]-1)-delayed_cost
        results.append({
            'symbol':symbol,'selected':{'family':chosen.family,'fast':chosen.fast,'slow':chosen.slow},
            'first_bar':bars[0]['t'],'last_bar':bars[-1]['t'],'bars':len(bars),
            'training_prices':cutoff,'training_last_close':bars[cutoff-1]['t'],
            'first_oos_return_ends':bars[cutoff]['t'],
            **{k:result[k] for k in ('train','out_of_sample','baseline_oos','folds','robustness',
                                    'gates','passed_research_gates','selection_informative',
                                    'selection_status','holdout_active_bars','holdout_entries',
                                    'activity_status','signal','optimization')},
            'oos_cost_sensitivity':{str(bps):metrics(backtest(chosen,prices,cost_bps=bps,timestamps=timestamps)[lower:])
                                    for bps in (8,16,32)},
            'oos_one_extra_bar_latency':metrics(delayed_net[lower:]),
        })
    return {'hypothesis_date':'2026-10-19','status':'RESEARCH_ONLY',
            'source':'Alpaca connector IEX daily export',
            'source_sha256':sha256(raw).hexdigest(),'request':exported.get('request'),
            'note':'New calendar hypothesis on reused historical sessions. No OOS asset choice, orders, actual fills or adjustment guarantee.',
            'results':results}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('export',type=Path)
    args=parser.parse_args()
    print(json.dumps(validate(args.export),indent=2,allow_nan=False))
