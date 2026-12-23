"""Can the relationship learner be fooled? Simulated worlds where the truth is known.

Nothing here is market evidence. It measures the method: how often it announces
a relationship that does not exist, how many cases it needs to find a real one,
and what a fixed bonus for every second signal would have cost.

    PYTHONPATH=engine MIDAS_ENV=development python engine/scripts/validate_relations.py
"""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import sys
import numpy as np
from midas.v5 import relations as r, thesis as m

SOURCES = ['SEC Form 4', 'USAspending', 'Congressional disclosures', 'SEC 8-K', 'SEC 13D']
MIX = [.45, .15, .2, .15, .05]
TRUTH = {'signal:insider:base': 25., 'signal:insider:size': 40., 'signal:insider:cluster': 60., 'signal:insider:priced_in': -60., 'signal:contract:materiality': 70.}


def world(args):
    seed, days, per_day, planted, tails, shock, pairs = args
    r.HISTORY_FILE = Path('no-real-history-in-simulated-worlds')
    r.history.cache_clear()
    rng = np.random.default_rng(seed)
    truth = r.dense({**TRUTH, **planted})
    b = m.initial_beliefs()
    dates = np.busday_offset('2000-01-03', np.arange(days)).astype(str)
    first, ever, naive, batch = {}, set(), set(), []
    # The usual shortcut for comparison: ordinary regression, no shrinkage, no shared
    # shock, no correction for the number of tests, announced at 95%.
    size = len(r.design()['names'])
    plain, plain_shift = np.eye(size)*1e-9, np.zeros(size)
    # The shared move is a rolling 20-session sum, so neighbouring days overlap as real outcomes do.
    daily = rng.normal(0, shock/np.sqrt(20), days+20)
    for i, day in enumerate(dates):
        common = daily[i:i+20].sum()
        for _ in range(rng.poisson(per_day)):
            s = SOURCES[rng.choice(5, p=MIX)]
            factors = {f[0]: 1. if f[0] == 'base' else float(rng.random()) if f[0] != 'distress' else float(rng.random() < .05) for f in m.FACTORS[s]}
            found = []
            if rng.random() < pairs:
                o = SOURCES[rng.choice(5, p=MIX)]
                if o != s:
                    found = [{'kind': 'separate', 'source': o, 'pair': r.pair_key(s, o), 'distress': False,
                              'conditions': {'close': float(rng.random()), 'material': float(rng.random()), 'unaware': float(rng.random() < .6)}}]
            row = r.columns(s, factors, {c: float(rng.random()) for c in r.CONTEXTS}, found)
            vol = float(np.exp(rng.normal(np.log(900), .35)))
            shape = rng.standard_t(tails)/np.sqrt(tails/(tails-2)) if tails else rng.normal()
            batch.append({'source': s, 'symbol': f'C{rng.integers(1500)}', 'decision_session': day, 'noise_bp': vol, 'columns': row,
                          'excess_return': (float(r.dense(row)@truth)+common+vol*shape)/1e4})
        if (i+1) % 125 == 0 or i == days-1:
            m.learn(b, batch)
            X = np.array([r.dense(c['columns']) for c in batch])
            w = 1/np.array([c['noise_bp'] for c in batch])**2
            plain += X.T@(X*w[:, None])
            plain_shift += X.T@(w*np.array([c['excess_return']*1e4 for c in batch]))
            batch = []
            cov = np.linalg.inv(plain)
            fit = cov@plain_shift
            for k, v in r.registry().items():
                c = np.zeros(size)
                c[[r.design()['index'][n] for n in v['columns']]] = 1.
                if v['kind'] != 'signal' and b['seen'].get(k, {}).get('cases', 0) >= 10 and abs(c@fit) > 1.96*np.sqrt(c@cov@c):
                    naive.add(k)
            t = r.table(b)
            now = {k for k, v in t.items() if v['tier'] == 'supported' and v['kind'] != 'signal'}
            ever |= now
            for k in now:
                first.setdefault(k, [i+1, round(t[k]['forward']['effective']), round(t[k]['effect_bp'])])
    s = b['scores']
    return {'ever': sorted(ever), 'naive': sorted(naive), 'first': first, 'gain': s['full']-s['signals'], 'cases': b['events'],
            'pair_effect': t['pair:contract+insider']['effect_bp'], 'pair_cases': t['pair:contract+insider']['forward']['effective'],
            'possible': [k for k, v in t.items() if v['tier'] == 'possible' and v['kind'] != 'signal']}


def run(name, worlds, days, per_day, planted, tails=4, shock=290., pairs=.25, pool=None):
    out = list(pool.map(world, [(1000+i, days, per_day, planted, tails, shock, pairs) for i in range(worlds)]))
    real = {k for k, v in r.registry().items() if any(planted.get(c) for c in v['columns'])}
    wrong = [bool(set(o['ever'])-real) for o in out]
    target = 'pair:contract+insider'
    found = [o['first'][target][1] for o in out if target in o['first']]
    return {'world': name, 'worlds': worlds, 'cases_each': round(np.mean([o['cases'] for o in out])), 'ever_announced_something_false': np.mean(wrong), 
            'usual_shortcut_false_per_world': round(float(np.mean([len(set(o['naive'])-real) for o in out])), 1),
            'found_planted_pair': len(found)/worlds if planted else None, 'cases_when_found': round(float(np.median(found))) if found else None,
            'pair_estimate_bp': round(float(np.mean([o['pair_effect'] for o in out])), 1), 'pair_cases': round(float(np.mean([o['pair_cases'] for o in out]))),
            'relationships_improve_predictions': np.mean([o['gain'] > 0 for o in out]), 'possible_per_world': round(float(np.mean([len(o['possible']) for o in out])), 2)}


if __name__ == '__main__':
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 48
    big = {'pair:contract+insider': 250.}
    with ProcessPoolExecutor() as pool:
        for row in (
                run('Nothing is related (fat tails, shared shocks)', n, 2000, 8, {}, pool=pool),
                run('Nothing is related, five years, sparse', n, 1250, 2, {}, pool=pool),
                run('Insider plus contract adds 100 bp', n, 2000, 8, {'pair:contract+insider': 100.}, pool=pool),
                run('Insider plus contract adds 250 bp', n, 2000, 8, big, pool=pool),
                run('Insider plus contract adds 250 bp, one year of live events only', n, 250, 4, big, pool=pool),
                run('Insider plus contract is worth 150 bp less', n, 2000, 8, {'pair:contract+insider': -150.}, pool=pool)):
            print(json.dumps(row), flush=True)
