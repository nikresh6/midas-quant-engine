"""Would the intraday rule have worked with MiDAS's real delay? (trial T7)

Only the live server holds the price data, so the replay runs there, about a
month of prices per scheduler visit, outside market hours. The rule, the costs,
the delay, the dates and the pass mark were fixed here before any result.

A mark at 11:00 is judged on bars public by 11:16, stored by the 11:20 visit,
and filled at the open of the first 5-minute bar that starts after that.
"""
from datetime import date, datetime, timedelta, timezone
import logging
import numpy as np
from . import intraday as live, research_log
from .stats import deflated_sharpe, excess_interval, performance

STATE = 'v5:intraday:study:state'
RESULT = 'v5:intraday:study:result'
FIRST, LAST = '2019-01-02', '2026-11-30'
CHUNK_DAYS = 30
VISIT = 20
PASS = .95
FIELDS = ('t', 'o', 'h', 'l', 'c', 'v')
log = logging.getLogger(__name__)


def halves(fives):
    """30-minute bars built from regular-hours 5-minute bars, only when all six exist."""
    out = {}
    for session, bars in fives.items():
        for start in range(570, 960, 30):
            rows = [bars[m] for m in range(start, start+30, 5) if m in bars]
            if len(rows) == 6:
                out.setdefault(session, {})[start] = {'t': rows[0]['t'], 'o': rows[0]['o'], 'h': max(r['h'] for r in rows), 'l': min(r['l'] for r in rows),
                                                      'c': rows[-1]['c'], 'v': sum(r.get('v') or 0 for r in rows)}
    return out


def replay_day(book, days, fives, session, close):
    """One session with the live functions themselves, at the times the live job would have acted."""
    opening = book['equity']
    held = {s: 0. for s in live.SYMBOLS}
    known = {s: {session: fives[s].get(session, {})} for s in live.SYMBOLS}
    if any(not known[s][session] for s in live.SYMBOLS):
        return None
    start = datetime.fromisoformat(session).replace(tzinfo=live.NY)
    for mark in range(600, close-30+1, 30):
        now = start+timedelta(minutes=mark+VISIT)
        live.fill_orders(book, known, session, mark+VISIT-16)
        for s in live.SYMBOLS:
            j = live.judge(days[s], session, mark, s in book['positions'])
            if j and j['action'] in ('enter', 'exit') and not any(o['symbol'] == s for o in book['orders']):
                book['orders'].append({'symbol': s, 'side': 'buy' if j['action'] == 'enter' else 'sell', 'session': session, 'decided_at': now.isoformat(), 'mark': mark, 'why': ''})
    live.fill_orders(book, known, session, 24*60)
    live.settle(book, known, session)
    for t in book['trades']:
        held[t['symbol']] += t['exit_minute']-t['entry_minute']
    book['trades'] = []
    first = 600+VISIT+5
    share = sum(held.values())/len(held)/max(1, close-first)
    # The fair control holds the same average amount from the first possible fill to the close, at the same cost.
    moves = [float(known[s][session][max(known[s][session])]['c'])/float(b['o'])-1 for s in live.SYMBOLS if (b := known[s][session].get(first))]
    control = share*(sum(moves)/len(moves)-2*live.COST) if len(moves) == 2 else 0.
    return {'session': session, 'net': book['equity']/opening-1, 'control': control, 'share': share}


def advance(state, fives, calendar):
    """Pure. Judge every fully loaded session once, keeping 20 sessions of bars as memory."""
    built = {s: halves(fives[s]) for s in live.SYMBOLS}
    days = {s: {**{d: {int(m): b for m, b in bars.items()} for d, bars in state['memory'].get(s, {}).items()}, **built[s]} for s in live.SYMBOLS}
    for row in calendar:
        d = row['date']
        if d <= (state['last'] or ''):
            continue
        close = live.clock_minute(row['close'])
        done = replay_day(state['book'], days, fives, d, close)
        state['last'] = d
        if done is None:
            state['missing'] += 1
            state['book']['orders'] = []
        elif all(len([x for x in days[s] if x < d]) >= live.LOOKBACK for s in live.SYMBOLS):
            for k in ('net', 'control', 'share'):
                state[k].append(round(done[k], 7))
            state['first'] = state['first'] or d
    state['memory'] = {s: {d: days[s][d] for d in sorted(days[s])[-20:]} for s in live.SYMBOLS}
    return state


def judge(state, now):
    net, control = np.array(state['net']), np.array(state['control'])
    trials = research_log.total_trials()
    d = deflated_sharpe(net-control, trials)
    band = excess_interval(net, control)
    checks = [{'label': 'Earned money after costs', 'passed': bool(net.sum() > 0)},
              {'label': 'Beat holding the same amount without timing', 'passed': bool((net-control).sum() > 0)},
              {'label': f'Unlikely to be luck after {trials:,} attempts', 'passed': bool(d and d['probability'] >= PASS)}]
    return {'version': live.VERSION, 'finished_at': now.isoformat(), 'from': state['first'], 'to': state['last'], 'sessions': len(net), 'missing_sessions': state['missing'],
            'strategy': performance(net), 'control': performance(control), 'average_held': float(np.mean(state['share'])), 'versus_control': band,
            'chance_not_luck': d and d['probability'], 'trials': trials, 'checks': checks, 'passed': all(c['passed'] for c in checks),
            'label': 'Historical simulation'}


def initial():
    return {'cursor': FIRST, 'last': None, 'first': None, 'book': live.initial(), 'memory': {}, 'net': [], 'control': [], 'share': [], 'missing': 0}


def progress(store):
    result = store.get_state(RESULT)
    if result:
        return {'done': 1., 'result': result}
    at = (store.get_state(STATE) or {'cursor': FIRST})['cursor']
    whole = (date.fromisoformat(LAST)-date.fromisoformat(FIRST)).days
    return {'done': min(1., (date.fromisoformat(at)-date.fromisoformat(FIRST)).days/whole), 'result': None}


def run_step(store, broker, calendar, now=None):
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(live.NY)
    if 8 <= local.hour < 19 and local.weekday() < 5:
        return {'status': 'waiting_for_close'}
    cursor = (store.state_fields(STATE, 'cursor') or initial())['cursor']
    if cursor > LAST:
        return {'status': 'already_saved'}
    start = date.fromisoformat(cursor)
    end = min(start+timedelta(days=CHUNK_DAYS-1), date.fromisoformat(LAST))
    key = f'v5:intraday:study:{start}:{local:%Y%m%d%H}'
    if not store.claim_job(key):
        return {'status': 'already_running_or_complete'}
    try:
        state = store.get_state(STATE) or initial()
        sessions = broker.get('/v2/calendar', params={'start': start.isoformat(), 'end': end.isoformat()})
        noon = lambda d: datetime(d.year, d.month, d.day, tzinfo=live.NY)
        raw = live.fetch(broker, '5Min', noon(start), noon(end+timedelta(days=1)))
        closes = {r['date']: live.clock_minute(r['close']) for r in sessions}
        fives = {}
        for s, rows in raw.items():
            # Bars after an early close belong to extended hours, so the calendar decides.
            split = live.by_session(rows, 5)
            fives[s] = {d: {m: {k: b.get(k) for k in FIELDS} for m, b in bars.items() if m+5 <= closes[d]} for d, bars in split.items() if d in closes}
        state = advance(state, fives, sorted(sessions, key=lambda r: r['date']))
        state['cursor'] = (end+timedelta(days=1)).isoformat()
        if state['cursor'] > LAST:
            store.state_once(RESULT, judge(state, now))
            state['memory'] = {}
        store.set_state(STATE, state)
        outcome = {'status': 'completed', 'through': end.isoformat(), 'sessions': len(state['net'])}
        store.complete_job(key, 'completed', outcome)
        return outcome
    except Exception as exc:
        store.complete_job(key, 'failed', {'error_type': type(exc).__name__, 'error': str(exc)[:200]})
        log.exception('v5 intraday study failed')
        return {'status': 'failed', 'error_type': type(exc).__name__}
