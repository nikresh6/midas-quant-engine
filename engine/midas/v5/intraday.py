"""Intraday momentum shadow for SPY and QQQ (``intraday-noise-v1``).

Hypothesis (Zarattini, Aziz and Barbon 2024): a move that leaves the range
ordinary for that time of day signals one-sided demand that can persist to the
close. Published figures are gross claims by the authors; here it starts with
no credit at all and a separate $10,000 book.

Built for free infrastructure, and honest about its latency:
- Alpaca's free plan serves consolidated (SIP) bars only once 15 minutes old,
  so a half-hour mark is judged about 16-21 minutes later by the 5-minute tick.
- An order fills at the open of the first 5-minute bar that starts AFTER the
  decision was stored. Long or flat only, always flat at the close.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import logging
from math import isfinite

VERSION = 'intraday-noise-v1'
SYMBOLS = ('SPY', 'QQQ')
LOOKBACK = 14
SHARE = .5
COST = .0002
DELAY = timedelta(minutes=16)
CAPITAL = 10_000.
STATE = 'v5:intraday:state'
RECORD = 'v5:intraday:mark:'
NY = ZoneInfo('America/New_York')
log = logging.getLogger(__name__)


def initial():
    return {'version': VERSION, 'cash': CAPITAL, 'capital': CAPITAL, 'equity': CAPITAL, 'positions': {}, 'orders': [],
            'session': None, 'history': [], 'trades': [], 'marks': [], 'missed': 0}


def when(bar):
    return datetime.fromisoformat(bar['t'].replace('Z', '+00:00')).astimezone(NY)


def by_session(rows, minutes, close_minute=960):
    """{session: {minute_of_bar_start: bar}} for regular hours only."""
    out = {}
    for b in rows:
        t = when(b)
        m = t.hour*60+t.minute
        if 570 <= m and m+minutes <= close_minute and all(isfinite(float(b[k])) and float(b[k]) > 0 for k in 'ohlc'):
            out.setdefault(t.date().isoformat(), {})[m] = b
    return out


def judge(days, session, mark, holding):
    """`mark` is the minute of day at which the last usable bar closed."""
    today = {m: b for m, b in days.get(session, {}).items() if m+30 <= mark}
    prior = sorted(d for d in days if d < session)
    if not today or 570 not in today or max(today)+30 != mark or len(prior) < LOOKBACK:
        return None
    opening, price = float(today[570]['o']), float(today[mark-30]['c'])
    last = days[prior[-1]]
    previous_close = float(last[max(last)]['c'])
    moves = []
    for d in prior[-LOOKBACK:]:
        bar = days[d].get(mark-30)
        if bar and 570 in days[d]:
            moves.append(abs(float(bar['c'])/float(days[d][570]['o'])-1))
    if len(moves) < LOOKBACK-2:
        return None
    noise = sum(moves)/len(moves)
    volume = sum(float(b.get('v') or 0) for b in today.values())
    if volume <= 0:
        return None
    vwap = sum((float(b['h'])+float(b['l'])+float(b['c']))/3*float(b.get('v') or 0) for b in today.values())/volume
    upper = max(opening, previous_close)*(1+noise)
    lower = min(opening, previous_close)*(1-noise)
    stop = max(upper, vwap)
    action = 'exit' if holding and price < stop else 'hold' if holding else 'enter' if price > stop else 'wait'
    return {'price': price, 'open': opening, 'previous_close': previous_close, 'noise': noise, 'upper': upper,
            'lower': lower, 'vwap': vwap, 'action': action,
            'conditions': [{'condition': 'Price above the ordinary range for this time of day', 'left': price, 'operator': '>', 'right': upper, 'passed': price > upper},
                           {'condition': 'Price above the volume-weighted average', 'left': price, 'operator': '>', 'right': vwap, 'passed': price > vwap}]}


def fill_orders(state, fives, session, known_until):
    """Fill from the first fully published 5-minute bar after each decision."""
    waiting = []
    for o in state['orders']:
        decided = datetime.fromisoformat(o['decided_at']).astimezone(NY)
        minute = decided.hour*60+decided.minute+1
        bars = fives.get(o['symbol'], {}).get(o['session'], {})
        start = next((m for m in sorted(bars) if m >= minute), None)
        if start is None or (o['session'] == session and start+5 > known_until):
            if o['session'] == session:
                waiting.append(o)
            continue
        execute(state, o['symbol'], o['side'], float(bars[start]['o']), o['session'], start, o.get('why'))
    state['orders'] = waiting


def execute(state, symbol, side, price, session, minute, why):
    if side == 'buy' and symbol not in state['positions']:
        dollars = min(state['equity']*SHARE, state['cash']/(1+COST))
        if dollars < 1:
            return
        state['cash'] -= dollars*(1+COST)
        state['positions'][symbol] = {'shares': dollars/price, 'entry': price, 'session': session, 'minute': minute, 'cost': dollars*COST}
    elif side == 'sell' and symbol in state['positions']:
        p = state['positions'].pop(symbol)
        dollars = p['shares']*price
        state['cash'] += dollars*(1-COST)
        paid = p['shares']*p['entry']
        state['trades'].append({'symbol': symbol, 'session': session, 'entry': p['entry'], 'exit': price,
                                'entry_minute': p['minute'], 'exit_minute': minute, 'why': why,
                                'net_return': (dollars*(1-COST))/(paid*(1+COST))-1, 'profit': dollars*(1-COST)-paid*(1+COST)})
        state['trades'] = state['trades'][-400:]


def settle(state, fives, session):
    """Flatten at the official session close, once every bar of it is public."""
    state['orders'] = [o for o in state['orders'] if o['session'] != session]
    for symbol in list(state['positions']):
        bars = fives.get(symbol, {}).get(session, {})
        if not bars:
            raise ValueError('closing bars unavailable')
        execute(state, symbol, 'sell', float(bars[max(bars)]['c']), session, max(bars)+5, 'Flat at the close')
    state['equity'] = state['cash']
    state['history'].append({'session': session, 'equity': state['equity']})
    state['history'] = state['history'][-1500:]


def fetch(broker, timeframe, start, end):
    rows, token = {s: [] for s in SYMBOLS}, None
    for _ in range(6):
        params = {'symbols': ','.join(SYMBOLS), 'timeframe': timeframe, 'start': start.isoformat(), 'end': end.isoformat(),
                  'adjustment': 'split', 'feed': 'sip', 'limit': 10000, 'sort': 'asc'}
        if token:
            params['page_token'] = token
        page = broker.get('/v2/stocks/bars', data=True, params=params)
        for s, bars in (page.get('bars') or {}).items():
            if s in rows:
                rows[s].extend(bars)
        token = page.get('next_page_token')
        if not token:
            return rows
    raise ValueError('intraday pages exhausted')


def clock_minute(text):
    h, m = map(int, text[:5].split(':'))
    return h*60+m


def run_step(store, broker, calendar, now=None):
    now = now or datetime.now(timezone.utc)
    local = now.astimezone(NY)
    session = local.date().isoformat()
    row = next((r for r in calendar if r['date'] == session), None)
    if not row:
        return {'status': 'not_session'}
    close = clock_minute(row['close'])
    usable = now-DELAY
    u = usable.astimezone(NY)
    known = u.hour*60+u.minute if u.date() == local.date() else 0
    mark = min(known//30*30, close)
    if mark < 600:
        return {'status': 'before_first_mark'}
    final = known >= close
    if final:
        mark = close
    elif mark > close-30:
        return {'status': 'waiting_for_close'}
    key = f'v5:intraday:{session}:{mark}'
    if not store.claim_job(key):
        # Between marks only an outstanding order justifies another request.
        state = store.get_state(STATE) or initial()
        if not state['orders'] or final:
            return {'status': 'already_running_or_complete'}
        key = f'v5:intraday:{session}:fill:{known//5*5}'
        if not store.claim_job(key):
            return {'status': 'already_running_or_complete'}
        mark = None
    try:
        state = store.get_state(STATE) or initial()
        fives_raw = fetch(broker, '5Min', now-timedelta(days=5), usable)
        fives = {s: by_session(b, 5, close) for s, b in fives_raw.items()}
        if state['session'] and state['session'] < session and (state['positions'] or state['orders']):
            fill_orders(state, fives, state['session'], 24*60)
            settle(state, fives, state['session'])
            state['missed'] += 1
        fill_orders(state, fives, session, known)
        record = None
        if final:
            settle(state, fives, session)
        elif mark is not None:
            halves = {s: by_session(b, 30, close) for s, b in fetch(broker, '30Min', now-timedelta(days=30), usable).items()}
            record = {'session': session, 'minute': mark, 'decided_at': now.isoformat(), 'judgements': {}}
            for s in SYMBOLS:
                busy = any(o['symbol'] == s for o in state['orders'])
                j = judge(halves[s], session, mark, s in state['positions'])
                record['judgements'][s] = j or {'action': 'no_data'}
                if j and not busy and j['action'] in ('enter', 'exit'):
                    side = 'buy' if j['action'] == 'enter' else 'sell'
                    why = 'Left the ordinary range upward' if side == 'buy' else 'Fell back inside its trailing stop'
                    state['orders'].append({'symbol': s, 'side': side, 'session': session, 'decided_at': now.isoformat(), 'mark': mark, 'why': why})
            state['marks'] = ([m for m in state['marks'] if m['session'] == session]+[record])[-14:]
        state['session'] = session
        state['updated_at'] = now.isoformat()
        if record:
            store.state_once(f'{RECORD}{session}:{mark}', record)
        store.set_state(STATE, state)
        outcome = {'status': 'completed', 'mark': mark, 'final': final, 'orders': len(state['orders'])}
        store.complete_job(key, 'completed', outcome)
        return outcome
    except Exception as exc:
        store.complete_job(key, 'failed', {'error_type': type(exc).__name__, 'error': str(exc)[:200]})
        log.exception('v5 intraday step failed')
        return {'status': 'failed', 'error_type': type(exc).__name__}
