"""Is the alternative data model too careful, and do large insider purchases pay? (trials A1 and A2)

Uses the 74,303 real events from ``build_relationship_history.py`` and, as a control,
the same companies judged 126 sessions later, when the news was old. The groups were
fixed before looking. Returns are 20-session returns above SPY, after costs.

    PYTHONPATH=engine:engine/scripts python engine/scripts/build_alt_study.py CACHE
"""
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import sys
import numpy as np
import build_relationship_history as events
from midas.v5 import relations, thesis as model

OUT = Path(__file__).parents[1]/'midas'/'v5'/'alt_study.json'
INSIDER = 'SEC Form 4'
SIZES = (('$25,000 to $100,000', 25e3, 1e5), ('$100,000 to $500,000', 1e5, 5e5), ('$500,000 to $1 million', 5e5, 1e6), ('$1 million to $5 million', 1e6, 5e6), ('$5 million or more', 5e6, 1e99))
BANDS = ((0, .4), (.4, .5), (.5, .55), (.55, .6), (.6, .7), (.7, 1.01))


def amount(r):
    return 25_000*400**r['columns'].get('signal:insider:size', 0.)*1.0001


def describe(rows, block):
    """Overlapping events of one company count once. Everything within 20 sessions may move together."""
    last, w, y, b = {}, [], [], []
    for r in sorted(rows, key=lambda r: (r['decision_session'], r['symbol'])):
        fresh = model.fresh_share(last.get(r['symbol']), r['decision_session'])
        last[r['symbol']] = r['decision_session']
        if fresh:
            w.append(fresh), y.append(r['excess_return']), b.append(block[r['decision_session']])
    if len(w) < 30:
        return None
    w, y, b = np.array(w), np.array(y), np.array(b)
    mean, groups = float((w*y).sum()/w.sum()), np.zeros(max(b)+1)
    np.add.at(groups, b, w*(y-mean))
    margin = 1.96*float(np.sqrt((groups**2).sum())/w.sum())
    return {'cases': round(float(w.sum())), 'mean': round(mean, 5), 'low': round(mean-margin, 5), 'high': round(mean+margin, 5), 'beat': round(float(np.average(y > 0, weights=w)), 4)}


def walk(rows):
    """The confidence each event would have been given with what was known by the end of the year before."""
    by, beliefs = defaultdict(list), model.initial_beliefs()
    for r in rows:
        by[r['decision_session'][:4]].append(r)
    for year in sorted(by):
        view = model.prepare(beliefs)
        for r in by[year]:
            x = relations.dense(r['columns'])
            edge = sum(p['counted_bp'] for p in model.weigh(r['columns'], view))
            r['confidence'] = model.phi((edge-model.COST_BP)/float(np.sqrt(x@view['covariance']@x)))
        beliefs = model.learn(beliefs, by[year])


def main():
    cache = Path(sys.argv[1])
    relations.HISTORY_FILE = cache/'none.json'
    relations.history.cache_clear()
    with ProcessPoolExecutor(2) as pool:
        later = pool.submit(events.cases, cache, events.PLACEBO)
        real = events.cases(cache)[0]
        old = later.result()[0]
    block = {d: i//model.HORIZON for i, d in enumerate(sorted({r['decision_session'] for r in [*real, *old]}))}
    pair = lambda pick: {'real': describe([r for r in real if pick(r)], block), 'later': describe([r for r in old if pick(r)], block)}
    insider = lambda r: r['source'] == INSIDER
    large = lambda r: insider(r) and amount(r) >= model.LARGE
    walk(real)
    out = {'events': len(real), 'from': min(r['decision_session'] for r in real), 'to': max(r['decision_session'] for r in real), 'large_from': model.LARGE,
           'sizes': [{'label': name, **pair(lambda r: insider(r) and a <= amount(r) < b)} for name, a, b in SIZES], 'large': pair(large),
           'large_chief': pair(lambda r: large(r) and r['columns'].get('signal:insider:seniority', 0) >= 1), 'large_together': pair(lambda r: large(r) and r['columns'].get('signal:insider:cluster', 0) > 0),
           'large_eras': [{'label': f'{a} to {b-1}', **pair(lambda r: large(r) and a <= int(r['decision_session'][:4]) < b)} for a, b in ((2010, 2014), (2014, 2018), (2018, 2022), (2022, 2027))],
           'contracts': pair(lambda r: not insider(r)),
           'bands': [{'low': a, 'high': min(b, 1.), 'all': describe([r for r in real if r['decision_session'] > '2012' and a <= r['confidence'] < b], block),
                      'insider': describe([r for r in real if insider(r) and r['decision_session'] > '2012' and a <= r['confidence'] < b], block)} for a, b in BANDS]}
    OUT.write_text(json.dumps(out, separators=(',', ':'))+'\n')
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
