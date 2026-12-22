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
from . import ledger as book, ownership, thesis as model
from .etf_runtime import bar_maps, clean, next_open_deadline
from .feed import publish

STATE = 'v5:thesis:state'
JOURNAL = 'v5:thesis:session:'
RECORD = 'v5:thesis:item:'
CHART = 'v5:thesis:chart:'
SOURCE_JOURNAL = 'simulation:session:v2:alternative:'
BOOK = 'thesis-v5'
BENCHMARK = 'spy-hold-v5'
KEEP = 160
MAX_OWNERSHIP_SYMBOLS = 75
EXPIRE_DAYS = 150
MAX_REPLAY = 12
log = logging.getLogger(__name__)


def initial():
    return {'version': model.VERSION, 'last_session': None, 'created_at': None, 'beliefs': model.initial_beliefs(),
            'ledgers': {BOOK: book.empty(BOOK), BENCHMARK: book.empty(BENCHMARK)}, 'open': {}, 'recent': [],
            'pending_outcomes': {}, 'tallies': {}, 'learning': [], 'gaps': [], 'ownership_days': [], 'expired': 0}


def compact(t):
    a = t['assessment']
    return {'source': t['source'], 'symbol': t['symbol'], 'session': t['session'], 'verdict': t['verdict'], 'factors': a['factors'],
            'noise_bp': a['noise_bp'], 'gates': [{'key': g['key'], 'passed': g['passed']} for g in a['gates']], 'edge_bp': a['edge_bp']}


def card(t):
    a = t['assessment']
    return {k: t[k] for k in ('id', 'symbol', 'source', 'title', 'session', 'verdict', 'why_not', 'historical')} | {
        'edge_bp': a['edge_bp'], 'uncertainty_bp': a['uncertainty_bp'], 'probability': a['probability'], 'size': a['size'],
        'outcomes': {}, 'status': 'watching' if t['verdict'] != 'candidate' else 'candidate'}


def absorb(state, journal, now, historical):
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
            learned.append({'source': saved['source'], 'symbol': saved['symbol'], 'decision_session': saved['session'], 'factors': saved['factors'],
                            'noise_bp': saved['noise_bp'], 'excess_return': r['excess_return']})
        if '60' in saved['resolved']:
            state['pending_outcomes'].pop(key, None)
    before = model.belief_table(state['beliefs']) if learned else None
    if learned:
        model.learn(state['beliefs'], learned)
        after = model.belief_table(state['beliefs'])
        state['learning'].append({'session': session, 'events': len(learned), 'beliefs': {
            s: {f['key']: [f['belief_bp'], f['uncertainty_bp']] for f in row['factors']} for s, row in after.items()}})
        state['learning'] = state['learning'][-260:]
    theses = []
    for signal in journal.get('signals', []):
        if not signal.get('signal_id') or not signal.get('symbol') or model.public_id(signal['signal_id']) in state['pending_outcomes']:
            continue
        t = model.build(signal, session, now, state['beliefs'], historical)
        if t:
            theses.append(clean(t))
    for t in theses:
        state['pending_outcomes'][t['id']] = {**compact(t), 'resolved': {}}
    if len(state['pending_outcomes']) > 4000:
        for k in sorted(state['pending_outcomes'], key=lambda k: state['pending_outcomes'][k]['session'])[:-4000]:
            del state['pending_outcomes'][k]
    return theses, learned, before


def owner_symbols(state, events, session):
    """New 13D companies first, then those with a return due, least recently tried first."""
    due = []
    for p in state['pending_outcomes'].values():
        left = [h for h in HORIZONS if str(h) not in p['resolved']]
        # Weekdays never undercount sessions, so nothing due is missed; a holiday only means an early look.
        if p['source'] == ownership.SOURCE and left and np.busday_count(p['session'], session) >= left[0]:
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
    """Copy of the newest source journal plus 13D events and their outcomes.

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
        if p['source'] != ownership.SOURCE:
            continue
        for h in HORIZONS:
            if str(h) in p['resolved']:
                continue
            row = {'event_id': key, 'symbol': p['symbol'], 'source': p['source'], 'decision_session': p['session'], 'recorded_at': None, 'assessment': None}
            found = outcome(row, h, sessions, maps, now)
            if found:
                resolved.append({k: found[k] for k in ('event_id', 'symbol', 'source', 'decision_session', 'horizon', 'entry_session', 'exit_session', 'excess_return')})
    delta = journal.get('forward_evidence_delta') or {}
    return {**journal, 'signals': [*journal.get('signals', []), *signals], 'ownership_days': days, 'ownership_tried': tried, 'ownership_resolved': resolved,
            'forward_evidence_delta': {**delta, 'resolved': [*delta.get('resolved', []), *resolved]}}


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
        elif held >= rules['time']['sessions']:
            out[symbol] = ('time', rules['time']['closed'])
    return out


def choose(state, theses, ledger, banned):
    """Largest probability first, within position and group limits."""
    from ..portfolio_risk import SECTORS
    current = book.weights(ledger)
    groups = {}
    for s, w in current.items():
        groups[SECTORS.get(s, 'unknown')] = groups.get(SECTORS.get(s, 'unknown'), 0.)+w
    picks = {}
    for t in sorted((t for t in theses if t['verdict'] == 'candidate'), key=lambda t: (-t['assessment']['probability'], t['id'])):
        s = t['symbol']
        g = SECTORS.get(s, 'unknown')
        size = t['assessment']['size']
        if s in current or s in picks or s in banned:
            t['decision'] = 'already_held'
        elif len(current)-len(banned)+len(picks) >= model.MAX_POSITIONS:
            t['decision'] = 'position_limit'
        elif groups.get(g, 0.)+size > model.MAX_GROUP:
            t['decision'] = 'group_limit'
        elif size < .0025:
            t['decision'] = 'size_too_small'
        else:
            t['decision'] = 'buy_planned'
            picks[s] = t
            groups[g] = groups.get(g, 0.)+size
    return picks


def fetch_bars(broker, symbols, sessions, now):
    data = {}
    names = sorted(symbols | {'SPY'})
    for i in range(0, len(names), 25):
        data.update(broker.daily_bars(names[i:i+25], start=sessions[0]+'T00:00:00+00:00', now=now, feed='sip'))
    return data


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
    theses = []
    learned = 0
    for j in journals:
        live = j is latest and prospective
        fresh, rows, _ = absorb(state, j, now, not live)
        learned += len(rows)
        theses.extend(fresh)
    state['ownership_days'] = (state.get('ownership_days', [])+latest.get('ownership_days', []))[-60:]
    for p in state['pending_outcomes'].values():
        if p['source'] == ownership.SOURCE and p['symbol'] in latest.get('ownership_tried', []):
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
                cards[closed['id']].update(status='closed', closed_because=(f['reason'] or {}).get('title'), relative_return=closed.get('relative_return'))
        events.append({'kind': 'fill', 'symbol': f['symbol'], 'title': f"Thesis book {'bought' if f['side'] == 'buy' else 'sold'} ${f['dollars']:,.0f} of {f['symbol']}",
                       'detail': (f['reason'] or {}).get('title'), 'ref': ref})
    # An unfilled buy leaves no open thesis behind.
    state['open'] = {s: v for s, v in state['open'].items() if s in ledger['holdings']}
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
                            'probability': t['assessment']['probability'], 'invalidation': t['invalidation'], 'entry_session': None}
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
    state = store.get_state(STATE)
    if state is None:
        store.state_once(STATE, initial())
        state = store.get_state(STATE)
    journals = pending_journals(store, state['last_session'])
    if not journals:
        return {'status': 'waiting_for_source_session'}
    session = journals[-1]['session']
    key = 'v5:thesis:'+session
    if not store.claim_job(key):
        return {'status': 'already_running_or_complete'}
    try:
        wanted = set(state['open']) | set(state['ledgers'][BOOK]['holdings'])
        ranked = [s['symbol'] for s in journals[-1].get('signals', []) if s.get('source') in model.TRADEABLE and not s.get('research_only') and s.get('symbol')]
        wanted |= set(list(dict.fromkeys(ranked))[:24])
        days, owners = ownership.unread(store, state.get('ownership_days', []))
        start = (datetime.fromisoformat(session)-timedelta(days=270)).date().isoformat()
        raw = fetch_bars(broker, wanted, [start], now)
        tried = owner_symbols(state, owners, session)
        raw.update(owner_bars(broker, [s for s in tried if s not in raw], start, now))
        journals[-1] = with_ownership(state, journals[-1], days, owners, raw, tried, now)
        fresh, record, theses, events = step(state, journals, raw, now, calendar)
        if not store.commit_v5(STATE, state['last_session'], fresh, JOURNAL+session, record):
            store.complete_job(key, 'completed', {'status': 'already_saved'})
            return {'status': 'already_saved'}
        for t in theses:
            store.state_once(RECORD+t['id'], t)
        for s in sorted({t['symbol'] for t in theses if t['verdict'] == 'candidate'} | set(fresh['open'])):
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
