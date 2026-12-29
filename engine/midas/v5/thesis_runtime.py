"""Reads committed v2 alternative journals; owns its own theses, beliefs and book.

No source is fetched twice. The existing fund commits an immutable session
journal first; this step turns each journal into theses and learns from the
outcomes that journal resolved. Missed sessions are replayed for learning only.
"""
from datetime import datetime, timedelta, timezone
import logging
import re
import numpy as np
from ..alternative_history import price_context
from ..forward_evidence import HORIZONS, outcome
from . import announced, ledger as book, ownership, relations, thesis as model
from .etf_runtime import bar_maps, clean, last_session, lease, next_open_deadline
from .feed import publish

STATE = 'v5:thesis:state:v7'
BEFORE = 'v5:thesis:state:v6'
JOURNAL = 'v5:thesis:session:v7:'
RECORD = 'v5:thesis:item:'
CHART = 'v5:thesis:chart:'
SOURCE_JOURNAL = 'simulation:session:v2:alternative:'
BOOK = 'thesis-v7'
BENCHMARK = 'spy-hold-v5'
KEEP = 160
MAX_OWNERSHIP_SYMBOLS = 75
EXPIRE_DAYS = 150
MAX_PENDING = 3000
MAX_REPLAY = 12
log = logging.getLogger(__name__)


def initial():
    return {'version': model.VERSION, 'last_session': None, 'created_at': None, 'beliefs': model.initial_beliefs(),
            'ledgers': {BOOK: book.empty(BOOK), BENCHMARK: book.empty(BENCHMARK)}, 'open': {}, 'recent': [],
            'pending_outcomes': {}, 'tallies': {}, 'learning': [], 'gaps': [], 'ownership_days': [], 'announced': [], 'expired': 0,
            'companies': {}, 'tiers': {}, 'discoveries': [], 'main': {}, 'main_closed': []}


def current(store):
    """For reading only: the live state or, until this model's first close, what it will carry over. None if there is neither."""
    state = store.get_state(STATE) or begin(store)
    return state if state['last_session'] else None


CARRIED = ('last_session', 'beliefs', 'pending_outcomes', 'tallies', 'learning', 'gaps', 'ownership_days', 'expired', 'companies', 'tiers', 'discoveries', 'main', 'main_closed', 'recent')


def begin(store):
    """What v6 learned carries over. Its own book does not: v7 has different rules, so it starts at $10,000 again.

    The v6 record stays where it is, unchanged. Its open book is not continued.
    """
    old, fresh = store.get_state(BEFORE), initial()
    if old and old.get('last_session'):
        fresh.update({k: old[k] for k in CARRIED if k in old}, updated_at=old.get('updated_at'))
        fresh['carried'] = {'from': old['version'], 'session': old['last_session'], 'since': old['created_at'], 'book': {k: old['ledgers']['thesis-v6'][k] for k in ('equity', 'capital')} if 'thesis-v6' in old['ledgers'] else None}
        for c in fresh['recent']:
            # An order in the old book is not one in the new book.
            if c['status'] in ('ordered', 'open', 'candidate'):
                c['status'] = 'watching'
    return fresh


def compact(t):
    a = t['assessment']
    return {'source': t['source'], 'symbol': t['symbol'], 'session': t['session'], 'verdict': t['verdict'], 'columns': clean(a['columns'], 4),
            'noise_bp': a['noise_bp'], 'large': a['large'], 'track': a['track'], 'gates': [{'key': g['key'], 'passed': False} for g in a['gates'] if not g['passed']], 'edge_bp': a['edge_bp']}


def card(t):
    a = t['assessment']
    return {k: t[k] for k in ('id', 'symbol', 'source', 'title', 'session', 'verdict', 'why_not', 'historical')} | {
        'edge_bp': a['edge_bp'], 'uncertainty_bp': a['uncertainty_bp'], 'probability': a['probability'], 'size': a['size'],
        'story': t['story'], 'partners': sorted({x['source'] for x in t['links'] if x['kind'] == 'separate'}), 'held_back_bp': a['held_back_bp'], 'track': a['track'] if t['verdict'] == 'candidate' else None, 'large': a['large'],
        'outcomes': {}, 'status': 'watching' if t['verdict'] != 'candidate' else 'candidate'}


def remember(state, signals, session):
    """Recent events by company, so later ones can be compared with them."""
    for s in signals:
        if s.get('source') in model.FACTORS and s.get('signal_id') and s.get('symbol'):
            rows = state['companies'].setdefault(s['symbol'], [])
            record = clean(model.event_record(s, session))
            if record['id'] not in {x['id'] for x in rows}:
                rows.append(record)
    oldest = (datetime.fromisoformat(session)-timedelta(days=relations.WINDOW_DAYS+5)).date().isoformat()
    kept = {k: [x for x in v if max(x['public'], x['session']) >= oldest][-20:] for k, v in state['companies'].items()}
    state['companies'] = {k: v for k, v in kept.items() if v}


def turbulence(spy, session):
    """Where today's 20-session swing size ranks within the past year. None when history is short."""
    closes = [spy[d]['close'] for d in sorted(spy) if d <= session][-273:]
    if len(closes) < 126:
        return None
    moves = np.diff(np.log(closes))
    spread = np.array([moves[i-20:i].std() for i in range(20, len(moves)+1)])
    return float((spread < spread[-1]).mean())


def note_discoveries(state, view, session):
    """Record every change of status, in both directions. A withdrawn finding is news too."""
    events = []
    for key, row in view['table'].items():
        old, new = state['tiers'].get(key, 'unproven'), row['tier']
        if old == new:
            continue
        if new == 'unproven':
            state['tiers'].pop(key, None)
        else:
            state['tiers'][key] = new
        state['discoveries'].append({'session': session, 'key': key, 'label': row['label'], 'from': old, 'to': new,
                                     'effect_bp': row['effect_bp'], 'sd_bp': row['sd_bp'], 'cases': row['forward']['cases']})
        if 'supported' in (old, new):
            events.append({'kind': 'discovery', 'title': ('Now supported: ' if new == 'supported' else 'No longer supported: ')+row['label'],
                           'detail': f"{row['effect_bp']:+.0f} bp, from {row['forward']['cases']} live cases", 'ref': key})
    state['discoveries'] = state['discoveries'][-120:]
    return events


def absorb(state, journal, now, historical, spy=None):
    """Learn from newly resolved outcomes, then judge the session's new events."""
    session = journal['session']
    learned = []
    cards = {c['id']: c for c in state['recent']}
    for r in (journal.get('forward_evidence_delta') or {}).get('resolved', []):
        # Source journals carry the raw event id; saved theses are keyed by its public form.
        key = model.public_id(r.get('event_id'))
        saved = state['pending_outcomes'].get(key)
        if not saved or type(r.get('excess_return')) not in (int, float):
            continue
        saved['resolved'][str(r['horizon'])] = r['excess_return']
        state['tallies'] = model.score(state['tallies'], saved, r)
        if key in cards:
            cards[key]['outcomes'][str(r['horizon'])] = r['excess_return']
        if r['horizon'] == model.HORIZON:
            learned.append({'source': saved['source'], 'symbol': saved['symbol'], 'decision_session': saved['session'], 'columns': saved['columns'],
                            'noise_bp': saved['noise_bp'], 'excess_return': r['excess_return']})
        if '60' in saved['resolved']:
            state['pending_outcomes'].pop(key, None)
    notes = []
    if learned:
        model.learn(state['beliefs'], learned)
    view = model.prepare(state['beliefs'])
    if learned:
        notes = note_discoveries(state, view, session)
        score = state['beliefs']['scores']
        state['learning'].append({'session': session, 'events': len(learned), 'scores': {k: round(v, 4) for k, v in score.items()},
                                  # Signals only: 260 sessions of every relationship would not stay small.
                                  'beliefs': {k: [round(v['effect_bp'], 2), round(v['sd_bp'], 2)] for k, v in view['table'].items() if v['kind'] in ('signal', 'pair')}})
        state['learning'] = state['learning'][-260:]
    signals = [s for s in journal.get('signals', []) if s.get('signal_id') and s.get('symbol')]
    remember(state, signals, session)
    market = {'turbulent': turbulence(spy or {}, session)}
    theses = []
    for signal in signals:
        if model.public_id(signal['signal_id']) in state['pending_outcomes']:
            continue
        t = model.build(signal, session, now, state['beliefs'], historical, market, state['companies'].get(signal['symbol'], ()), view)
        if t:
            theses.append(clean(t))
    for t in theses:
        state['pending_outcomes'][t['id']] = {**compact(t), 'resolved': {}}
    # One stored value must stay well under the database's 6 MB limit.
    if len(state['pending_outcomes']) > MAX_PENDING:
        for k in sorted(state['pending_outcomes'], key=lambda k: state['pending_outcomes'][k]['session'])[:-MAX_PENDING]:
            del state['pending_outcomes'][k]
    return theses, learned, view, notes


def measured_here(identity, source):
    """Events the live fund does not track, so this step follows their returns itself."""
    return source == ownership.SOURCE or announced.mine(identity)


def owner_symbols(state, events, session):
    """New companies first, then those with a return due, least recently tried first."""
    due = []
    for key, p in state['pending_outcomes'].items():
        left = [h for h in HORIZONS if str(h) not in p['resolved']]
        # Weekdays never undercount sessions, so nothing due is missed; a holiday only means an early look.
        if measured_here(key, p['source']) and left and np.busday_count(p['session'], session) >= left[0]:
            due.append((p.get('tried') or '', p['session'], p['symbol']))
    names = dict.fromkeys([e['symbol'] for e in events]+[s for _, _, s in sorted(due)])
    return [s for s in names if re.fullmatch(r'[A-Z]{1,5}(\.[A-Z])?', s)][:MAX_OWNERSHIP_SYMBOLS]


def owner_bars(broker, symbols, start, now):
    """A failed batch leaves its prices missing. It never stops the thesis step."""
    data = {}
    for i in range(0, len(symbols), 25):
        try:
            data.update(broker.daily_bars(symbols[i:i+25], start=start+'T00:00:00+00:00', now=now, feed='sip'))
        except Exception as exc:
            log.warning('v5 ownership prices unavailable: %s', type(exc).__name__)
    return data


def with_ownership(state, journal, days, events, raw, tried, now):
    """Copy of the newest source journal plus 13D and announced contract events, and their outcomes.

    The live fund does not track these events, so their returns are measured here
    with the same function, costs and horizons it uses for every other event.
    """
    maps = {s: {r['t'][:10]: r for r in rows} for s, rows in raw.items()}
    spy, session = maps.get('SPY', {}), journal['session']
    sessions = [s for s in sorted(spy) if s <= session]
    signals = []
    for e in events:
        context, _ = price_context(maps.get(e['symbol'], {}), spy, sessions, session)
        signals.append({**e, 'market_context': {**context, 'feed': 'SIP adjusted'} if context else None})
    resolved = []
    for key, p in state['pending_outcomes'].items():
        if not measured_here(key, p['source']):
            continue
        for h in HORIZONS:
            if str(h) in p['resolved']:
                continue
            row = {'event_id': key, 'symbol': p['symbol'], 'source': p['source'], 'decision_session': p['session'], 'recorded_at': None, 'assessment': None}
            found = outcome(row, h, sessions, maps, now)
            if found:
                resolved.append({k: found[k] for k in ('event_id', 'symbol', 'source', 'decision_session', 'horizon', 'entry_session', 'exit_session', 'excess_return')})
    delta = journal.get('forward_evidence_delta') or {}
    return {**journal, 'signals': [*journal.get('signals', []), *signals], 'ownership_days': days, 'ownership_tried': tried, 'ownership_resolved': resolved, 'announced': [e['signal_id'] for e in events if e.get('announced')],
            'forward_evidence_delta': {**delta, 'resolved': [*delta.get('resolved', []), *resolved]}}


MAIN = 'alternative-primary'


def case(t, state):
    """The facts a thesis was judged on, frozen so it can be judged again later."""
    # The company memory keeps only the newest records, and one busy day can hold more, so the thesis carries its own.
    record = t.get('record') or next(x for x in state['companies'][t['symbol']] if x['id'] == t['id'])
    return {'source': t['source'], 'factors': t['assessment']['factors'], 'context': t['assessment']['context'], 'links': t['links'], 'record': clean(record)}


def follow_main(state, journal, theses):
    """Attach a living thesis to each main-fund position. The main fund decides by its own rules; this only watches."""
    ledger = (journal.get('ledgers') or {}).get(MAIN) or {}
    known = {t['id']: t for t in theses}
    for symbol, intent in (ledger.get('pending') or {}).items():
        t = known.get(model.public_id((intent.get('reason') or {}).get('id')))
        if intent.get('side') == 'buy' and t:
            state['main'][symbol] = {'id': t['id'], 'symbol': symbol, 'title': t['title'], 'story': t['story'], 'decided': journal['session'], 'probability': t['assessment']['probability'],
                                     'edge_bp': t['assessment']['edge_bp'], 'uncertainty_bp': t['assessment']['uncertainty_bp'], 'entry_session': None, 'updates': [], 'entry_case': case(t, state)}
    for symbol, item in list(state['main'].items()):
        held = (ledger.get('positions') or {}).get(symbol)
        if held and model.public_id((held.get('reason') or {}).get('id')) == item['id']:
            item['entry_session'] = held.get('entry_session')
        elif symbol not in (ledger.get('pending') or {}) and journal['session'] > item['decided']:
            closed = state['main'].pop(symbol)
            if closed['entry_session']:
                state['main_closed'] = [*state['main_closed'], {k: v for k, v in closed.items() if k != 'entry_case'} | {'closed': journal['session']}][-40:]


def follow(state, session, view, book_='open'):
    """Judge every held thesis again with today's records and today's beliefs, and keep the trail."""
    events = []
    for symbol, item in state[book_].items():
        if not item.get('entry_session') or not item.get('entry_case'):
            continue
        now_ = clean(model.reassess(item, session, state['companies'].get(symbol, ()), view))
        known = {n['other'] for u in item['updates'] for n in u['new']}
        now_['new'] = [n for n in now_['new'] if n['other'] not in known]
        last = item['updates'][-1]['probability'] if item['updates'] else item['probability']
        item['now'] = {k: v for k, v in now_.items() if k != 'new'}
        # Every development is kept; quiet days are only kept when the number moved.
        if now_['new'] or abs(now_['probability']-last) >= .01:
            item['updates'] = [*item['updates'], now_][-40:]
        for n in now_['new']:
            # Held context for later days: a record found while holding stays part of the case.
            events.append({'kind': 'development', 'symbol': symbol, 'title': f"New on {symbol}: {n['text']}", 'detail': n['effect'], 'ref': item['id']})
    return events


def exits(state, journal, session, sessions, bars):
    """Evaluate the written invalidation rules, never new ones."""
    out = {}
    distressed = {s['symbol'] for s in journal.get('signals', []) if s.get('source') == 'SEC 8-K' and set(s.get('items') or []) & set(model.DISTRESS)}
    for symbol, item in state['open'].items():
        entry = item.get('entry_session')
        if not entry or entry not in sessions:
            continue
        held = sessions.index(session)-sessions.index(entry)+1
        now_, then = bars.get(symbol, {}).get(session), bars.get(symbol, {}).get(entry)
        spy_now, spy_then = bars['SPY'].get(session), bars['SPY'].get(entry)
        relative = None
        if now_ and then and spy_now and spy_then:
            relative = now_['close']/then['open']-spy_now['close']/spy_then['open']
            item['relative_return'] = relative
        item['sessions_held'] = held
        rules = {r['key']: r for r in item['invalidation']}
        if relative is not None and relative <= rules['lag']['threshold']:
            out[symbol] = ('lag', rules['lag']['closed'])
        elif symbol in distressed:
            out[symbol] = ('distress', rules['distress']['closed'])
        elif item.get('now') and item['now']['probability'] < rules['reasoning']['threshold']:
            out[symbol] = ('reasoning', rules['reasoning']['closed'])
        elif held >= rules['time']['sessions']:
            out[symbol] = ('time', rules['time']['closed'])
    return out


def choose(state, theses, ledger, banned):
    """Full positions first, then small test positions within their own limits: 20% of the fund, ten names, six from one source."""
    from ..portfolio_risk import SECTORS
    current = book.weights(ledger)
    groups = {}
    for s, w in current.items():
        groups[SECTORS.get(s, 'unknown')] = groups.get(SECTORS.get(s, 'unknown'), 0.)+w
    small = [i for s, i in state['open'].items() if s in current and i.get('track') in ('explore', 'large_insider')]
    exploring, count = sum(current[i['symbol']] for i in small), len(small)
    sources = {}
    for i in small:
        sources[i.get('source')] = sources.get(i.get('source'), 0)+1
    full = len(current)-len(small)-len([s for s in banned if s in current and s not in {i['symbol'] for i in small}])
    picks = {}
    for t in sorted((t for t in theses if t['verdict'] == 'candidate'), key=lambda t: (t['assessment'].get('track') != 'full', -t['assessment']['probability'], t['id'])):
        test = t['assessment'].get('track') != 'full'
        s = t['symbol']
        g = SECTORS.get(s, 'unknown')
        size = t['assessment']['size']
        if s in current or s in picks or s in banned:
            t['decision'] = 'already_held'
        elif not test and full >= model.MAX_POSITIONS or test and count >= model.MAX_EXPLORING:
            t['decision'] = 'position_limit'
        elif test and exploring+size > model.MAX_EXPLORE+1e-9:
            t['decision'] = 'test_limit'
        elif test and sources.get(t['source'], 0) >= model.MAX_PER_SOURCE:
            t['decision'] = 'source_limit'
        elif groups.get(g, 0.)+size > model.MAX_GROUP:
            t['decision'] = 'group_limit'
        elif size < .0025:
            t['decision'] = 'size_too_small'
        else:
            t['decision'] = 'buy_planned'
            picks[s] = t
            groups[g] = groups.get(g, 0.)+size
            if test:
                exploring, count, sources[t['source']] = exploring+size, count+1, sources.get(t['source'], 0)+1
            else:
                full += 1
    return picks


def fetch_bars(broker, symbols, sessions, now):
    """Adjusted daily bars. SEC writes share classes as BRK-B and Alpaca as BRK.B.

    One symbol Alpaca refuses must not hide the others, so a refused batch is split.
    A symbol that still fails is simply missing, and its last value is kept as unpriced.
    """
    names = {s.replace('-', '.'): s for s in sorted(symbols | {'SPY'})}

    def load(batch):
        try:
            return broker.daily_bars(batch, start=sessions[0]+'T00:00:00+00:00', now=now, feed='sip')
        except Exception as exc:
            if not any(code in str(exc) for code in ('HTTP 400', 'HTTP 422')):
                raise
            if len(batch) == 1:
                log.warning('v5 prices refused for one symbol')
                return {}
            half = len(batch)//2
            return {**load(batch[:half]), **load(batch[half:])}
    data, order = {}, list(names)
    for i in range(0, len(order), 25):
        data.update(load(order[i:i+25]))
    return {names.get(s, s): rows for s, rows in data.items()}


def step(state, journals, bars_raw, now, calendar):
    """Pure transition over one or more committed source journals, oldest first."""
    from copy import deepcopy
    state = deepcopy(state)
    stamp = now.isoformat()
    bars = bar_maps(bars_raw)
    sessions = sorted(bars.get('SPY', {}))
    latest = journals[-1]
    session = latest['session']
    if session not in sessions:
        raise ValueError('SPY history does not reach the decision session')
    prospective = next_open_deadline(calendar, session, now)
    theses, discoveries = [], []
    learned = 0
    for j in journals:
        live = j is latest and prospective
        fresh, rows, view, notes = absorb(state, j, now, not live, bars['SPY'])
        discoveries.extend(notes)
        follow_main(state, j, fresh)
        learned += len(rows)
        theses.extend(fresh)
    state['ownership_days'] = (state.get('ownership_days', [])+latest.get('ownership_days', []))[-60:]
    state['announced'] = [*state.get('announced', []), *latest.get('announced', [])][-announced.MAX_SEEN:]
    for key, p in state['pending_outcomes'].items():
        if measured_here(key, p['source']) and p['symbol'] in latest.get('ownership_tried', []):
            p['tried'] = session
    cutoff = (datetime.fromisoformat(session)-timedelta(days=EXPIRE_DAYS)).date().isoformat()
    lapsed = [k for k, p in state['pending_outcomes'].items() if p['session'] < cutoff]
    for k in lapsed:
        del state['pending_outcomes'][k]
    state['expired'] = state.get('expired', 0)+len(lapsed)
    known = [s for s in sessions if s <= session]
    fills_before = {f['id'] for f in state['ledgers'][BOOK]['fills']}
    for name in state['ledgers']:
        state['ledgers'][name] = book.advance(state['ledgers'][name], known, bars, stamp)
    ledger = state['ledgers'][BOOK]
    events = []
    cards = {c['id']: c for c in state['recent']}
    for f in ledger['fills']:
        if f['id'] in fills_before:
            continue
        ref = (f['reason'] or {}).get('thesis_id')
        if f['side'] == 'buy':
            state['open'].get(f['symbol'], {}).update(entry_session=f['session'], entry_price=f['price'], status='open')
            if ref in cards:
                cards[ref]['status'] = 'open'
        else:
            closed = state['open'].pop(f['symbol'], None)
            if closed and closed['id'] in cards:
                cards[closed['id']].update(updates=closed['updates'], status='closed', closed_because=(f['reason'] or {}).get('title'), relative_return=closed.get('relative_return'))
        events.append({'kind': 'fill', 'symbol': f['symbol'], 'title': f"Thesis book {'bought' if f['side'] == 'buy' else 'sold'} ${f['dollars']:,.0f} of {f['symbol']}",
                       'detail': (f['reason'] or {}).get('title'), 'ref': ref})
    # An unfilled buy leaves no open thesis behind.
    state['open'] = {s: v for s, v in state['open'].items() if s in ledger['holdings']}
    news = follow(state, session, view)+follow(state, session, view, 'main')
    events += discoveries+list({(e['ref'], e['title']): e for e in news}.values())
    leaving = exits(state, latest, session, known, bars)
    picks = {}
    if prospective:
        picks = choose(state, [t for t in theses if not t['historical']], ledger, leaving)
        targets = {**{s: 0. for s in leaving}, **{s: t['assessment']['size'] for s, t in picks.items()}}
        reasons = {**{s: {'title': text, 'rule': rule, 'thesis_id': state['open'][s]['id']} for s, (rule, text) in leaving.items()},
                   **{s: {'title': t['title'], 'thesis_id': t['id'], 'edge_bp': t['assessment']['edge_bp'], 'probability': t['assessment']['probability']}
                      for s, t in picks.items()}}
        book.plan(ledger, session, targets, stamp, reasons, band=.0025)
        bench = state['ledgers'][BENCHMARK]
        if not bench['holdings'] and not bench['pending']:
            book.plan(bench, session, {'SPY': .999}, stamp, {'SPY': {'title': 'Passive benchmark entry'}})
    for s, t in picks.items():
        state['open'][s] = {'id': t['id'], 'symbol': s, 'title': t['title'], 'decided': session, 'status': 'ordered', 'size': t['assessment']['size'],
                            'edge_bp': t['assessment']['edge_bp'], 'uncertainty_bp': t['assessment']['uncertainty_bp'],
                            'probability': t['assessment']['probability'], 'track': t['assessment']['track'], 'source': t['source'], 'invalidation': t['invalidation'], 'entry_session': None, 'story': t['story'],
                            'updates': [], 'entry_case': case(t, state)}
        events.append({'kind': 'thesis', 'symbol': s, 'title': t['title'], 'detail': f"Planned {t['assessment']['size']:.1%} position for the next open.", 'ref': t['id']})
    fresh_cards = []
    for t in theses:
        c = card(t)
        if t.get('decision'):
            c['decision'] = t['decision']
            c['status'] = 'ordered' if t['decision'] == 'buy_planned' else 'candidate'
        fresh_cards.append(c)
    # Keep every open or recent acted-on thesis; trim quiet ones first.
    merged = fresh_cards[::-1]+state['recent']
    active = [c for c in merged if c['status'] in ('ordered', 'open', 'closed', 'candidate')][:KEEP//2]
    ids = {c['id'] for c in active}
    state['recent'] = [c for c in merged if c['id'] in ids or c['status'] == 'watching'][:KEEP]
    if learned:
        events.append({'kind': 'learning', 'title': f'Learned from {learned} event{"s" if learned != 1 else ""} that reached {model.HORIZON} sessions',
                       'detail': 'Rejected and accepted events count equally.'})
    if len(journals) > 1:
        state['gaps'] = (state['gaps']+[{'sessions': [j['session'] for j in journals[:-1]], 'noted_at': stamp,
                                         'effect': 'Replayed for learning only. No past trade was invented.'}])[-50:]
    state.update(last_session=session, updated_at=stamp, created_at=state['created_at'] or stamp)
    record = {'session': session, 'recorded_at': stamp, 'version': model.VERSION, 'prospective': prospective,
              'source_sessions': [j['session'] for j in journals], 'theses': len(theses),
              'candidates': [t['id'] for t in theses if t['verdict'] == 'candidate'], 'ordered': [t['id'] for t in picks.values()],
              'exits': {s: r for s, (r, _) in leaving.items()}, 'learned_events': learned,
              'reassessed': {s: v['now']['probability'] for s, v in state['open'].items() if v.get('now')}, 'discoveries': [e['title'] for e in discoveries],
              'ownership_resolved': latest.get('ownership_resolved', []), 'expired_events': lapsed,
              'ledgers': {k: {'equity': v['equity'], 'weights': book.weights(v), 'unpriced': v['unpriced']} for k, v in state['ledgers'].items()}}
    return state, record, theses, events


def pending_journals(store, last):
    rows = [j for j in store.state_prefix(SOURCE_JOURNAL, limit=MAX_REPLAY) if not last or j['session'] > last]
    return sorted(rows, key=lambda j: j['session'])


def chart(symbol, rows, sessions=180):
    rows = rows[-sessions:]
    return {'symbol': symbol, 'dates': [r['t'][:10] for r in rows], 'asof': rows[-1]['t'][:10],
            **{name: clean([float(r[k]) for r in rows], 4) for name, k in (('open', 'o'), ('high', 'h'), ('low', 'l'), ('close', 'c'))},
            'volume': [r.get('v') for r in rows], 'adjustment': 'Prices are adjusted for dividends and splits.'}


def run_step(store, broker, calendar, now=None):
    now = now or datetime.now(timezone.utc)
    done = last_session(store, STATE)
    if done and (store.newest_key(SOURCE_JOURNAL) or '')[len(SOURCE_JOURNAL):] <= done:
        return {'status': 'waiting_for_source_session'}
    state = store.get_state(STATE)
    if state is None:
        store.state_once(STATE, begin(store))
        state = store.get_state(STATE)
    journals = pending_journals(store, state['last_session'])
    if not journals:
        return {'status': 'waiting_for_source_session'}
    session = journals[-1]['session']
    key = lease('v5:thesis:'+session, now)
    if not store.claim_job(key):
        return {'status': 'already_running_or_complete'}
    try:
        wanted = set(state['open']) | set(state['ledgers'][BOOK]['holdings'])
        ranked = [s['symbol'] for s in journals[-1].get('signals', []) if s.get('source') in model.TRADEABLE and not s.get('research_only') and s.get('symbol')]
        wanted |= set(list(dict.fromkeys(ranked))[:24])
        ledger = (journals[-1].get('ledgers') or {}).get(MAIN) or {}
        wanted |= set(ledger.get('positions') or {}) | set(ledger.get('pending') or {}) | set(state['main'])
        days, owners = ownership.unread(store, state.get('ownership_days', []))
        owners = [*owners, *announced.with_revenue(store, announced.unread(store, state.get('announced', []), session, now), now)]
        start = (datetime.fromisoformat(session)-timedelta(days=270)).date().isoformat()
        raw = fetch_bars(broker, wanted, [start], now)
        # Ranking today's turbulence needs a year of SPY; other symbols do not.
        year = (datetime.fromisoformat(session)-timedelta(days=420)).date().isoformat()
        raw['SPY'] = fetch_bars(broker, set(), [year], now)['SPY']
        tried = owner_symbols(state, owners, session)
        raw.update(owner_bars(broker, [s for s in tried if s not in raw], start, now))
        journals[-1] = with_ownership(state, journals[-1], days, owners, raw, tried, now)
        fresh, record, theses, events = step(state, journals, raw, now, calendar)
        if not store.commit_v5(STATE, state['last_session'], fresh, JOURNAL+session, record):
            store.complete_job(key, 'completed', {'status': 'already_saved'})
            return {'status': 'already_saved'}
        for t in theses:
            store.state_once(RECORD+t['id'], t)
        for s in sorted({t['symbol'] for t in theses if t['verdict'] == 'candidate'} | set(fresh['open']) | set(fresh['main'])):
            if raw.get(s):
                store.set_state(CHART+s, chart(s, raw[s]))
        publish(store, session, now, events)
        outcome = {'status': 'completed', 'session': session, 'theses': len(theses), 'ordered': len(record['ordered']), 'learned': record['learned_events']}
        store.complete_job(key, 'completed', outcome)
        return outcome
    except Exception as exc:
        store.complete_job(key, 'failed', {'error_type': type(exc).__name__, 'error': str(exc)[:200]})
        log.exception('v5 thesis step failed')
        return {'status': 'failed', 'error_type': type(exc).__name__}
