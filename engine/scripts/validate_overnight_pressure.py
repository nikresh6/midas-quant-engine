"""Offline research only. Accept real Alpaca connector JSON; never fetch or trade.

Run: PYTHONPATH=engine python engine/scripts/validate_overnight_pressure.py INPUT OUTPUT
Input has bars[symbol] with timestamp, open and close. No invented/fill-forward bars.
"""
import hashlib
import json
import sys
from datetime import date, datetime
from pathlib import Path
import numpy as np
from midas.core import Strategy, signal, metrics, TRAIN_SHARE
from midas.pipeline import evaluate, SYMBOLS
from midas.research import daily_idea


def account(prices, held, bps=8):
    raw = prices[1:]/prices[:-1]-1
    return held*raw - np.abs(np.diff(np.r_[0.,held]))*bps/10000


def paired_excess(strategy, control, n=10000, block=10):
    """Date-paired moving blocks, no selection, no extra artificial drag."""
    excess = np.asarray(strategy)-np.asarray(control)
    rng = np.random.default_rng(20261023)
    starts = rng.integers(0,len(excess)-block+1,size=(n,int(np.ceil(len(excess)/block))))
    indices = (starts[:,:,None]+np.arange(block)).reshape(n,-1)[:,:len(excess)]
    means = excess[indices].mean(axis=1)
    return {'simulations':n,'block_size':block,'seed':20261023,
            'mean_daily_excess':float(excess.mean()),
            'mean_daily_excess_p05':float(np.quantile(means,.05)),
            'mean_daily_excess_p95':float(np.quantile(means,.95)),
            'positive_lower_bound':bool(np.quantile(means,.05)>0)}


def validate(raw):
    report = {'date':'2026-10-23','base_commit':'14c267627d6bfee361a2fb0a43852be1289dc48e',
              'source':raw.get('provenance',{}),'results':[],
              'forward_sessions_created':0,'orders_submitted':0,
              'corporate_action_adjustment':'Not specified by connector; unverified',
              'parameters_frozen_before_evaluation':True}
    report['normalized_bars_sha256'] = hashlib.sha256(json.dumps(
        raw['bars'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
    idea = daily_idea(date(2026,10,23))
    for symbol in SYMBOLS:
        rows = raw['bars'][symbol]
        times = [datetime.fromisoformat(b['timestamp'].replace('Z','+00:00')) for b in rows]
        assert all(t.tzinfo for t in times)
        assert all(a<b for a,b in zip(times,times[1:])), 'Duplicate or out-of-order bars'
        assert all(t.date() <= date(2026,10,22) for t in times), 'Incomplete session'
        prices = np.array([b['close'] for b in rows],dtype=float)
        opens = np.array([b['open'] for b in rows],dtype=float)
        assert np.isfinite(prices).all() and (prices>0).all()
        assert np.isfinite(opens).all() and (opens>0).all()
        bars = [{'t':b['timestamp'],'c':b['close'],'o':b['open']} for b in rows]
        result = evaluate(symbol,bars,idea,'daily',10000)
        chosen = Strategy(result['name'],result['family'],result['fast'],result['slow'])
        weights = signal(chosen,prices,opens=opens)
        lower = int(len(prices)*TRAIN_SHARE)-1
        net = account(prices,weights[:-1])
        raw_events = np.zeros(len(prices))
        down_days = np.zeros(len(prices))
        for t in range(20,len(prices)):
            a=sum(opens[i]>prices[i-1] and prices[i]<opens[i] for i in range(t-19,t+1))
            b=sum(prices[i]<prices[i-1] for i in range(t-19,t+1))
            raw_events[t] = a>=chosen.fast
            down_days[t] = b>=chosen.fast
        controls = {'positive_gap_negative_day_count':raw_events[:-1],
                    'negative_close_return_count':down_days[:-1],
                    'buy_and_hold':np.ones(len(prices)-1)}
        comparisons = {}
        for name,held in controls.items():
            control = account(prices,held)
            comparisons[name] = {'metrics':metrics(control[lower:]),
                                 'paired_excess':paired_excess(net[lower:],control[lower:])}
        cost_checks = {str(bps):metrics(account(prices,weights[:-1],bps)[lower:])
                       for bps in (8,16,32)}
        delayed = np.r_[0.,weights[:-2]]
        # Close t decision -> enter at open t+1 -> earn open t+1 to open t+2.
        # End one interval earlier because the final next open is not available.
        open_returns = account(opens[1:],weights[:-2])
        result.update({'first_bar':rows[0]['timestamp'],
                       'last_training_bar':rows[lower]['timestamp'],
                       'controls':comparisons,'cost_bps_checks':cost_checks,
                       'extra_bar_delay':metrics(account(prices,delayed)[lower:]),
                       'next_open_diagnostic':{
                           'metrics':metrics(open_returns[lower:]),
                           'first_open':rows[lower+1]['timestamp'],
                           'last_open':rows[-1]['timestamp'],
                           'note':'Next-open to following-open proxy, not broker fills; one fewer interval'},
                       'demonstrated_incremental_edge':all(comparisons[k]['paired_excess']['positive_lower_bound']
                           for k in ('positive_gap_negative_day_count','negative_close_return_count'))})
        report['results'].append(result)
        print(json.dumps({'symbol':symbol,'count_threshold':chosen.fast,
            'train_status':result['selection_status'],'return':result['out_of_sample']['total_return'],
            'entries':result['holdout_entries'],'stress':result['robustness'],
            'gates':result['gates'],'incremental_edge':result['demonstrated_incremental_edge']}),flush=True)
    report['absolute_stress_simulations'] = sum(r['robustness']['simulations'] for r in report['results'])
    report['paired_control_simulations'] = sum(c['paired_excess']['simulations']
        for r in report['results'] for c in r['controls'].values())
    report['qualified_assets'] = sum(r['passed_research_gates'] for r in report['results'])
    return report


if __name__=='__main__':
    source,output = map(Path,sys.argv[1:])
    report = validate(json.loads(source.read_text()))
    report['input_file_sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
