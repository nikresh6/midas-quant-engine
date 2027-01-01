"""The two main paper funds, continued under replaceable strategies.

Each main fund is one account for life. The strategy running it can change, and
every decision and fill says which strategy made it. A handover copies the old
fund's exact cash and holdings at one recorded close, freezes that copy, and
goes on from there. The old fund's own record is never written: it keeps
running by its old rules, as a control.

Nothing here can reach a broker. Fills are simulated at the next official open.
"""
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from math import sqrt
from time import monotonic
import logging
import numpy as np
from . import engine, etf_runtime as etf, ledger as book, relations, thesis as model, thesis_runtime as alt
from .etf_runtime import bar_maps, clean, last_session, lease, next_open_deadline
from .feed import publish

VERSION = 'main-funds-v1'
STATE = 'v5:fund:state:'
JOURNAL = 'v5:fund:session:'
PREOPEN = 'v5:fund:preopen:'
VALUED = 'v5:fund:valued:alternative'
OLD = {'quant': 'simulation:family:v2:quant', 'alternative': 'simulation:family:v2:alternative'}
SPY_HOLD = 'alternative-benchmark-v1'
NAMES = {'quant': 'Balanced ETF', 'alternative': 'Alternative Data'}
STRATEGIES = {
    'analog-v1': {'label': 'Similar markets', 'policy': 'Each ETF was all in or all out, following the rule that did best after similar past markets.'},
    'event-points-v1': {'label': 'Points rule', 'policy': 'Bought an event scoring 75 points or more and sold after 28 days.'},
    'adaptive-etf-v5': {'label': 'Risk balanced, with timing that must earn its say',
                        'policy': 'Holds all five ETFs, less of whatever swings more. A timing rule can only cut a holding after stepping aside has paid.'},
    'risk-balanced-v5': {'label': 'Risk balanced, no timing', 'policy': 'Holds all five ETFs, less of whatever swings more.'},
    'thesis-v6': {'label': 'Relationship learner', 'policy': 'Buys when what it has learned gives at least a 70% chance of beating costs. Every purchase has written exits.'},
    'thesis-v7': {'label': 'Relationship learner, with small tests', 'policy': 'Buys a full position at 70% confidence. Below that, promising ideas and large insider purchases get small test positions, at most 20% of the fund together.'},
}
FIRST = {'quant': ('analog-v1', 'adaptive-etf-v5'), 'alternative': ('event-points-v1', 'thesis-v7')}
WHY = {'quant': 'The old rules trailed simply holding in all ten tests on real prices. This is a simpler, better understood way to hold the same five ETFs. It is not proof that the new strategy earns more.',
       'alternative': 'The old points rule could not learn from its own results. The new model learns from every event, bought or not. It has not proven an edge, so most of its positions are small tests.'}
WHY_TESTS = 'In 16 years of past events, ideas above 70% confidence did no better than ideas between 50% and 70%. So the bar was not adding quality, and small test positions teach more.'
# A fall from the fund's high point that changes what it may do. The ETF limit is deeper than
# anything in the 20-year test, so it only acts when something is unlike that record (trial T6).
LIMITS = {'quant': {'fall': -.25, 'release': -.15, 'text': 'If the fund falls 25% from its high, it holds half as much until it recovers or 60 sessions pass.'},
          'alternative': {'fall': -.10, 'release': -.07, 'text': 'If the fund falls 10% from its high, it stops buying until it recovers or 60 sessions pass.'}}
PATIENCE = 60
WINDOW = 250
OLD_HOLDING_DAYS = 28
MAX_EARLY = 40
log = logging.getLogger(__name__)


def initial(family):
    return {'version': VERSION, 'family': family, 'last_session': None, 'created_at': None}


# ---------- handover ----------

def convert(old, strategy_id):
    """The old raw-price account as a total-return ledger, to the cent, at its own last close."""
    session = old['last_session']
    holdings = {}
    for symbol, p in old['positions'].items():
        price = p.get('mark', p['entry'])
        holdings[symbol] = {'value': p['qty']*price, 'basis': p['qty']*p['entry'], 'opened': p['entry_session'], 'entry_price': p['entry'],
                            'price': price, 'reason': {'title': (p.get('reason') or {}).get('title') or 'Bought under the old rules', 'inherited': True}}
    out = {**book.empty(strategy_id, old['capital']), 'cash': old['cash'], 'holdings': holdings, 'last_session': session}
    out['equity'] = out['cash']+sum(h['value'] for h in holdings.values())
    peak = deepest = None
    for r in old['history']:
        if r.get('complete'):
            peak = max(peak or old['capital'], r['equity'])
            deepest = min(deepest or 0., r['equity']/peak-1)
    out['peak'] = max(old['capital'], old.get('peak_complete_equity') or 0., peak or 0., out['equity'])
    out['deepest'] = min(deepest or 0., out['equity']/out['peak']-1)
    out['history'] = [{'session': session, 'equity': out['equity'], 'invested': 1-out['cash']/out['equity']}]
    book.check(out)
    if abs(out['equity']-old['equity']) > .005:
        raise ValueError('handover does not reconcile')
    return out


def ready(old, session):
    """Only a complete, unquarantined close may be handed over."""
    fund = (old or {}).get('primary') or {}
    if fund.get('last_session') != session:
        return 'waiting_for_old_fund'
    if not fund.get('valuation_complete') or any(p.get('price_quarantine') or p.get('mark_stale') for p in fund['positions'].values()):
        return 'waiting_for_complete_prices'
    return None


def inherited(ledger, watched, bars, session):
    """Old holdings keep their promised 28-day exit and gain the new model's safety exits."""
    out = {}
    for symbol, h in ledger['holdings'].items():
        rows = [bars.get(symbol, {})[d]['close'] for d in sorted(bars.get(symbol, {})) if d <= session][-21:]
        noise = float(np.std(np.diff(np.log(rows)), ddof=1)*sqrt(model.HORIZON)*1e4) if len(rows) == 21 else None
        rules = [r for r in model.invalidation({'noise_bp': noise}) if r['key'] in ('lag', 'distress', 'reasoning')]
        rules.append({'key': 'time', 'sessions': 10**6, 'text': f'{OLD_HOLDING_DAYS} days pass. That was the old rule when it was bought, and it is kept.',
                      'closed': f'Sold after {OLD_HOLDING_DAYS} days, the rule it was bought under.'})
        living = watched.get(symbol) or {}
        out[symbol] = {'id': living.get('id'), 'symbol': symbol, 'title': living.get('title') or h['reason']['title'], 'story': living.get('story'),
                       'decided': living.get('decided'), 'status': 'open', 'probability': living.get('probability'), 'edge_bp': living.get('edge_bp'),
                       'uncertainty_bp': living.get('uncertainty_bp'), 'invalidation': rules, 'entry_session': h['opened'], 'entry_price': h['entry_price'],
                       'updates': living.get('updates') or [], 'inherited': True, **({'entry_case': living['entry_case'], 'now': living.get('now')} if living.get('entry_case') else {})}
    return out


def take_over(store, family, session, spy_old, stamp):
    from ..fund_presentation import trim_reason
    old = store.get_state(OLD[family])
    before, after = FIRST[family]
    ledger = convert(old['primary'], 'main-'+family)
    frozen = {'family': family, 'session': session, 'recorded_at': stamp, 'from': before, 'to': after, 'equity': ledger['equity'],
              'primary': {**{k: old['primary'].get(k) for k in ('capital', 'cash', 'equity', 'history', 'last_session', 'peak_complete_equity')},
                          'positions': {s: trim_reason(dict(p)) for s, p in old['primary']['positions'].items()}, 'trades': [trim_reason(dict(t)) for t in old['primary']['trades']]},
              'spy': {k: spy_old.get(k) for k in ('capital', 'cash', 'equity', 'positions', 'history', 'last_session')}}
    return ledger, convert(spy_old, 'main-spy'), frozen


# ---------- limits and standing ----------

def guard(family, state, equity):
    """Loss limit with a written way back, so one bad spell cannot freeze a fund for good."""
    rule, g = LIMITS[family], dict(state or {'on': False, 'sessions': 0, 'reference': equity})
    if g['on']:
        g['sessions'] += 1
        if equity/g['reference']-1 > rule['release']:
            g.update(on=False, sessions=0)
        elif g['sessions'] >= PATIENCE:
            g.update(on=False, sessions=0, reference=equity)
    g['reference'] = max(g['reference'], equity)
    g['fall'] = equity/g['reference']-1
    if not g['on'] and g['fall'] <= rule['fall']:
        g.update(on=True, sessions=0)
    return g


def standing(mine, control, matched=False):
    """How a strategy's own clean $10,000 book did against its fair control, over the last year at most."""
    theirs = {r['session']: r['equity'] for r in control['history']}
    rows = [r for r in mine['history'] if r['session'] in theirs][-(WINDOW+1):]
    gaps = [b['equity']/a['equity']-1-(a.get('invested', 0.) if matched else 1.)*(theirs[b['session']]/theirs[a['session']]-1) for a, b in zip(rows, rows[1:])]
    n, total = len(gaps), float(sum(gaps))
    sd = float(np.std(gaps, ddof=1)) if n > 1 else 0.
    t = total/(sd*sqrt(n)) if sd > 1e-12 else 0.
    return {'sessions': n, 'excess': total, 't': t, 'trailing': n >= PATIENCE and total <= -.01 and t <= -1.64}


def choose_strategy(family, state, trial, stamp, session):
    """Demotion and return are automatic. A strategy never seen before needs the owner's approval instead."""
    active, best = state['strategy'], FIRST[family][1]
    if family == 'quant':
        if active == best and trial['trailing']:
            switch(state, session, stamp, 'risk-balanced-v5', 'Timing clearly trailed the same portfolio without it, so timing lost its say.')
        elif active == 'risk-balanced-v5' and trial['sessions'] >= PATIENCE and trial['excess'] >= 0:
            switch(state, session, stamp, best, 'Timing caught up with the same portfolio without it, so it has its say again.')
    else:
        was = state.get('paused', False)
        state['paused'] = trial['trailing'] if not was else trial['excess'] < 0
        if was != state['paused']:
            state['notes'] = [*state.get('notes', []), {'session': session, 'text': 'New purchases stopped. The strategy clearly trailed SPY held at the same size.' if state['paused']
                                                        else 'New purchases are allowed again.'}][-40:]


def switch(state, session, stamp, to, why, by='Automatic rule'):
    state['strategies'] = [*state['strategies'], {'id': to, 'from': session, 'recorded_at': stamp, 'why': why, 'decided_by': by, 'equity': state['ledger']['equity']}]
    state['strategy'] = to


def signed(reasons, strategy):
    return {s: {**(r or {}), 'strategy': strategy} for s, r in reasons.items()}


def load(store, family):
    key = STATE+family
    state = store.get_state(key)
    if state is None:
        store.state_once(key, initial(family))
        state = store.get_state(key)
    return state


def settled(store, family, source):
    """True when this fund already holds the last close its model has saved."""
    session = last_session(store, source)
    return bool(session) and (last_session(store, STATE+family) or '') >= session


def start_day(session, days):
    return (datetime.fromisoformat(session)-timedelta(days=days)).date().isoformat()


def begin(store, family, session, now, calendar):
    """Everything a first session needs, or the reason it must wait for a later close."""
    old = store.get_state(OLD[family])
    waiting = ready(old, session)
    if waiting:
        return None, waiting
    if not next_open_deadline(calendar, session, now):
        return None, 'waiting_for_close'
    spy = ((store.get_state(OLD['alternative']) or {}).get('benchmark')) or {}
    if not spy.get('positions') or not spy.get('last_session') or spy['last_session'] > session:
        return None, 'waiting_for_old_fund'
    return take_over(store, family, session, spy, now.isoformat()), None


def fresh_state(family, taken, stamp, session):
    ledger, spy, frozen = taken
    before, after = FIRST[family]
    return {**initial(family), 'created_at': stamp, 'ledger': ledger, 'spy': spy, 'strategy': after, 'open': {}, 'closed': [], 'guard': None, 'notes': [], 'handover': session, 'gaps': [],
            'strategies': [{'id': before, 'from': (frozen['primary']['history'] or [{'session': session}])[0]['session'], 'equity': ledger['capital'], 'decided_by': 'Original rules'},
                           {'id': after, 'from': session, 'recorded_at': stamp, 'why': WHY[family], 'decided_by': 'Approved by the owner', 'equity': ledger['equity']}]}


def grow(state, sessions, bars, stamp):
    before = {f['id'] for f in state['ledger']['fills']}
    for k in ('ledger', 'spy'):
        state[k] = book.advance(state[k], sessions, bars, stamp)
    return [f for f in state['ledger']['fills'] if f['id'] not in before]


def missed(state, sessions, session, stamp):
    skipped = [d for d in sessions if state['last_session'] and state['last_session'] < d < session]
    if skipped:
        state['gaps'] = [*state['gaps'], {'sessions': skipped, 'noted_at': stamp, 'effect': 'Holdings kept earning observed returns. No decision was invented for these days.'}][-50:]


def journal(state, session, stamp, prospective, fills, extra):
    l = state['ledger']
    return {'session': session, 'recorded_at': stamp, 'version': VERSION, 'strategy': state['strategy'], 'prospective': prospective, 'equity': l['equity'], 'cash': l['cash'],
            'weights': book.weights(l), 'pending': l['pending'], 'fills': fills, 'unpriced': l['unpriced'], 'guard': state['guard'], **extra}


def fund_events(family, fills):
    return [{'kind': 'fill', 'fund': family, 'symbol': f['symbol'], 'title': f"{NAMES[family]} {'bought' if f['side'] == 'buy' else 'sold'} ${f['dollars']:,.0f} of {f['symbol']}",
             'detail': (f['reason'] or {}).get('title'), 'ref': (f['reason'] or {}).get('thesis_id')} for f in fills]


def guarded(store, key, work):
    """One lease per session and one visible failure, never a stopped scheduler."""
    if not store.claim_job(key):
        return {'status': 'already_running_or_complete'}
    try:
        outcome = work()
        store.complete_job(key, 'completed', outcome)
        return outcome
    except Exception as exc:
        store.complete_job(key, 'failed', {'error_type': type(exc).__name__, 'error': str(exc)[:200]})
        log.exception('%s failed', key)
        return {'status': 'failed', 'error_type': type(exc).__name__}


# ---------- the ETF fund ----------

def run_quant(store, broker, calendar, now=None):
    now = now or datetime.now(timezone.utc)
    if settled(store, 'quant', etf.STATE):
        return {'status': 'already_saved'}
    lab = store.get_state(etf.STATE) or {}
    session = lab.get('last_session')
    if not session:
        return {'status': 'waiting_for_source_session'}
    state = load(store, 'quant')
    previous = state['last_session']
    if previous and previous >= session:
        return {'status': 'already_saved'}
    taken = None
    if previous is None:
        taken, waiting = begin(store, 'quant', session, now, calendar)
        if waiting:
            return {'status': waiting}

    def work():
        decision = store.get_state(etf.JOURNAL+session)['decision']
        fresh = fresh_state('quant', taken, now.isoformat(), session) if taken else deepcopy(state)
        first = min(fresh['ledger']['last_session'], fresh['spy']['last_session'])
        bars = bar_maps(alt.fetch_bars(broker, set(engine.UNIVERSE) | set(fresh['ledger']['holdings']), [start_day(first, 10)], now))
        return settle_quant(store, fresh, previous, taken, lab, decision, bars, session, calendar, now)
    return guarded(store, lease('v5:fund:quant:'+session, now), work)


def settle_quant(store, state, previous, taken, lab, decision, bars, session, calendar, now):
    stamp = now.isoformat()
    sessions = [d for d in sorted(bars['SPY']) if d <= session]
    if sessions[-1] != session:
        raise ValueError('SPY history does not reach the decision session')
    missed(state, sessions, session, stamp)
    fills = grow(state, sessions, bars, stamp)
    state['guard'] = guard('quant', state['guard'] or {'on': False, 'sessions': 0, 'reference': state['ledger']['peak']}, state['ledger']['equity'])
    trial = standing(lab['ledgers']['adaptive-etf-v5'], lab['ledgers']['risk-balanced-v5'])
    if not taken:
        choose_strategy('quant', state, trial, stamp, session)
    state['trial'] = trial
    # Same-day trading moved to the Adaptive Quant fund in 5.1. It never held a share of this fund.
    state.pop('sleeve', None)
    prospective = next_open_deadline(calendar, session, now)
    if prospective:
        key = 'target_weight' if state['strategy'] == 'adaptive-etf-v5' else 'base_weight'
        scale = .5 if state['guard']['on'] else 1.
        targets = {**{s: 0. for s in state['ledger']['holdings']}, **{r['symbol']: r[key]*scale for r in decision['assets']}}
        why = etf.reasons(decision, state['strategy'])
        if state['guard']['on']:
            why = {s: {**r, 'title': r['title']+' Halved because the fund reached its loss limit.'} for s, r in why.items()}
        book.plan(state['ledger'], session, targets, stamp, signed(why, state['strategy']), engine.CONFIG['no_trade_band'])
    state.update(last_session=session, updated_at=stamp)
    record = journal(state, session, stamp, prospective, fills, {'decision_model': decision['model_id'], 'trial': trial})
    return save(store, 'quant', state, previous, taken, record, fund_events('quant', fills), now)


def save(store, family, state, previous, taken, record, events, now):
    session = state['last_session']
    if taken:
        # The frozen copy and the first new state commit together, or not at all.
        record['handover'] = taken[2]
        events = [{'kind': 'handover', 'fund': family, 'title': f"{NAMES[family]} moved to a new strategy", 'detail': STRATEGIES[state['strategy']]['label']}, *events]
    if not store.commit_v5(STATE+family, previous, state, f'{JOURNAL}{family}:{session}', record):
        return {'status': 'already_saved'}
    publish(store, session, now, events)
    return {'status': 'completed', 'session': session, 'strategy': state['strategy'], 'handover': bool(taken), 'fills': len(record['fills']), 'planned': len((record['pending'] or {}).get('targets', {}))}


# ---------- the alternative data fund ----------

def run_alternative(store, broker, calendar, now=None):
    now = now or datetime.now(timezone.utc)
    if settled(store, 'alternative', alt.STATE):
        return {'status': 'already_saved'}
    lab = store.get_state(alt.STATE) or {}
    session = lab.get('last_session')
    if not session:
        return {'status': 'waiting_for_source_session'}
    state = load(store, 'alternative')
    previous = state['last_session']
    if previous and previous >= session:
        return {'status': 'already_saved'}
    taken = None
    if previous is None:
        taken, waiting = begin(store, 'alternative', session, now, calendar)
        if waiting:
            return {'status': waiting}

    def work():
        fresh = fresh_state('alternative', taken, now.isoformat(), session) if taken else deepcopy(state)
        ideas = [t for i in store.get_state(alt.JOURNAL+session)['candidates'] if (t := store.get_state(alt.RECORD+i))]
        early = store.get_state(PREOPEN+previous) if previous else None
        names = set(fresh['ledger']['holdings']) | set(fresh['open']) | set((early or {}).get('orders', {})) | {t['symbol'] for t in ideas}
        opened = [i['entry_session'] for i in fresh['open'].values() if i.get('entry_session')]+[h['opened'] for h in fresh['ledger']['holdings'].values()]
        first = min([start_day(session, 60), fresh['ledger']['last_session'], fresh['spy']['last_session'], *opened])
        raw = alt.fetch_bars(broker, names, [start_day(first, 10)], now)
        for s in names:
            if raw.get(s) and s in fresh['open']:
                store.set_state(alt.CHART+s, alt.chart(s, raw[s]))
        source = store.get_state(alt.SOURCE_JOURNAL+session)
        return settle_alternative(store, fresh, previous, taken, lab, source, ideas, early, bar_maps(raw), session, calendar, now)
    return guarded(store, lease('v5:fund:alternative:'+session, now), work)


def merge_early(state, early):
    """Orders written before the open join the ones written at the close before it."""
    if not early or early['session'] != state['ledger']['last_session'] or not (early['orders'] or early['exits']):
        return
    pending = state['ledger']['pending'] or {'session': early['session'], 'recorded_at': early['recorded_at'], 'targets': {}, 'reasons': {}}
    for symbol, o in early['orders'].items():
        pending['targets'][symbol] = o['size']
        # The fill carries the evening's time, so the true time of this decision travels with its reason.
        pending['reasons'][symbol] = {**o['reason'], 'recorded_at': early['recorded_at']}
        state['open'][symbol] = o['item']
    for symbol, reason in early['exits'].items():
        if symbol in state['ledger']['holdings']:
            pending['targets'][symbol] = 0.
            pending['reasons'][symbol] = {**reason, 'recorded_at': early['recorded_at']}
    state['ledger']['pending'] = pending


def book_fills(state, fills):
    for f in fills:
        s = f['symbol']
        if f['side'] == 'buy':
            state['open'].get(s, {}).update(entry_session=f['session'], entry_price=f['price'], status='open')
        else:
            item = state['open'].pop(s, None) or {'symbol': s}
            state['closed'] = [*state['closed'], {k: v for k, v in item.items() if k not in ('entry_case', 'invalidation')} | {
                'status': 'closed', 'closed': f['session'], 'exit_price': f['price'], 'because': (f['reason'] or {}).get('title'), 'realized': f['realized']}][-40:]
    # An order that never filled leaves no open idea behind.
    state['open'] = {s: v for s, v in state['open'].items() if s in state['ledger']['holdings']}


def leaving(state, lab, source, session, sessions, bars):
    out = alt.exits({'open': state['open']}, source, session, sessions, bars)
    for symbol, item in state['open'].items():
        if item.get('inherited') and symbol not in out and (date.fromisoformat(session)-date.fromisoformat(item['entry_session'])).days >= OLD_HOLDING_DAYS:
            out[symbol] = ('time', next(r['closed'] for r in item['invalidation'] if r['key'] == 'time'))
    return out


def opening(t, session, lab, reason_extra=None):
    """The order, its reason and the living thesis that will be re-judged while it is held."""
    a = t['assessment']
    item = {'id': t['id'], 'symbol': t['symbol'], 'title': t['title'], 'decided': session, 'status': 'ordered', 'size': a['size'], 'edge_bp': a['edge_bp'],
            'uncertainty_bp': a['uncertainty_bp'], 'probability': a['probability'], 'track': a['track'], 'source': t['source'], 'invalidation': t['invalidation'], 'entry_session': None, 'story': t['story'],
            'updates': [], 'entry_case': alt.case(t, lab)}
    return item, {'title': t['title'], 'thesis_id': t['id'], 'edge_bp': a['edge_bp'], 'probability': a['probability'], 'track': a['track'], **(reason_extra or {})}


def with_orders(ledger):
    """Weights as they will stand after the orders already written, so limits count them."""
    out = {**ledger, 'holdings': dict(ledger['holdings'])}
    for s, w in ((ledger['pending'] or {}).get('targets') or {}).items():
        if w > 0:
            out['holdings'][s] = {'value': w*ledger['equity']}
        else:
            out['holdings'].pop(s, None)
    return out


def blocked(state):
    return 'loss_limit' if (state.get('guard') or {}).get('on') else 'paused' if state.get('paused') else None


def settle_alternative(store, state, previous, taken, lab, source, ideas, early, bars, session, calendar, now):
    stamp = now.isoformat()
    sessions = [d for d in sorted(bars['SPY']) if d <= session]
    if sessions[-1] != session:
        raise ValueError('SPY history does not reach the decision session')
    missed(state, sessions, session, stamp)
    merge_early(state, early)
    fills = grow(state, sessions, bars, stamp)
    if taken:
        state['open'] = inherited(state['ledger'], lab.get('main') or {}, bars, session)
    book_fills(state, fills)
    view = model.prepare(lab['beliefs'])
    events = fund_events('alternative', fills)+alt.follow({**state, 'companies': lab['companies']}, session, view)
    state['guard'] = guard('alternative', state['guard'] or {'on': False, 'sessions': 0, 'reference': state['ledger']['peak']}, state['ledger']['equity'])
    trial = standing(lab['ledgers'][alt.BOOK], lab['ledgers'][alt.BENCHMARK], matched=True)
    if not taken:
        choose_strategy('alternative', state, trial, stamp, session)
    if state['strategy'] == 'thesis-v6':
        switch(state, session, stamp, FIRST['alternative'][1], WHY_TESTS, 'Approved by the owner')
    state['trial'] = trial
    going, picks, prospective = leaving(state, lab, source, session, sessions, bars), {}, next_open_deadline(calendar, session, now)
    ideas = [t for t in ideas if t['verdict'] == 'candidate' and not t['historical'] and t['session'] == session]
    if prospective:
        stop = blocked(state)
        if stop:
            for t in ideas:
                t['decision'] = stop
        else:
            picks = alt.choose(state, ideas, state['ledger'], going)
        targets = {**{s: 0. for s in going}, **{s: t['assessment']['size'] for s, t in picks.items()}}
        reasons = {s: {'title': text, 'rule': rule, 'thesis_id': state['open'][s].get('id')} for s, (rule, text) in going.items()}
        for s, t in picks.items():
            state['open'][s], reasons[s] = opening(t, session, lab)
        book.plan(state['ledger'], session, targets, stamp, signed(reasons, state['strategy']), band=.0025)
    decisions = [{'id': t['id'], 'symbol': t['symbol'], 'title': t['title'], 'probability': t['assessment']['probability'], 'size': t['assessment']['size'], 'track': t['assessment']['track'],
                  'session': session, 'result': t.get('decision', 'after_the_open')} for t in ideas]
    state['decisions'] = [*decisions, *state.get('decisions', [])][:60]
    state.update(last_session=session, updated_at=stamp)
    record = journal(state, session, stamp, prospective, fills, {'trial': trial, 'exits': {s: r for s, (r, _) in going.items()}, 'decisions': decisions, 'early': bool(early),
                                                                 'reassessed': {s: v['now']['probability'] for s, v in state['open'].items() if v.get('now')}})
    return save(store, 'alternative', state, previous, taken, record, events, now)


# ---------- closes that passed while MiDAS was away ----------

def run_valued(store, broker, calendar, now=None):
    """What Alternative Data was worth at closes it missed, before its next close catches up for good.

    The ETF funds catch up on the first tick after an outage. This one waits for the next evening's events.
    Until then the page would stop at the last saved close. This is a copy for the page: the same step the
    fund itself takes at its next close, on the same official prices. Orders already written fill at the next
    open. It decides nothing, and the fund never reads it.
    """
    now = now or datetime.now(timezone.utc)
    today = now.astimezone(etf.NY).date().isoformat()
    known = sorted(r['date'] for r in calendar or [] if r['date'] < today)
    last = last_session(store, STATE+'alternative')
    if not last or last not in known or last == known[-1]:
        return {'status': 'already_saved'}
    saved = store.state_fields(VALUED, 'base', 'through') or {}
    if (saved.get('base'), saved.get('through')) == (last, known[-1]):
        return {'status': 'already_saved'}

    def work():
        state = store.get_state(STATE+'alternative')
        early = store.get_state(PREOPEN+last)
        names = set(state['ledger']['holdings']) | set((state['ledger']['pending'] or {}).get('targets', {})) | set((early or {}).get('orders', {}))
        bars = bar_maps(alt.fetch_bars(broker, names, [start_day(last, 10)], now))
        sessions = [d for d in sorted(bars['SPY']) if d <= known[-1]]
        if [d for d in known if d > last] != [d for d in sessions if d > last]:
            raise ValueError('SPY history does not hold every missed close')
        merge_early(state, early)
        grow(state, sessions, bars, now.isoformat())
        store.set_state(VALUED, {'base': last, 'through': known[-1], 'recorded_at': now.isoformat(), 'version': VERSION, 'ledger': state['ledger'], 'spy': state['spy']})
        return {'status': 'completed', 'base': last, 'through': known[-1]}
    return guarded(store, lease(VALUED+':'+known[-1], now), work)


# ---------- news that arrives overnight ----------

def before_open(calendar, session, now):
    """(true while decisions are still possible, the day that opens). Stops three minutes early."""
    local = now.astimezone(etf.NY)
    row = next((r for r in calendar if r['date'] == local.date().isoformat()), None)
    if not row or row['date'] <= session or any(session < r['date'] < row['date'] for r in calendar):
        return False, None
    hour, minute = map(int, row['open'][:5].split(':'))
    return 0 < hour*60+minute-3-(local.hour*60+local.minute) <= 45, row['date']


def run_preopen(store, broker, calendar, now=None):
    """Judge what became public overnight, once, before the open it trades at."""
    now, began = now or datetime.now(timezone.utc), monotonic()
    session = last_session(store, STATE+'alternative')
    if not session or last_session(store, alt.STATE) != session:
        return {'status': 'waiting_for_source_session'}
    possible, opens = before_open(calendar, session, now)
    if not possible:
        return {'status': 'waiting_for_close'}
    if store.newest_key(PREOPEN+session) == PREOPEN+session:
        return {'status': 'already_saved'}
    from ..experimental_funds import OVERNIGHT
    news = store.get_state(OVERNIGHT)
    if not news or news['session'] != session or not str(news['recorded_at'])[:10] >= opens:
        return {'status': 'waiting_for_index'}
    state, lab = store.get_state(STATE+'alternative'), store.get_state(alt.STATE)

    def work():
        spy = bar_maps(alt.fetch_bars(broker, set(), [start_day(session, 420)], now))['SPY']
        record = judge_overnight(state, lab, news['signals'], spy, session, opens, now)
        latest = now+timedelta(seconds=monotonic()-began)
        if not next_open_deadline(calendar, session, latest) or not before_open(calendar, session, latest)[0]:
            raise ValueError('the open came before the decision was ready')
        record['recorded_at'] = latest.isoformat()
        for t in record.pop('theses'):
            store.state_once(PREOPEN+'item:'+t['id'], t)
        if not store.state_once(PREOPEN+session, record):
            return {'status': 'already_saved'}
        publish(store, session, now, [{'kind': 'thesis', 'fund': 'alternative', 'symbol': s, 'title': o['item']['title'], 'detail': 'Found overnight. Ordered for today\'s open.', 'ref': o['item']['id']}
                                      for s, o in record['orders'].items()])
        return {'status': 'completed', 'read': record['read'], 'ordered': len(record['orders']), 'exits': len(record['exits'])}
    return guarded(store, lease('v5:fund:preopen:'+opens, now), work)


def judge_overnight(state, lab, signals, spy, session, opens, now):
    """Pure. Same model, same tests and same limits as the evening decision."""
    lab = {**lab, 'companies': deepcopy(lab['companies'])}
    known = {x['id'] for rows in lab['companies'].values() for x in rows}
    signals = [s for s in signals if s.get('source') in model.FACTORS and s.get('signal_id') and s.get('symbol') and model.public_id(s['signal_id']) not in known]
    alt.remember(lab, signals, session)
    view, market = model.prepare(lab['beliefs']), {'turbulent': alt.turbulence(spy, session)}
    theses = [clean(t) for s in signals if (t := model.build(s, session, now, lab['beliefs'], False, market, lab['companies'].get(s['symbol'], ()), view))]
    distressed = {s['symbol']: s for s in signals if s['source'] == 'SEC 8-K' and set(s.get('items') or []) & set(model.DISTRESS)}
    exits = {s: signed({s: {'title': 'Closed because the company reported a distress event.', 'rule': 'distress', 'thesis_id': i.get('id')}}, state['strategy'])[s]
             for s, i in state['open'].items() if s in distressed and s in state['ledger']['holdings']}
    ledger = with_orders(state['ledger'])
    stop, picks = blocked(state), {}
    ideas = [t for t in theses if t['verdict'] == 'candidate']
    if stop:
        for t in ideas:
            t['decision'] = stop
    else:
        picks = alt.choose(state, ideas, ledger, exits)
    orders = {}
    for s, t in picks.items():
        item, reason = opening(t, session, lab, {'found': 'overnight'})
        orders[s] = {'size': t['assessment']['size'], 'item': item, 'reason': signed({s: reason}, state['strategy'])[s]}
    ranked = sorted(theses, key=lambda t: (-t['assessment']['probability'], t['id']))
    held = set(state['open'])
    seen = [{**{k: t[k] for k in ('id', 'symbol', 'source', 'title', 'verdict', 'why_not')}, 'probability': t['assessment']['probability'],
             'held': t['symbol'] in held, 'result': t.get('decision')} for t in sorted(ranked, key=lambda t: t['symbol'] not in held)][:MAX_EARLY]
    keep = {x['id'] for x in seen}
    return {'session': session, 'opens': opens, 'read': len(signals), 'orders': orders, 'exits': exits, 'seen': seen, 'theses': [t for t in ranked if t['id'] in keep]}
