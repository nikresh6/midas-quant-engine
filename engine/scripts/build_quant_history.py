"""Fifty years of evidence for Adaptive Quant (trials Q1 to Q4).

The six strategies, their settings, the stop, the regimes and the prices were committed
before any outcome was computed (commit 135b998) and have not changed. Three things
changed after results were seen, and each is a trial in the research log: how trades close
together are weighted (a mistake that favoured losers), how much evidence a purchase
needs, and how fast live results may overrule the past.

Prices   Yahoo daily closes adjusted for dividends and splits. Each ETF's own record is
         extended back with the closest older series. An older series has only a daily
         close, so its trades fill at the NEXT close. An ETF fills at the next open.
         Long government bonds before 1986 are computed from the 30-year Treasury yield.
         Gold starts in 2000: mining shares follow miners, not gold.
Weight   A trade on the ETF counts 1, on an older series 1/2, before 1976 1/4.
         Several trades by one strategy in one month share one market and count for less.
Cost     10 bp a side, as in the live ledger.
Known limits: today's ETFs were chosen because they survived. Old indices leave out
dividends. Old fund prices can lag, which flatters trend rules. Every rule tested here
was already famous, so part of this record is why it is famous.

    PYTHONPATH=engine python engine/scripts/build_quant_history.py CACHE [--write]
"""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
import gzip
import json
import sys
import time
import numpy as np
import requests
from midas.v5 import quant as q

LAST = '2026-12-22'
OUT = Path(__file__).parents[1]/'midas'/'v5'
CHAIN = {'SPY': ('^GSPC',), 'QQQ': ('^NDX', '^IXIC'), 'IWM': ('^RUT', 'PRNHX'), 'EFA': ('SCINX',), 'EEM': ('VEIEX',), 'TLT': ('VUSTX', '^TYX'),
         'GLD': ('GC=F',), 'XLK': ('FSPTX',), 'XLE': ('FSENX',), 'XLF': ('FIDSX',)}
LABEL = {'^GSPC': 'S&P 500 index', '^NDX': 'Nasdaq 100 index', '^IXIC': 'Nasdaq Composite index', '^RUT': 'Russell 2000 index', 'PRNHX': 'T. Rowe Price New Horizons fund',
         'SCINX': 'DWS international stock fund', 'VEIEX': 'Vanguard emerging markets fund', 'VUSTX': 'Vanguard long Treasury fund', '^TYX': 'Computed from the 30-year Treasury yield',
         'GC=F': 'Gold futures', 'FSPTX': 'Fidelity technology fund', 'FSENX': 'Fidelity energy fund', 'FIDSX': 'Fidelity financials fund'}
START = '1985-01-01'
MATCHES, APART, AHEAD = 12, 63, 21


def load(cache, s):
    path = cache/(s.replace('^', '_').replace('=', '-')+'.json')
    if not path.exists():
        for n in range(5):
            r = requests.get(f'https://query1.finance.yahoo.com/v8/finance/chart/{s}?period1=-1600000000&period2=1798700400&interval=1d&events=div%2Csplits', headers={'User-Agent': 'Mozilla/5.0'}, timeout=60)
            if r.ok:
                break
            time.sleep(2**n)
        d = r.json()['chart']['result'][0]
        p, zone = d['indicators']['quote'][0], d['meta'].get('gmtoffset') or 0
        a = (d['indicators'].get('adjclose') or [{}])[0].get('adjclose') or p['close']
        path.write_text(json.dumps({'rows': [((datetime(1970, 1, 1)+timedelta(seconds=t+zone)).date().isoformat(), o, h, l, c, v, x)
                                             for t, o, h, l, c, v, x in zip(d['timestamp'], p['open'], p['high'], p['low'], p['close'], p['volume'], a) if c]}))
    return [r for r in json.loads(path.read_text())['rows'] if r[0] <= LAST]


def bond(rows, years=25):
    """A 25-year government bond, bought fresh each day at yesterday's yield."""
    n, out, level, before = 2*years, [], 1., None
    price = lambda c, y: c/2*(1-(1+y/2)**-n)/(y/2)+(1+y/2)**-n
    for r in rows:
        y = r[4]/100
        if before:
            level *= price(before, y)+before/252
        before = y
        out.append((r[0], *[None]*5, level))
    return out


def chain(cache, s):
    """[(date, open, close, layer)] with layer 0 for the ETF itself, and how many impossible jumps were removed."""
    index = {r[0]: r[6] for r in load(cache, '^GSPC')}
    days = sorted(index)
    moved = {b: abs(index[b]/index[a]-1) for a, b in zip(days, days[1:])}
    rows, removed = [(r[0], r[1]*r[6]/r[4] if r[1] else r[6], r[6], 0) for r in load(cache, s)], 0
    for layer, p in enumerate(CHAIN[s], 1):
        old = load(cache, p)
        old = bond(old) if p == '^TYX' else old
        have = {r[0] for r in old}
        join = next(x for x in rows if x[0] in have)
        past = [(r[0], r[6]) for r in old if r[0] <= join[0]]
        level, before = join[2], []
        for (d, a), (e, b) in reversed(list(zip(past, past[1:]))):
            step = b/a
            if abs(step-1) > .10 and moved.get(e, 0) < .04:
                # A fund paying out its yearly gains looks like a crash that no market had.
                step, removed = 1., removed+1
            level /= step
            before.append((d, level, level, layer))
        rows = before[::-1]+[x for x in rows if x[0] >= join[0]]
    return rows, removed


def ordinal(days):
    return np.array([date.fromisoformat(d).toordinal() for d in days], np.int32)


class Series:
    def __init__(self, symbol, rows):
        self.symbol, self.dates = symbol, [r[0] for r in rows]
        self.close, self.layer = np.array([r[2] for r in rows]), np.array([r[3] for r in rows])
        self.fill = np.where(self.layer == 0, [r[1] for r in rows], self.close)
        self.i = q.indicators(self.close)
        self.x, self.g = q.features(self.i), q.regime_code(self.i)
        self.at = {d: k for k, d in enumerate(self.dates)}


def places(series):
    days = sorted(set().union(*[s.dates for s in series.values()]))
    where = {d: k for k, d in enumerate(days)}
    table = {}
    for name, s in series.items():
        k = np.array([where[d] for d in s.dates])
        table[name] = {f: np.full(len(days), np.nan) for f in ('r126', 'slow')}
        for f in table[name]:
            table[name][f][k] = s.i[f]
    ranks = q.strengths(table)
    return {name: ranks[name][[where[d] for d in s.dates]] for name, s in series.items()}


def collect(series):
    out, place = [], places(series)
    for name, s in series.items():
        drift = np.diff(np.log(s.close), prepend=np.log(s.close[0]))
        for key, (enter, leave) in q.rules(s.i, place[name]).items():
            for t in q.replay(s.i, enter, leave, s.fill, q.STRATEGIES[key]['limit']):
                k, day = t['t'], s.dates[t['t']]
                weight = (1. if s.layer[k] == 0 else .5)*(.5 if day < '1976' else 1.)
                usual = float(np.mean(drift[1:]))*(t['end']-k-1)/t['unit']
                out.append({**t, 'symbol': name, 'strategy': key, 'day': day, 'closed': s.dates[t['end']], 'regime': int(s.g[k]), 'x': s.x[k], 'layer': int(s.layer[k]), 'weight': weight, 'usual': usual})
    out.sort(key=lambda t: (t['closed'], t['day'], t['symbol'], t['strategy']))
    seen, groups = defaultdict(int), defaultdict(list)
    for t in out:
        groups[t['day'], t['strategy']].append(t)
    for (day, key), found in sorted(groups.items()):
        w = q.shared_weight(seen[key, day[:7]], len(found))
        seen[key, day[:7]] += len(found)
        for t in found:
            t['weight'] *= w
    return out


def mean(rows, field='r', less=None):
    """Weighted average with an error that lets everything in one quarter move together."""
    w = np.array([t['weight'] for t in rows])
    y = np.array([np.clip(t[field], -3, 3)-(np.clip(t[less], -3, 3) if less else 0.) for t in rows])
    m = float((w*y).sum()/w.sum())
    block = defaultdict(float)
    for t, a, b in zip(rows, w, y):
        block[t['day'][:4]+str((int(t['day'][5:7])-1)//3)] += a*(b-m)
    return {'n': len(rows), 'cases': round(float(w.sum()), 1), 'r': round(m, 4), 'error': round(float(np.sqrt(sum(v*v for v in block.values()))/w.sum()), 4),
            'wins': round(float((w*(y > 0)).sum()/w.sum()), 4), 'days': round(float(np.mean([t['end']-t['t']-1 for t in rows])), 1)}


def walk(trades):
    """Judge each trade at its entry, using only trades already closed by then."""
    record = {k: q.empty_record() for k in q.KEYS}
    past = {k: {'x': np.zeros((len(trades), len(q.FEATURES))), 'w': np.zeros(len(trades)), 'r': np.zeros(len(trades)), 'n': 0} for k in q.KEYS}
    scores, trail = {k: 0. for k in q.VIEWS}, []
    done, events = 0, sorted(range(len(trades)), key=lambda k: (trades[k]['day'], trades[k]['symbol'], trades[k]['strategy']))
    for k in events:
        t = trades[k]
        while done < len(trades) and trades[done]['closed'] <= t['day']:
            u = trades[done]
            for v, s in q.score(u['opinions'], u['r'], u['weight']).items():
                scores[v] += s
            q.learn(record[u['strategy']], u['regime'], q.KIND[u['symbol']], u['r'], u['weight']*q.PAST)
            p = past[u['strategy']]
            p['x'][p['n']], p['w'][p['n']], p['r'][p['n']] = u['x'], u['weight']*q.PAST, u['r']
            p['n'] += 1
            done += 1
        p = past[t['strategy']]
        n = p['n']
        t['opinions'] = q.judge(record[t['strategy']], t['regime'], q.KIND[t['symbol']], q.nearby(t['x'], p['x'][:n], p['w'][:n], p['r'][:n]))
        voice = q.voices({v: x*q.PAST for v, x in scores.items()})
        t['edge'], t['doubt'], t['probability'] = q.blend(t['opinions'], voice)
        if not trail or trail[-1]['day'][:4] != t['day'][:4]:
            trail.append({'day': t['day'], **{v: round(x-scores['all'], 3) for v, x in scores.items()}})
    for u in trades[done:]:
        for v, s in q.score(u['opinions'], u['r'], u['weight']).items():
            scores[v] += s
        q.learn(record[u['strategy']], u['regime'], q.KIND[u['symbol']], u['r'], u['weight']*q.PAST)
    return record, scores, trail


def fund(series, trades, bar=q.BAR, first=START, last=LAST, blind=False, seed=0):
    """The whole fund, day by day, with the live sizing and limits."""
    clock = [d for d in series['SPY'].dates if first <= d <= last]
    starts = defaultdict(list)
    for t in trades:
        starts[t['day']].append(t)
    cash, held, equity, high, curve, taken = 1., {}, 1., 1., [], []
    pending, luck = [], np.random.default_rng(seed)
    for d in clock:
        for s in list(held):
            h, a = held[s], series[s]
            k = a.at.get(d)
            if k is None:
                continue
            if h['trade']['closed'] == d:
                cash += h['value']*a.fill[k]/h['mark']*(1-q.COST)
                del held[s]
            else:
                h['value'] *= a.close[k]/h['mark']
                h['mark'] = a.close[k]
        for t in pending:
            a, k = series[t['symbol']], series[t['symbol']].at.get(d)
            if k is None or k != t['t']+1:
                continue
            spend = min(t['size']*equity, cash/(1+q.COST))
            cash -= spend*(1+q.COST)
            held[t['symbol']] = {'value': spend*a.close[k]/a.fill[k], 'mark': a.close[k], 'trade': t}
            taken.append(t)
        equity = cash+sum(h['value'] for h in held.values())
        high = max(high, equity)
        fall = equity/high-1
        scale = 0. if fall <= q.LIMITS['pause'] else .5 if fall <= q.LIMITS['halve'] else 1.
        # A long pause must end, or one bad spell would close the fund for good.
        high = max(equity, high*(1-.0008)) if fall < 0 else high
        curve.append((d, equity, 1-cash/equity))
        ideas = [{**t} for t in starts.get(d, ())]
        if blind:
            for t in ideas:
                t['probability'] = .8+luck.random()*1e-6
        pending = q.choose(ideas, {s: h['value']/equity for s, h in held.items()}, scale, bar)
    return curve, taken


def summary(curve, spy, cut=None):
    rows = [c for c in curve if not cut or cut[0] <= c[0] < cut[1]]
    e, x = np.array([c[1] for c in rows]), np.array([c[2] for c in rows])
    b = np.array([spy.close[spy.at[c[0]]] for c in rows])
    r, m = e[1:]/e[:-1]-1, b[1:]/b[:-1]-1
    matched = np.r_[1., np.cumprod(1+x[:-1]*m)]
    years = len(r)/252
    def line(v, d):
        return {'yearly': round(float((v[-1]/v[0])**(1/years)-1), 4), 'worst': round(float((v/np.maximum.accumulate(v)-1).min()), 4), 'sharpe': round(float(d.mean()/d.std()*np.sqrt(252)), 3)}
    gap = r-x[:-1]*m
    return {'years': round(years, 1), 'fund': line(e, r), 'spy': line(b, m), 'same_exposure': line(matched, matched[1:]/matched[:-1]-1), 'invested': round(float(x.mean()), 3),
            't': round(float(gap.mean()/gap.std()*np.sqrt(len(gap))), 2)}


def regimes(series):
    """Do the regimes say anything about the next month, judged only with earlier months? Three ways of sorting compete."""
    ways = {'trend': lambda g: g//2, 'mood': lambda g: g % 2, 'regime': lambda g: g}
    rows, error, plain, n = defaultdict(list), {w: [0., 0.] for w in ways}, [0., 0.], 0
    for s in series.values():
        past = []
        for t in range(q.WARMUP, len(s.close)-AHEAD, AHEAD):
            y, g = q.month_after(s.close[t:t+AHEAD+1], s.i['slow'][t]), int(s.g[t])
            if len(past) > 60:
                n += 1
                for k in (0, 1):
                    usual = np.mean([v[k] for _, v in past])
                    plain[k] += (y[k]-usual)**2
                    for w, f in ways.items():
                        near = [v[k] for c, v in past if f(c) == f(g)]
                        trust = len(near)/(len(near)+20)
                        error[w][k] += (y[k]-(trust*np.mean(near)+(1-trust)*usual if near else usual))**2
            past.append((g, y))
            rows[g].append((float(s.close[t+AHEAD]/s.close[t]-1), *y))
    every = [x for v in rows.values() for x in v]
    average = lambda some: [round(float(np.mean([x[k] for x in some])), 4) for k in (1, 2)]
    return {'tests': n, 'skill': {w: {'direction': round(1-e[0]/plain[0], 4), 'swings': round(1-e[1]/plain[1], 4)} for w, e in error.items()}, 'usual': average(every),
            'table': {list(q.REGIMES)[g]: {'months': len(v), 'average': round(float(np.mean([x[0] for x in v])), 4), 'rose': round(float(np.mean([x[0] > 0 for x in v])), 3),
                                           'bad': round(float(np.quantile([x[0] for x in v], .1)), 4), 'good': round(float(np.quantile([x[0] for x in v], .9)), 4), 'expected': average(v)} for g, v in sorted(rows.items())}}


def matches(s, t, count=MATCHES):
    """The most similar earlier days, at least a quarter apart and at least a year old."""
    d = np.sqrt(((s.x[q.WARMUP:max(q.WARMUP, t-252)]-s.x[t])**2).mean(axis=1))
    out = []
    for k in np.argsort(d):
        if all(abs(k-j) >= APART for j in out):
            out.append(int(k))
            if len(out) == count:
                break
    return [(k+q.WARMUP, float(d[k])) for k in out]


def similar(series):
    """Is the average of what followed similar moments a better forecast than the plain average?"""
    a = b = n = 0
    for s in series.values():
        for t in range(q.WARMUP+252*8, len(s.close)-AHEAD, 42):
            f = lambda k: float(np.log(s.close[k+AHEAD]/s.close[k]))/(s.i['slow'][k]*np.sqrt(AHEAD))
            usual = np.mean([f(k) for k in range(q.WARMUP, t-AHEAD, AHEAD)])
            guess = np.mean([f(k) for k, _ in matches(s, t)])
            a, b, n = a+(f(t)-guess)**2, b+(f(t)-usual)**2, n+1
    return {'r2': round(1-a/b, 4), 'tests': n}


def build(cache):
    needed = sorted({*q.UNIVERSE, *[p for c in CHAIN.values() for p in c]})
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda s: load(cache, s), needed))
    raw = {s: chain(cache, s) for s in q.UNIVERSE}
    series = {s: Series(s, r[0]) for s, r in raw.items()}
    trades = collect(series)
    record, scores, trail = walk(trades)
    out = {'version': q.VERSION, 'built': LAST, 'trades': len(trades), 'first': min(t['day'] for t in trades), 'removed': {s: r[1] for s, r in raw.items()},
           'series': {s: [{'name': ('The ETF itself' if k == 0 else LABEL[CHAIN[s][k-1]]), 'from': x.dates[int(np.argmax(x.layer == k))]} for k in range(int(x.layer.max()), -1, -1)] for s, x in series.items()}}
    out['strategies'] = {k: {'all': mean(rows := [t for t in trades if t['strategy'] == k]), 'beyond_holding': mean(rows, less='usual'), 'etf': mean([t for t in rows if t['layer'] == 0]),
                             'older': mean([t for t in rows if t['layer'] > 0]),
                             'regimes': {g: mean(c) for n, g in enumerate(q.REGIMES) if len(c := [t for t in rows if t['regime'] == n]) >= 10},
                             'markets': {m: mean(c) for m in q.UNIVERSE if len(c := [t for t in rows if t['symbol'] == m]) >= 10},
                             'decades': {y: mean(c) for y in range(1920, 2030, 10) if len(c := [t for t in rows if int(t['day'][:4])//10*10 == y]) >= 10}} for k in q.KEYS}
    out['views'] = {'scores': scores, 'voices': q.voices({v: x*q.PAST for v, x in scores.items()}), 'trail': trail}
    out['regimes'], out['similar'] = regimes(series), similar(series)
    spy, sims = series['SPY'], {}
    for name, bar, blind in (('chosen', q.BAR, False), ('stricter', .6, False), ('strictest', .7, False), ('no_choice', q.BAR, True)):
        curve, taken = fund(series, trades, bar, blind=blind)
        sims[name] = {**summary(curve, spy), 'trades': len(taken), 'eras': {f'{a}s': summary(curve, spy, (str(a), str(a+10))) for a in (1985, 1995, 2005, 2015)}}
        if name == 'chosen':
            sims[name]['curve'] = [(d, round(e, 4), round(x, 3), round(float(spy.close[spy.at[d]]), 3)) for d, e, x in curve[::21]]
            sims[name]['by_strategy'] = {k: sum(t['strategy'] == k for t in taken) for k in q.KEYS}
    out['fund'] = sims
    return out, series, trades, record


def save(out, series, trades, record):
    """Two small files the live fund loads: numbers for the machine, and a summary for the page."""
    arrays = {}
    for name, s in series.items():
        arrays |= {f'{name}_day': ordinal(s.dates), f'{name}_close': s.close.astype(np.float32), f'{name}_layer': s.layer.astype(np.uint8),
                   f'{name}_x': np.nan_to_num(s.x).astype(np.float16), f'{name}_g': s.g.astype(np.uint8)}
    arrays |= {'x': np.array([t['x'] for t in trades], np.float16), 'weight': np.array([t['weight'] for t in trades], np.float32), 'r': np.array([t['r'] for t in trades], np.float32),
               'strategy': np.array([q.KEYS.index(t['strategy']) for t in trades], np.uint8), 'symbol': np.array([q.UNIVERSE.index(t['symbol']) for t in trades], np.uint8),
               'regime': np.array([t['regime'] for t in trades], np.uint8), 'day': ordinal([t['day'] for t in trades])}
    np.savez_compressed(OUT/'quant_history.npz', **arrays)
    text = json.dumps({**out, 'record': record}, separators=(',', ':'), default=float)
    (OUT/'quant_history.json.gz').write_bytes(gzip.compress(text.encode(), mtime=0))


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    out, series, trades, record = build(folder)
    if '--write' in sys.argv:
        save(out, series, trades, record)
    for k, v in out['strategies'].items():
        print(f"{k:10}", {a: (v[a]['n'], v[a]['cases'], v[a]['r'], v[a]['error'], v[a]['wins']) for a in ('all', 'beyond_holding', 'etf', 'older')}, v['all']['days'])
        print('    ', {g: (x['cases'], x['r'], x['error']) for g, x in v['regimes'].items()})
        print('    ', {g: (x['cases'], x['r'], x['error']) for g, x in v['markets'].items()})
        print('    ', {g: (x['cases'], x['r']) for g, x in v['decades'].items()})
    print('views', out['views']['scores'], out['views']['voices'], out['views']['trail'][::8])
    print('regimes', out['regimes'], '\nsimilar', out['similar'])
    for k, v in out['fund'].items():
        print(k, {a: b for a, b in v.items() if a not in ('curve', 'eras')}, '\n     ', {e: (x['fund'], x['spy'], x['same_exposure'], x['t']) for e, x in v['eras'].items()})
