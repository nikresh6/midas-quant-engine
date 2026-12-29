"""The Adaptive Quant fund: the live side of ``quant``.

Once a day, after the close, it reads each ETF's regime, checks six strategies
on ten ETFs, and buys the setups whose past results justify it. Every setup is
followed to its end whether it was bought or not, so refusals teach as much as
purchases. A second book takes every setup without choosing. If choosing does
not beat that book, choosing is worth nothing.

Fifty years of past trades ship with the code and are never recomputed here.
Nothing here can reach a broker. Fills are simulated at the next official open.
"""
from copy import deepcopy
from datetime import date, datetime, timezone
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import gzip
import json
import logging
import numpy as np
from . import ledger as book, quant as q, sleeve
from .etf_runtime import NY, clean, last_session, lease, next_open_deadline
from .feed import publish

STATE = 'v5:quant:state'
JOURNAL = 'v5:quant:session:'
CHART = 'v5:quant:chart:'
SIMILAR = 'v5:quant:similar:'
FUND, EVERY, SPY = 'adaptive-quant', 'every-setup', 'spy-hold'
CHART_SESSIONS = 520
CLOSED, LIVE = 250, 1500
MATCHES, APART, BEFORE, AFTER = 8, 63, 126, 63
MONTH = 21
LATE_HOUR = 20
HERE = Path(__file__).parent
WHY_CLOSED = {'stop': 'Sold because it fell to its stop.', 'rule': 'Sold because its exit rule was met.', 'time': 'Sold because its time was up.',
              'late': 'Sold late. Its exit was due on a day MiDAS missed.'}
REFUSED = {'evidence': 'Its past results do not cover the cost of trading.', 'held': 'The fund already holds this ETF.', 'full': 'The fund already holds six positions.',
           'loss_limit': 'The fund is at its loss limit and is not buying.', 'room': 'Not enough room left under the fund\'s limits.'}
log = logging.getLogger(__name__)


# ---------- the frozen past ----------

@lru_cache(maxsize=1)
def history():
    """The 50-year summary. Small, so it stays in memory."""
    return json.loads(gzip.decompress((HERE/'quant_history.json.gz').read_bytes()))


def library():
    """The past trades and prices. Loaded for the daily job only, then released."""
    return np.load(HERE/'quant_history.npz')


def day_text(n):
    return date.fromordinal(int(n)).isoformat()


def initial():
    return {'version': q.VERSION, 'last_session': None, 'created_at': None, 'ledgers': {k: book.empty(k) for k in (FUND, EVERY, SPY)}, 'open': {}, 'taken': {}, 'shadows': {}, 'closed': [],
            'decisions': [], 'live': {'record': {k: q.empty_record() for k in q.KEYS}, 'scores': {k: 0. for k in q.VIEWS}, 'rows': [], 'trades': 0}, 'months': {}, 'high': book.CAPITAL, 'sameday': None,
            'regimes': {}, 'marks': {}, 'check': {'n': 0, 'usual': [0., 0.], 'trend': [0., 0.], 'mood': [0., 0.], 'regime': [0., 0.]}, 'learning': [], 'gaps': []}


# ---------- today's prices ----------

class Market:
    def __init__(self, symbol, rows):
        self.symbol, self.dates = symbol, [r['t'][:10] for r in rows]
        self.open, self.high, self.low, self.close = (np.array([float(r[k]) for r in rows]) for k in 'ohlc')
        self.volume = [r.get('v') for r in rows]
        self.i = q.indicators(self.close)
        self.x, self.g = q.features(self.i), q.regime_code(self.i)
        self.place = np.full(len(rows), np.nan)


def markets(data):
    out = {s: Market(s, rows) for s, rows in data.items()}
    days = out['SPY'].dates
    where, table = {d: k for k, d in enumerate(days)}, {}
    for s, m in out.items():
        pairs = [(where[d], n) for n, d in enumerate(m.dates) if d in where]
        a, b = (np.array(v) for v in zip(*pairs))
        table[s] = {f: np.full(len(days), np.nan) for f in ('r126', 'slow')}
        for f in table[s]:
            table[s][f][a] = m.i[f][b]
        m.pairs = a, b
    for s, ranks in q.strengths(table).items():
        a, b = out[s].pairs
        out[s].place[b] = ranks[a]
    for m in out.values():
        m.rules = q.rules(m.i, m.place)
    return out


def load(broker, store, now, session):
    """All ten ETFs. In the evening it waits for a slow price; later it goes on without that ETF, which then cannot trade."""
    from ..history import daily_history
    data, missing = {}, {}
    for s in q.UNIVERSE:
        try:
            data.update(daily_history(broker, store, (s,), now, required_session=session))
        except Exception as exc:
            missing[s] = type(exc).__name__
    local = now.astimezone(NY)
    late = local.date().isoformat() > session or local.hour >= LATE_HOUR
    if 'SPY' not in data or missing and (not late or len(missing) > 3):
        raise ValueError('prices missing for '+', '.join(missing))
    return data, sorted(missing)


# ---------- judging and learning ----------

class Memory:
    """Past trades plus everything learned live, ready to be asked about one setup."""
    def __init__(self, state, lib, past):
        live = state['live']
        # The shipped record is already discounted by PAST.
        self.record = {k: q.merged(r, live['record'][k]) for k, r in past['record'].items()}
        self.voice = q.voices({k: v*q.PAST+live['scores'][k] for k, v in past['views']['scores'].items()})
        strategy, x, w, r = lib['strategy'], lib['x'].astype(float), lib['weight']*q.PAST, lib['r'].astype(float)
        self.rows = {}
        for n, k in enumerate(q.KEYS):
            mine = strategy == n
            new = [v for v in live['rows'] if v['strategy'] == k]
            self.rows[k] = (np.vstack([x[mine], *[np.array([v['x']]) for v in new]]), np.r_[w[mine], [v['weight'] for v in new]], np.r_[r[mine], [v['r'] for v in new]])

    def judge(self, key, symbol, regime, x):
        opinions = q.judge(self.record[key], regime, q.KIND[symbol], q.nearby(x, *self.rows[key]))
        edge, doubt, probability = q.blend(opinions, self.voice)
        return {'edge': edge, 'doubt': doubt, 'probability': probability, 'opinions': {k: list(v) for k, v in opinions.items()}}

    def comparable(self, key, x):
        """What this strategy's trades in the most similar conditions did, in plain counts."""
        rows, w, r = self.rows[key]
        near = np.argsort(((rows-x)**2).mean(axis=1))[:q.NEAR]
        return {'trades': len(near), 'wins': float((r[near] > 0).mean()), 'average': float(np.average(np.clip(r[near], -3, 3), weights=w[near]))}


def learn(state, trade, found):
    """One finished setup. Each opinion is scored on what it expected before the result is added."""
    live, r = state['live'], found['r']
    for k, s in q.score({k: tuple(v) for k, v in trade['opinions'].items()}, r, trade['weight']).items():
        live['scores'][k] += s
    q.learn(live['record'][trade['strategy']], trade['regime'], q.KIND[trade['symbol']], r, trade['weight'])
    live['rows'] = [*live['rows'], {'strategy': trade['strategy'], 'x': trade['x'], 'weight': trade['weight'], 'r': r}][-LIVE:]
    live['trades'] += 1


def check_regimes(state, m, session, past):
    """A month after each regime call: did it say more about what followed than the plain average? Sorted three ways."""
    marks = state['marks'].setdefault(m.symbol, [])
    table, usual, out = past['regimes']['table'], past['regimes']['usual'], state['check']
    due = [v for v in marks if v[0] in m.dates and len(m.dates)-1-m.dates.index(v[0]) >= MONTH]
    names = list(q.REGIMES)
    for day, code in due:
        t = m.dates.index(day)
        y = q.month_after(m.close[t:t+MONTH+1], float(m.i['slow'][t]))
        out['n'] += 1
        for way, same in (('usual', lambda g: True), ('trend', lambda g: g//2 == code//2), ('mood', lambda g: g % 2 == code % 2), ('regime', lambda g: g == code)):
            cells = [table[names[g]] for g in range(6) if same(g)]
            months = sum(c['months'] for c in cells)
            for k in (0, 1):
                expected = usual[k] if way == 'usual' else sum(c['months']*c['expected'][k] for c in cells)/months
                out[way][k] += (y[k]-expected)**2
    state['marks'][m.symbol] = [*(v for v in marks if v not in due), [session, int(m.g[-1])]][-MONTH*2:]


# ---------- one session ----------

def loss_scale(state, equity):
    """Half size after a 12% fall, no purchases after 20%. The high fades slowly, so a bad spell cannot close the fund for good."""
    fall = equity/max(state['high'], equity)-1
    state['high'] = max(equity, state['high']*(1-.0008) if fall < 0 else equity)
    return fall, 0. if fall <= q.LIMITS['pause'] else .5 if fall <= q.LIMITS['halve'] else 1.


def board(ms, memory):
    """Every strategy on every ETF, as it stands at this close."""
    out = {}
    for s, m in ms.items():
        x, regime = m.x[-1], int(m.g[-1])
        for k in q.KEYS:
            place = None if np.isnan(m.place[-1]) else float(m.place[-1])
            rows = q.conditions(k, m.i, place)
            missing = [r for r in rows if r['passed'] is not True]
            gap = None if any(r['gap'] is None for r in missing) else sum(r['gap'] for r in missing)
            triggered = bool(m.rules[k][0][-1])
            out[f'{k}:{s}'] = {'strategy': k, 'symbol': s, **memory.judge(k, s, regime, x), 'conditions': rows, 'leave': q.leaving(k, m.i, place), 'unit': q.STOP*float(m.i['vol'][-1]),
                               # All conditions hold but it did not start today: these rules only buy at the start of a move.
                               'stage': 'setup' if triggered else 'under_way' if not missing else 'close' if gap is not None and gap <= 1 else 'quiet', 'gap': gap}
    return out


def reason(cell, regime):
    info = q.STRATEGIES[cell['strategy']]
    return {'title': f"{info['label']}: {info['enter']}", 'strategy': cell['strategy'], 'regime': regime, 'probability': cell['probability'], 'edge': cell['edge']}


def step(state, data, missing, now, calendar, lib, past, earned):
    """Pure transition: (new state, journal, markets, memory, events)."""
    state, stamp, ms = deepcopy(state), now.isoformat(), markets(data)
    session, sessions, previous = ms['SPY'].dates[-1], ms['SPY'].dates, state['last_session']
    prospective = next_open_deadline(calendar, session, now)
    skipped = [d for d in sessions if previous and previous < d < session]
    if skipped:
        state['gaps'] = [*state['gaps'], {'sessions': skipped, 'noted_at': stamp, 'effect': 'Holdings kept earning observed returns. Setups that began on these days were not recorded or invented.'}][-50:]
    bars = {s: {d: {'open': float(a), 'close': float(b)} for d, a, b in zip(m.dates, m.open, m.close)} for s, m in ms.items()}
    before = {f['id'] for f in state['ledgers'][FUND]['fills']}
    for k in state['ledgers']:
        state['ledgers'][k] = book.advance(state['ledgers'][k], sessions, bars, stamp)
    ledger, every = state['ledgers'][FUND], state['ledgers'][EVERY]
    side = state['sameday'] or sleeve.begin(session)
    same_day = sleeve.settle(ledger, side, earned, session)
    fills = [f for f in ledger['fills'] if f['id'] not in before]
    for f in fills:
        if f['side'] == 'buy' and f['symbol'] in state['open']:
            state['open'][f['symbol']].update(entry_session=f['session'], entry_price=f['price'], bought=f['dollars'])

    # Finish what has ended and learn from it, bought or not.
    finished = []
    for name, t in list(state['shadows'].items()):
        m = ms.get(t['symbol'])
        if m is None:
            continue
        t['now'] = q.follow(t, m.dates, m.open, m.close, m.rules[t['strategy']][1])
        if t['now']['status'] == 'closed':
            finished.append(state['shadows'].pop(name))
    for t in sorted(finished, key=lambda t: (t['now']['closed'], t['id'])):
        learn(state, t, t['now'])
        sold = next((f for f in fills if f['side'] == 'sell' and f['symbol'] == t['symbol']), None) if t.get('size') else None
        state['closed'].append({**{k: t[k] for k in ('id', 'symbol', 'strategy', 'day', 'regime', 'probability', 'edge', 'refused')}, 'size': t.get('size'), **{k: v for k, v in t['now'].items() if k != 'status'},
                                'realized': sold['realized'] if sold else None})
    state['closed'] = state['closed'][-CLOSED:]
    for held, l in ((state['open'], ledger), (state['taken'], every)):
        for s in [s for s in held if s not in l['holdings']]:
            del held[s]

    memory = Memory(state, lib, past)
    cells = board(ms, memory)
    for s, m in ms.items():
        check_regimes(state, m, session, past)
    old, state['regimes'] = state['regimes'], {**state['regimes'], **{s: list(q.REGIMES)[int(m.g[-1])] for s, m in ms.items()}}
    fall, scale = loss_scale(state, ledger['equity'])
    state['sameday'] = side

    ideas = []
    if prospective:
        month, new = session[:7], [c for name, c in cells.items() if c['stage'] == 'setup' and name not in state['shadows']]
        state['months'] = {k: v for k, v in state['months'].items() if k.endswith(month)}
        for k in q.KEYS:
            mine, name = [c for c in new if c['strategy'] == k], f'{k}:{month}'
            for c in mine:
                m = ms[c['symbol']]
                ideas.append({'id': f"{session}:{c['symbol']}:{k}", 'symbol': c['symbol'], 'strategy': k, 'day': session, 'unit': c['unit'], 'regime': int(m.g[-1]), 'x': clean(list(m.x[-1]), 4),
                              'weight': q.shared_weight(state['months'].get(name, 0), len(mine)), **{f: clean(c[f]) for f in ('edge', 'doubt', 'probability', 'opinions')}})
            state['months'][name] = state['months'].get(name, 0)+len(mine)
        q.choose(ideas, book.weights(ledger), scale, total=q.LIMITS['total']-side['share'])
        blind = [{**x, 'probability': .8+int(sha256(x['id'].encode()).hexdigest()[:8], 16)*1e-16} for x in ideas]
        q.choose(blind, book.weights(every))
        for held, l, found in ((state['open'], ledger, ideas), (state['taken'], every, blind)):
            targets, why = {}, {}
            for s, item in held.items():
                t = state['shadows'].get(item['cell'])
                over = 'late' if not t or t['id'] != item['id'] else t['now']['why'] if t['now']['status'] == 'leaving' else None
                if over:
                    targets[s], why[s] = 0., {'title': WHY_CLOSED[over], 'rule': over, 'strategy': item['strategy'], 'id': item['id']}
            for x in found:
                if x.get('size'):
                    cell = f"{x['strategy']}:{x['symbol']}"
                    targets[x['symbol']], why[x['symbol']] = x['size'], {**reason(x, state['regimes'][x['symbol']]), 'id': x['id']}
                    held[x['symbol']] = {'cell': cell, 'id': x['id'], 'strategy': x['strategy'], 'decided': session, 'size': x['size'], 'unit': x['unit'], 'probability': x['probability']}
            book.plan(l, session, targets, stamp, why, band=.0025)
        for x in ideas:
            state['shadows'][f"{x['strategy']}:{x['symbol']}"] = {**x, 'now': {'status': 'ordered'}}
        if not state['ledgers'][SPY]['holdings'] and not state['ledgers'][SPY]['pending']:
            book.plan(state['ledgers'][SPY], session, {'SPY': .999}, stamp, {'SPY': {'title': 'Bought once and held'}})
    for name, c in cells.items():
        t = state['shadows'].get(name)
        if t:
            c['stage'], c['trade'] = ('trade' if (state['open'].get(c['symbol']) or {}).get('id') == t['id'] else 'followed'), {'id': t['id'], 'day': t['day'], 'refused': t.get('refused'), 'size': t.get('size'), **t['now']}
    decisions = [{'id': x['id'], 'symbol': x['symbol'], 'strategy': x['strategy'], 'session': session, 'regime': x['regime'], 'probability': x['probability'], 'edge': x['edge'], 'refused': x['refused'],
                  'size': x.get('size')} for x in ideas]
    state['decisions'] = [*decisions, *state['decisions']][:80]
    live = state['live']
    if finished:
        state['learning'] = [*state['learning'], {'session': session, 'trades': live['trades'], 'voice': clean(memory.voice, 4), 'scores': clean(live['scores'], 4)}][-260:]
    state.update(last_session=session, updated_at=stamp, created_at=state['created_at'] or stamp, since=state.get('since') or session, voice=clean(memory.voice, 4), fall=fall, scale=scale, missing=missing)
    journal = clean({'session': session, 'recorded_at': stamp, 'version': q.VERSION, 'prospective': prospective, 'missing': missing, 'skipped': skipped, 'cells': cells, 'decisions': decisions,
                     'regimes': state['regimes'], 'features': {s: list(m.x[-1]) for s, m in ms.items()}, 'places': {s: m.place[-1] for s, m in ms.items()}, 'equity': {k: l['equity'] for k, l in state['ledgers'].items()},
                     'weights': book.weights(ledger), 'pending': ledger['pending'], 'fills': fills, 'finished': [t['id'] for t in finished], 'same_day_profit': same_day, 'sameday': side, 'scale': scale}, 6)
    events = [{'kind': 'fill', 'fund': 'adaptive', 'symbol': f['symbol'], 'title': f"Adaptive Quant {'bought' if f['side'] == 'buy' else 'sold'} ${f['dollars']:,.0f} of {f['symbol']}", 'detail': (f['reason'] or {}).get('title')} for f in fills]
    events += [{'kind': 'regime', 'fund': 'adaptive', 'symbol': s, 'title': f"{s} moved from {q.REGIMES[old[s]]['label'].lower()} to {q.REGIMES[g]['label'].lower()}"} for s, g in state['regimes'].items() if old.get(s, g) != g]
    return clean(state, 8), journal, ms, memory, events


# ---------- pictures for the page ----------

def chart(m):
    n = min(CHART_SESSIONS, len(m.dates)-q.WARMUP)
    cut = slice(-n, None)
    column = lambda v, digits=4: clean(list(v[cut]), digits)
    return {'symbol': m.symbol, 'asof': m.dates[-1], 'dates': m.dates[cut], **{k: column(getattr(m, k)) for k in ('open', 'high', 'low', 'close')}, 'volume': m.volume[cut],
            'lines': {k: column(m.i[k]) for k in ('a5', 'a20', 'a50', 'a200', 'low_band', 'high55', 'low20')}, 'rsi2': column(m.i['rsi2'], 1),
            **{k: column(m.i[k]) for k in ('r21', 'r63', 'r126')}, 'place': column(m.place, 0), 'regime': [int(v) for v in m.g[cut]],
            'adjustment': 'Prices are adjusted for dividends and splits, so older levels differ from quotes at the time.'}


def similar(m, lib, memory, past):
    """The most alike past moments of this market, what followed, and how each strategy did in comparable conditions.

    Days from the last year are left out: they overlap with today and would only repeat it.
    """
    s = m.symbol
    days, close, x, layer = lib[s+'_day'], lib[s+'_close'].astype(float), lib[s+'_x'].astype(float), lib[s+'_layer']
    built, limit = int(days[-1]), date.fromisoformat(m.dates[-1]).toordinal()-365
    ordinal = np.array([date.fromisoformat(d).toordinal() for d in m.dates])
    joined = [(days, close, x, layer, q.WARMUP)]
    if limit > built:
        joined.append((ordinal, m.close, np.nan_to_num(m.x), np.zeros(len(ordinal)), int(np.searchsorted(ordinal, built))+1))
    found = []
    for part, (d, c, f, l, first) in enumerate(joined):
        last = min(int(np.searchsorted(d, limit, 'right')), len(d)-AFTER)
        distance = np.sqrt(((f[first:last]-m.x[-1])**2).mean(axis=1)) if last > first else ()
        found += [(float(v), part, first+n) for n, v in enumerate(distance)]
    out, kept = [], []
    for distance, part, k in sorted(found):
        d, c, f, l, _ = joined[part]
        if any(abs(int(d[k])-o) < APART*1.45 for o in kept):
            continue
        kept.append(int(d[k]))
        a = max(0, k-BEFORE)
        out.append({'date': day_text(d[k]), 'distance': distance, 'layer': int(l[k]), 'features': clean(list(f[k]), 2), 'regime': int(lib[s+'_g'][k]) if part == 0 else int(m.g[k]), 'before': k-a,
                    'dates': [day_text(v) for v in d[a:k+AFTER+1]], 'path': clean(list(c[a:k+AFTER+1]/c[k]), 4), 'after': {str(h): float(c[k+h]/c[k]-1) for h in (MONTH, AFTER)}})
        if len(out) == MATCHES:
            break
    usual = {}
    for h in (MONTH, AFTER):
        r = close[q.WARMUP+h:]/close[q.WARMUP:-h]-1
        usual[str(h)] = {'rose': float((r > 0).mean()), 'low': float(np.quantile(r, .1)), 'middle': float(np.median(r)), 'high': float(np.quantile(r, .9))}
    n = min(BEFORE, len(m.close)-1)
    return clean({'symbol': s, 'asof': m.dates[-1], 'now': {'features': clean(list(m.x[-1]), 2), 'regime': int(m.g[-1]), 'dates': m.dates[-n-1:], 'path': list(m.close[-n-1:]/m.close[-1])}, 'matches': out, 'usual': usual,
                  'searched': len(found), 'from': day_text(days[q.WARMUP]), 'series': past['series'][s], 'strategies': {k: memory.comparable(k, m.x[-1]) for k in q.KEYS}}, 4)


# ---------- the job ----------

def run_step(store, broker, calendar, now=None, data=None):
    now = now or datetime.now(timezone.utc)
    from ..market_freshness import completed_session
    expected = completed_session(calendar, now)
    if not expected:
        return {'status': 'calendar_unavailable'}
    if (last_session(store, STATE) or '') >= expected:
        return {'status': 'already_saved'}
    state = store.get_state(STATE)
    if state is None:
        store.state_once(STATE, initial())
        state = store.get_state(STATE)
    if state['last_session'] and state['last_session'] >= expected:
        return {'status': 'already_saved'}
    # The first close is the starting line, so it must be one that can still be acted on.
    if not state['last_session'] and not next_open_deadline(calendar, expected, now):
        return {'status': 'waiting_for_close'}
    key = lease('v5:quant:'+expected, now)
    if not store.claim_job(key):
        return {'status': 'already_running_or_complete'}
    try:
        data, missing = (data, []) if data else load(broker, store, now, expected)
        past = history()
        with library() as lib:
            fresh, journal, ms, memory, events = step(state, data, missing, now, calendar, lib, past, sleeve.returns(store))
            fresh['sameday'] = clean(sleeve.decide(store, fresh['sameday'], expected), 6)
            if fresh['last_session'] != expected:
                raise ValueError('price history does not reach the expected session')
            if not store.commit_v5(STATE, state['last_session'], fresh, JOURNAL+expected, journal):
                store.complete_job(key, 'completed', {'status': 'already_saved'})
                return {'status': 'already_saved'}
            for s, m in ms.items():
                store.set_state(CHART+s, chart(m))
                store.set_state(SIMILAR+s, similar(m, lib, memory, past))
        publish(store, expected, now, events)
        outcome = {'status': 'completed', 'session': expected, 'setups': len(journal['decisions']), 'planned': len((journal['pending'] or {}).get('targets', {})), 'missing': missing}
        store.complete_job(key, 'completed', outcome)
        return outcome
    except Exception as exc:
        store.complete_job(key, 'failed', {'error_type': type(exc).__name__, 'error': str(exc)[:200]})
        log.exception('v5 adaptive quant step failed')
        return {'status': 'failed', 'error_type': type(exc).__name__}
