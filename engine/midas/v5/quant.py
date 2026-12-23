"""Adaptive Quant: the pure rules shared by the historical study and the live fund.

One question is asked of every strategy on every ETF each day: given what is
known now, does a trade like this earn more than it costs? Results are measured
in R, the net return divided by the amount risked to the stop.

Everything is judged on closing prices, so a series that has no open, high or
low (an old index or a fund's daily price) is tested by the same rules as an ETF.
Nothing here reads a clock, a network or a database.
"""
from math import erf, exp, log, pi, sqrt
import numpy as np

VERSION = 'adaptive-quant-v1'
UNIVERSE = ('SPY', 'QQQ', 'IWM', 'EFA', 'EEM', 'TLT', 'GLD', 'XLK', 'XLE', 'XLF')
NAMES = {'SPY': 'Large US companies', 'QQQ': 'Nasdaq 100', 'IWM': 'Small US companies', 'EFA': 'Developed markets abroad', 'EEM': 'Emerging markets',
         'TLT': 'Long US government bonds', 'GLD': 'Gold', 'XLK': 'US technology', 'XLE': 'US energy', 'XLF': 'US banks and finance'}
STOCKS = tuple(s for s in UNIVERSE if s not in ('TLT', 'GLD'))
KIND = {**{s: 'stocks' for s in STOCKS}, 'TLT': 'bonds', 'GLD': 'gold'}
WARMUP = 274
COST = .0010
STOP = 4.
HALF_LIFE = 20

# Standard settings from the literature, fixed before any result was computed.
STRATEGIES = {
    'trend': {'label': 'Trend following', 'limit': 60, 'idea': 'Prices that are rising steadily often keep rising for a while.',
              'enter': 'The 20-day average crosses above the 50-day average while the price is above its 200-day average.',
              'leave': 'The 20-day average falls back below the 50-day average.', 'fails': 'Sideways markets, where the averages keep crossing back.'},
    'momentum': {'label': 'Momentum', 'limit': 60, 'idea': 'What has gone up over several months has tended to keep going for a few more.',
                 'enter': 'The six-month return turns positive while the one-month return is also positive.',
                 'leave': 'The three-month return turns negative.', 'fails': 'Sudden reversals after a long run.'},
    'breakout': {'label': 'Breakout', 'limit': 60, 'idea': 'A price at a new high has nobody left waiting to sell at break-even.',
                 'enter': 'The price closes above its highest close of the last 55 days.',
                 'leave': 'The price closes below its lowest close of the last 20 days.', 'fails': 'False breakouts that fall straight back.'},
    'pullback': {'label': 'Buy the dip', 'limit': 10, 'idea': 'In a rising market, short sharp dips are often bought back within days.',
                 'enter': 'The two-day strength index drops below 10 while the price is above its 200-day average.',
                 'leave': 'The price closes back above its 5-day average.', 'fails': 'The dip that turns out to be the start of a fall.'},
    'reversion': {'label': 'Rebound', 'limit': 15, 'idea': 'A price stretched far below its recent average tends to snap back.',
                  'enter': 'The price closes more than two standard deviations below its 20-day average.',
                  'leave': 'The price closes back above its 20-day average.', 'fails': 'Crashes, where cheap keeps getting cheaper.'},
    'strength': {'label': 'Relative strength', 'limit': 60, 'idea': 'Markets that lead the others have tended to keep leading.',
                 'enter': 'It becomes one of the three strongest of the ten ETFs over six months, and is rising.',
                 'leave': 'It drops out of the top five, or its six-month return turns negative.', 'fails': 'Leadership that changes quickly.'},
}
KEYS = tuple(STRATEGIES)
TRENDS = ('up', 'mixed', 'down')
REGIMES = {
    'up-calm': {'label': 'Calm climb', 'meaning': 'Rising steadily, with small daily moves.'},
    'up-wild': {'label': 'Bumpy climb', 'meaning': 'Rising, but with unusually large daily moves.'},
    'mixed-calm': {'label': 'Quiet drift', 'meaning': 'No clear direction, and little movement.'},
    'mixed-wild': {'label': 'Choppy', 'meaning': 'No clear direction, with large moves both ways.'},
    'down-calm': {'label': 'Slow slide', 'meaning': 'Falling, but without panic.'},
    'down-wild': {'label': 'Sell-off', 'meaning': 'Falling, with unusually large daily moves.'},
}
WILD = .70
FEATURES = (
    ('month', 'The last month'), ('quarter', 'The last three months'), ('year', 'The last year'), ('average', 'Distance from its 200-day average'),
    ('jumpy', 'How jumpy it is, against its last three years'), ('below', 'How far below its one-year high'), ('change', 'Getting calmer or wilder'))
SPAN = 21*12

# ---------- indicators ----------

def average(c, n):
    out = np.full(len(c), np.nan)
    if len(c) >= n:
        total = np.cumsum(np.r_[0., c])
        out[n-1:] = (total[n:]-total[:-n])/n
    return out


def extreme(c, n, best):
    """Highest or lowest of the n closes BEFORE today."""
    out = np.full(len(c), np.nan)
    if len(c) > n:
        out[n:] = best(np.lib.stride_tricks.sliding_window_view(c, n)[:-1], axis=1)
    return out


def back(c, n):
    out = np.full(len(c), np.nan)
    out[n:] = c[n:]/c[:-n]-1
    return out


def smooth(x, a, first):
    out, v = np.full(len(x), np.nan), None
    for i in range(first, len(x)):
        v = x[i] if v is None else v+a*(x[i]-v)
        out[i] = v
    return out


def spread(c, n):
    m, s = average(c, n), average(c*c, n)
    return np.sqrt(np.maximum(s-m*m, 0.))


def indicators(close):
    c = np.asarray(close, dtype=float)
    r = np.r_[0., np.diff(np.log(c))]
    move = np.r_[0., np.diff(c)]
    up, down = smooth(np.maximum(move, 0.), .5, 1), smooth(np.maximum(-move, 0.), .5, 1)
    with np.errstate(invalid='ignore', divide='ignore'):
        rsi = np.where(up+down > 0, 100*up/(up+down), 50.)
    vol = np.sqrt(smooth(r*r, 1-.5**(1/HALF_LIFE), 1))
    vol[:HALF_LIFE] = np.nan
    mid, width = average(c, 20), spread(c, 20)
    slow = spread(r, 252)
    slow[:252] = np.nan
    rank = np.full(len(c), np.nan)
    for i in range(WARMUP-1, len(c)):
        window = vol[max(HALF_LIFE, i-755):i+1]
        rank[i] = np.mean(window <= vol[i])
    high = extreme(np.r_[c, c[-1:]], 252, np.max)[1:] if len(c) > 252 else np.full(len(c), np.nan)
    return {'close': c, 'a5': average(c, 5), 'a20': mid, 'a50': average(c, 50), 'a200': average(c, 200), 'low_band': mid-2*width,
            'high55': extreme(c, 55, np.max), 'low20': extreme(c, 20, np.min), 'rsi2': rsi, 'r21': back(c, 21), 'r63': back(c, 63), 'r126': back(c, 126), 'r252': back(c, 252),
            'vol': np.maximum(vol, .002), 'slow': np.maximum(slow, .002), 'rank': rank, 'high252': high}


def features(i):
    """Seven plain facts, each on a scale where 1 is about one normal move for that market."""
    s = i['slow']
    with np.errstate(invalid='ignore', divide='ignore'):
        x = np.stack([i['r21']/(s*sqrt(21)), i['r63']/(s*sqrt(63)), i['r252']/(s*sqrt(252)), (i['close']/i['a200']-1)/(s*sqrt(100)),
                      (i['rank']-.5)*3, (i['close']/i['high252']-1)/(s*sqrt(126)), 2*np.log(i['vol']/s)], axis=1)
    return np.clip(x, -3, 3)


def trend_code(i):
    """0 rising, 1 mixed, 2 falling."""
    above, stacked = i['close'] > i['a200'], i['a50'] > i['a200']
    return np.where(above & stacked, 0, np.where(~above & ~stacked, 2, 1))


def regime_code(i):
    """Six regimes: direction first, then calm or wild."""
    return trend_code(i)*2+(i['rank'] > WILD)


def crossed(now):
    """True only on the day a condition becomes true."""
    return now & ~np.r_[True, now[:-1]]


def strengths(table):
    """{symbol: indicators on one shared calendar} -> rank 1 is strongest. Needs five markets."""
    x = np.stack([v['r126']/v['slow'] for v in table.values()])
    ok = np.isfinite(x)
    order = np.where(ok, (-np.where(ok, x, -np.inf)).argsort(axis=0).argsort(axis=0)+1., np.nan)
    order[:, ok.sum(axis=0) < 5] = np.nan
    return dict(zip(table, order))


def rules(i, place=None):
    """{strategy: (entry today, exit today)} as true or false for every day."""
    c = i['close']
    place = np.full(len(c), np.nan) if place is None else place
    with np.errstate(invalid='ignore'):
        out = {
            'trend': (crossed(i['a20'] > i['a50']) & (c > i['a200']), i['a20'] < i['a50']),
            'momentum': (crossed(i['r126'] > 0) & (i['r21'] > 0), i['r63'] < 0),
            'breakout': (crossed(c > i['high55']), c < i['low20']),
            'pullback': (crossed(i['rsi2'] < 10) & (c > i['a200']), c > i['a5']),
            'reversion': (crossed(c < i['low_band']), c > i['a20']),
            'strength': (crossed((place <= 3) & (i['r126'] > 0)), (place > 5) | (i['r126'] <= 0))}
    for enter, _ in out.values():
        enter[:WARMUP] = False
    return out


# ---------- what would have happened ----------

def result(entry, leave, unit, cost=COST):
    return (leave/entry*(1-cost)/(1+cost)-1)/unit


def replay(i, enter, leave, fill, limit):
    """Every trade one strategy would have made, one at a time. `fill` is the price obtained the day after."""
    c, out, t, n = i['close'], [], 0, len(i['close'])
    days = np.flatnonzero(enter)
    while True:
        k = np.searchsorted(days, t)
        if k == len(days) or days[k]+1 >= n:
            return out
        t = int(days[k])
        unit, start = STOP*float(i['vol'][t]), float(fill[t+1])
        floor, end, why = start*(1-unit), None, None
        for j in range(t+1, n):
            why = 'stop' if c[j] < floor else 'rule' if leave[j] else 'time' if j-t >= limit else None
            if why:
                end = j
                break
        if end is None or end+1 >= n:
            return out
        out.append({'t': t, 'end': end+1, 'r': result(start, float(fill[end+1]), unit), 'unit': unit, 'why': why})
        t = end+1


def month_after(closes, slow):
    """What a regime is supposed to say something about: direction and size of the next moves, in the market's own units."""
    moves = np.diff(np.log(closes))
    return float(moves.sum()/(slow*sqrt(len(moves)))), float(log(max(np.std(moves), 1e-6)/slow))


# ---------- what the record says ----------

VIEWS = {'all': 'Its whole record', 'trend': 'Its record when the market points this way', 'mood': 'Its record when markets are this calm or wild',
         'regime': 'Its record in this exact regime', 'similar': 'Its record in similar moments', 'market': 'Its record on this kind of market'}
CELLS = ('trend', 'mood', 'regime', 'market')
PRIOR, LOCAL, NOISE = .15, .15, 1.
SHARED = .5
NEAR = 80
# Below an even chance of covering its costs, a setup is only watched. Above it, better evidence buys more.
BAR = .50
# Past trades keep a quarter of their weight, so live results can change the engine's mind within years, not decades.
PAST = .25


def phi(z):
    return .5*(1+erf(z/sqrt(2)))


def shared_weight(before, together):
    """What each of today's trades still adds after `before` others by this strategy this month.

    Trades close together share one market. The weight is set at ENTRY: weighting by the
    order of closing would favour losers, because they are stopped out first.
    """
    count = lambda k: k/(1+(k-1)*SHARED) if k else 0.
    return (count(before+together)-count(before))/together


def shrink(weight, total, centre, prior):
    """Normal average pulled toward `centre` when there is little evidence."""
    precision = 1/prior**2+weight/NOISE**2
    return (centre/prior**2+total/NOISE**2)/precision, sqrt(1/precision)


def places(regime, kind):
    """Where one trade is filed under each way of sorting markets. Keys are text so they survive JSON."""
    return {'trend': TRENDS[regime//2], 'mood': 'wild' if regime % 2 else 'calm', 'regime': list(REGIMES)[regime], 'market': kind}


def judge(record, regime, kind, near=None):
    """Competing opinions about one strategy. `record` holds weighted sums; `near` is (weight, sum) for similar moments."""
    base, sd = shrink(*record['all'], 0., PRIOR)
    out = {'all': (base, sd)}
    for name, key in places(regime, kind).items():
        out[name] = shrink(*record[name].get(key, (0., 0.)), base, LOCAL)
    out['similar'] = shrink(*(near or (0., 0.)), base, LOCAL)
    return out


def blend(opinions, voice):
    mean = sum(voice[k]*m for k, (m, _) in opinions.items())
    variance = sum(voice[k]*(s*s+(m-mean)**2) for k, (m, s) in opinions.items())
    return mean, sqrt(variance), phi(mean/sqrt(variance))


def voices(scores):
    """Opinions that expected past results better speak louder."""
    top = max(scores.values())
    raw = {k: exp(max(-50., v-top)) for k, v in scores.items()}
    return {k: v/sum(raw.values()) for k, v in raw.items()}


def score(opinions, r, weight):
    """How well each opinion expected the result, before learning from it."""
    r = max(-3., min(3., r))
    return {k: weight*(-.5*log(2*pi*(NOISE**2+s*s))-(r-m)**2/(2*(NOISE**2+s*s))) for k, (m, s) in opinions.items()}


def empty_record():
    return {'all': (0., 0.), **{k: {} for k in CELLS}}


def learn(record, regime, kind, r, weight):
    r = max(-3., min(3., r))
    plus = lambda cell: (cell[0]+weight, cell[1]+weight*r)
    record['all'] = plus(record['all'])
    for name, key in places(regime, kind).items():
        record[name][key] = plus(record[name].get(key, (0., 0.)))


def merged(old, new):
    """The frozen past plus the live record."""
    add = lambda a, b: (a[0]+b[0], a[1]+b[1])
    return {'all': add(old['all'], new['all']), **{k: {c: add(old[k].get(c, (0., 0.)), new[k].get(c, (0., 0.))) for c in {*old[k], *new[k]}} for k in CELLS}}


def nearby(x, rows, weights, results, count=NEAR):
    """Weighted sum over the most similar past trades. Closer ones count for more."""
    if not len(rows):
        return 0., 0.
    d = np.sqrt(((rows-x)**2).mean(axis=1))
    pick = np.argpartition(d, count)[:count] if len(d) > count else np.arange(len(d))
    w = weights[pick]*np.exp(-.5*(d[pick]/.75)**2)
    return float(w.sum()), float((w*np.clip(results[pick], -3, 3)).sum())


# ---------- how much to buy ----------

LIMITS = {'position': .25, 'stocks': .75, 'total': 1., 'count': 6, 'risk_low': .0025, 'risk_high': .010, 'halve': -.12, 'pause': -.20}


def size(probability, unit, scale=1.):
    """Share of the fund, set so that hitting the stop costs 0.25% to 1% of it."""
    trust = max(0., min(1., (probability-BAR)/.3))
    return min(LIMITS['position'], (LIMITS['risk_low']+(LIMITS['risk_high']-LIMITS['risk_low'])*trust)/unit)*scale


def choose(ideas, held, scale=1., bar=BAR, total=LIMITS['total']):
    """Pick from today's setups, best first. `held` is {symbol: share of the fund}. Every refusal has a reason."""
    held, taken = dict(held), []
    for x in sorted(ideas, key=lambda x: (-x['probability'], x['symbol'], x['strategy'])):
        s, want = x['symbol'], size(x['probability'], x['unit'], scale)
        stocks = sum(v for k, v in held.items() if k in STOCKS)
        room = min(total-sum(held.values()), LIMITS['stocks']-stocks if s in STOCKS else 1.)
        why = ('evidence' if x['probability'] < bar else 'held' if s in held else 'full' if len(held) >= LIMITS['count'] else 'loss_limit' if scale <= 0
               else 'room' if min(want, room) < .02 else None)
        x['refused'] = why
        x.pop('size', None)  # a size from an earlier choice, for another book, must not survive a refusal
        if not why:
            x['size'] = held[s] = min(want, room)
            taken.append(x)
    return taken


# ---------- one setup, step by step ----------

def conditions(key, i, place, k=-1):
    """Entry checks for one strategy on day k, each with the two numbers it compares. `gap` counts normal daily moves still missing."""
    c, v = float(i['close'][k]), float(i['vol'][k])
    get = lambda name: float(i[name][k])
    def row(text, have, need, above, kind='price', gap=0.):
        known = np.isfinite(have) and np.isfinite(need)
        passed = bool(have > need if above else have < need) if known else None
        return {'text': text, 'have': have if known else None, 'need': need if known else None, 'above': above, 'kind': kind, 'passed': passed, 'gap': 0. if passed else abs(gap) if known else None}
    long_run = row('Price above its 200-day average', c, get('a200'), True, gap=(get('a200')/c-1)/v)
    place = float('nan') if place is None else float(place)
    return {
        'trend': [row('20-day average above the 50-day average', get('a20'), get('a50'), True, gap=(get('a50')-get('a20'))/c/v*4), long_run],
        'momentum': [row('Higher than six months ago', get('r126'), 0., True, 'percent', get('r126')/v), row('Higher than one month ago', get('r21'), 0., True, 'percent', get('r21')/v)],
        'breakout': [row('Above its highest close of the last 55 days', c, get('high55'), True, gap=(get('high55')/c-1)/v)],
        'pullback': [row('Two-day strength index below 10', get('rsi2'), 10., False, 'index', (get('rsi2')-10)/25), long_run],
        'reversion': [row('More than two standard deviations below its 20-day average', c, get('low_band'), False, gap=(c/get('low_band')-1)/v)],
        'strength': [row('Among the three strongest of the ten', place, 3.5, False, 'rank', (place-3)/2), row('Higher than six months ago', get('r126'), 0., True, 'percent', get('r126')/v)],
    }[key]


def leaving(key, i, place, k=-1):
    """What would end the trade besides the stop and the time limit."""
    c, get = float(i['close'][k]), lambda name: float(i[name][k])
    place = float('nan') if place is None else float(place)
    have, need, kind = {'trend': (get('a20'), get('a50'), 'price'), 'momentum': (get('r63'), 0., 'percent'), 'breakout': (c, get('low20'), 'price'), 'pullback': (c, get('a5'), 'price'),
                        'reversion': (c, get('a20'), 'price'), 'strength': (place, 5., 'rank')}[key]
    return {'text': STRATEGIES[key]['leave'], 'have': have if np.isfinite(have) else None, 'need': need if np.isfinite(need) else None, 'kind': kind}


def follow(trade, dates, opening, close, leave):
    """Where a trade decided on `trade['day']` stands now, worked out from one price record so later corrections cannot distort it."""
    if trade['day'] not in dates:
        return {'status': 'unknown'}
    t, n, limit = dates.index(trade['day']), len(dates), STRATEGIES[trade['strategy']]['limit']
    if t+1 >= n:
        return {'status': 'ordered'}
    start = float(opening[t+1])
    floor = start*(1-trade['unit'])
    for j in range(t+1, n):
        why = 'stop' if close[j] < floor else 'rule' if leave[j] else 'time' if j-t >= limit else None
        if why:
            out = {'why': why, 'entry': start, 'stop': floor, 'held': j-t, 'noticed': dates[j]}
            if j+1 >= n:
                return {'status': 'leaving', 'price': float(close[-1]), **out}
            return {'status': 'closed', 'closed': dates[j+1], 'exit': float(opening[j+1]), 'r': result(start, float(opening[j+1]), trade['unit']), 'gain': float(opening[j+1])/start-1, **out}
    return {'status': 'open', 'entry': start, 'stop': floor, 'held': n-1-t, 'price': float(close[-1]), 'gain': float(close[-1])/start-1, 'left': limit-(n-1-t)}
