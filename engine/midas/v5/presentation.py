"""Bounded read models for the dashboard. Reads recorded state; computes no signals."""
from datetime import datetime, timezone
from . import engine, funds, jobs, relations, etf_runtime as etf, thesis as model, thesis_runtime as alt, intraday, ownership, feed, quant, research_log, sessions as exchange, ledger as book

MIN_FORWARD = 60


def curve(ledger):
    return {'dates': [r['session'] for r in ledger['history']], 'equity': [round(r['equity'], 2) for r in ledger['history']],
            'invested': [round(r.get('invested', 0.), 4) for r in ledger['history']]}


def exposure_matched(ledger, benchmark):
    """The benchmark held only as much as the book was invested the night before.

    A book that is 80% cash beats a falling index without any skill; this removes
    that part. It ignores cash interest and rebalancing costs, and says so.
    """
    theirs = {r['session']: r['equity'] for r in benchmark['history']}
    rows = [r for r in ledger['history'] if r['session'] in theirs]
    if len(rows) < 2:
        return None
    grown = 1.
    for a, b in zip(rows, rows[1:]):
        grown *= 1+a.get('invested', 0.)*(theirs[b['session']]/theirs[a['session']]-1)
    mine = rows[-1]['equity']/rows[0]['equity']-1
    return {'return': grown-1, 'excess': mine-(grown-1), 'average_invested': sum(r.get('invested', 0.) for r in rows[:-1])/(len(rows)-1),
            'method': 'Benchmark return scaled by the share invested at the previous close. No cash interest or rebalancing cost.'}


def portfolio(ledger, benchmark, info):
    pending = ledger['pending']
    return {**info, **book.summary(ledger, benchmark), 'matched': exposure_matched(ledger, benchmark) if benchmark else None, 'curve': curve(ledger),
            'holdings': [{'symbol': s, 'value': h['value'], 'weight': h['value']/ledger['equity'], 'basis': h['basis'],
                          'return': h['value']/h['basis']-1, 'opened': h['opened'], 'entry_price': h.get('entry_price'),
                          'price': h.get('price'), 'reason': h.get('reason')} for s, h in sorted(ledger['holdings'].items(), key=lambda x: -x[1]['value'])],
            'pending': pending, 'fills': ledger['fills'][-40:][::-1]}


# A lead smaller than one basis point is rounding, not a result.
MIN_LEAD = .0001


def promotion(ledger, control):
    """What must be true before anyone should even consider changing the main fund."""
    s = book.summary(ledger, control)
    n = s['sessions']
    c = s.get('comparison') or {}
    checks = [{'label': f'{MIN_FORWARD} forward sessions recorded', 'value': n, 'target': MIN_FORWARD, 'passed': n >= MIN_FORWARD},
              {'label': 'Ahead of its no-timing control', 'value': c.get('excess'), 'target': 0., 'passed': (c.get('excess') or 0) >= MIN_LEAD},
              {'label': 'Deepest drawdown shallower than 15%', 'value': s['max_drawdown'], 'target': -.15, 'passed': s['max_drawdown'] > -.15}]
    return {'eligible_for_review': all(x['passed'] for x in checks), 'checks': checks,
            'note': 'Passing does not prove skill. In the fund, timing already acts only as far as each rule has earned trust.'}


def trade_row(f):
    r = f['reason'] or {}
    return {'fill_id': f['id'], 'symbol': f['symbol'], 'side': f['side'], 'session': f['session'], 'intent_session': f['decided'], 'price': f['price'], 'notional': f['dollars'],
            'realized': f['realized'], 'weight_before': f['weight_before'], 'weight_after': f['weight_after'], 'strategy': r.get('strategy'),
            'reason': {k: r[k] for k in ('title', 'thesis_id', 'rule', 'probability', 'edge_bp', 'found', 'regime', 'recorded_at') if k in r}}


def past_row(r):
    return {'session': r['session'], 'equity': round(r['equity'], 2), 'complete': not r.get('incomplete') if 'complete' not in r else r['complete']}


def main_fund(store, family):
    """One unbroken account in the shape the site already reads: the frozen old record, then the live one."""
    state = store.get_state(funds.STATE+family)
    if not state or not state.get('last_session'):
        return None
    decided, valued = state['last_session'], None
    if family == 'alternative' and (valued := store.get_state(funds.VALUED)) and valued['base'] == decided:
        state = {**state, 'ledger': valued['ledger'], 'spy': valued['spy'], 'last_session': valued['through']}
    else:
        valued = None
    l, moved = state['ledger'], state['handover']
    frozen = store.get_state(f'{funds.JOURNAL}{family}:{moved}')['handover']
    old = (store.get_state(funds.OLD[family]) or {}).get('primary') or {}
    before = [t for t in frozen['primary']['trades'] if t['session'] <= moved]
    pending = l['pending'] or {'targets': {}, 'reasons': {}, 'session': None}
    now_ = book.weights(l)
    orders = {s: {'side': 'buy' if w > now_.get(s, 0.) else 'sell', 'session': pending['session'], 'target': w, 'now': now_.get(s, 0.), 'reason': pending['reasons'].get(s) or {}}
              for s, w in pending['targets'].items()}
    early = store.get_state(funds.PREOPEN+decided) if family == 'alternative' and not valued else None
    for s, o in ((early or {}).get('orders') or {}).items():
        orders[s] = {'side': 'buy', 'session': state['last_session'], 'target': o['size'], 'now': 0., 'reason': o['reason']}
    for s, r in ((early or {}).get('exits') or {}).items():
        orders[s] = {'side': 'sell', 'session': state['last_session'], 'target': 0., 'now': now_.get(s, 0.), 'reason': r}
    since = lambda rows: next((r['equity'] for r in rows if r['session'] == moved), None)
    grown = lambda first, last: last/first-1 if first and last else None
    out = {'family': family, 'version': state['version'], 'last_session': state['last_session'], 'updated_at': state['updated_at'], 'capital': l['capital'], 'cash': l['cash'], 'equity': l['equity'],
           'history': [past_row(r) for r in [*(r for r in frozen['primary']['history'] if r['session'] <= moved), *l['history'][1:]]],
           'positions': {s: {'qty': h['value']/h['price'], 'entry': h['basis']*h['price']/h['value'], 'mark': h['price'], 'mark_stale': s in l['unpriced'], 'entry_session': h['opened'],
                             'weight': now_[s], 'reason': h['reason'] or {}} for s, h in l['holdings'].items()},
           'pending': orders, 'trades': [*before, *(trade_row(f) for f in l['fills'])][-60:],
           'strategy': {'id': state['strategy'], **funds.STRATEGIES[state['strategy']]}, 'handover': moved,
           'strategies': [{**s, **funds.STRATEGIES[s['id']]} for s in state['strategies']],
           'since_handover': {'fund': grown(since(l['history']), l['equity']), 'spy': grown(since(state['spy']['history']) or state['spy']['history'][0]['equity'], state['spy']['equity']),
                              'old_rules': grown(since(old.get('history') or []), old.get('equity')), 'old_session': old.get('last_session'), 'sessions': len(l['history'])-1},
           'peak': l['peak'], 'fall': l['equity']/l['peak']-1, 'deepest': min(l.get('deepest', 0.), 0.),
           'guard': {**(state['guard'] or {}), 'limit': funds.LIMITS[family]['fall'], 'text': funds.LIMITS[family]['text']}, 'trial': state.get('trial'), 'paused': state.get('paused', False),
           # Closes valued from official prices while the fund waits for its next decision.
           'valued': {'decided': decided, 'sessions': [r['session'] for r in l['history'] if r['session'] > decided]} if valued else None,
           'notes': state.get('notes', []), 'gaps': state['gaps'], 'spy': {'capital': state['spy']['capital'], 'equity': state['spy']['equity'], 'last_session': state['last_session'],
                                                                          'history': [past_row(r) for r in [*(r for r in frozen['spy']['history'] if r['session'] < state['spy']['history'][0]['session']), *state['spy']['history']]]}}
    if family == 'alternative':
        limits = {'position': model.MAX_POSITION, 'industry': model.MAX_GROUP, 'positions': model.MAX_POSITIONS, 'needed': model.MIN_PROBABILITY, 'days': model.HORIZON}
        latest = early or next((e for g in state['ledger']['history'][-6:][::-1] if (e := store.get_state(funds.PREOPEN+g['session']))), None)
        limits.update(explore=model.MIN_EXPLORE, small=model.EXPLORE_SIZE, tests=model.MAX_EXPLORE)
        out.update(limits=limits, decisions=state.get('decisions', []), overnight={k: latest[k] for k in ('session', 'opens', 'recorded_at', 'read', 'seen')} | {'ordered': sorted(latest['orders']), 'exits': sorted(latest['exits'])} if latest else None)
    return out


def living(store):
    """Every idea the alt data fund holds or held, with its running thesis."""
    state, lab = store.get_state(funds.STATE+'alternative') or {}, alt.current(store) or {}
    bare = lambda rows: [{k: v for k, v in o.items() if k != 'entry_case'} for o in rows if o.get('id')]
    if not state.get('last_session'):
        return bare((lab.get('main') or {}).values()), lab.get('main_closed', [])
    return bare(state['open'].values()), [*(c for c in lab.get('main_closed', []) if c['closed'] <= state['handover']), *bare(state['closed'])]


def overview(store, now=None):
    now = now or datetime.now(timezone.utc)
    e, t, i = store.get_state(etf.STATE), alt.current(store), store.get_state(intraday.STATE)
    journal = store.get_state(etf.JOURNAL+e['last_session']) if e and e.get('last_session') else None
    out = {'generated_at': now.isoformat(), 'fixture': store.get_state('v5:fixture'), 'model': {'etf': engine.VERSION, 'thesis': model.VERSION, 'intraday': intraday.VERSION, 'adaptive': quant.VERSION},
           'feed': (store.get_state(feed.KEY) or {}).get('items', [])[:40], 'etf': None, 'thesis': None, 'intraday': None,
           'ownership': ownership.status(store), 'sessions': exchange.view(store)}
    # With v5 switched off the site goes back to the old funds, which never stopped.
    live = jobs.enabled()
    from .views import adaptive_fund
    out['funds'] = {**{family: main_fund(store, family) if live else None for family in funds.OLD}, 'adaptive': adaptive_fund(store) if live else None}
    # Why a fund has not moved yet, from the old record itself.
    out['waiting'] = {family: funds.ready(old := store.get_state(funds.OLD[family]), (old or {}).get('last_session')) for family, x in out['funds'].items() if live and x is None and family in funds.OLD}
    if e and e.get('last_session'):
        bench = e['ledgers']['equal-hold-v5']
        out['etf'] = {'last_session': e['last_session'], 'updated_at': e['updated_at'], 'since': e['created_at'], 'gaps': e['gaps'],
                      'decision': (journal or {}).get('decision'), 'trails': e.get('trails', {}), 'plans': (journal or {}).get('plans'),
                      'portfolios': {k: portfolio(l, bench if k != 'equal-hold-v5' else None, etf.PORTFOLIOS[k]) for k, l in e['ledgers'].items()},
                      'promotion': promotion(e['ledgers']['adaptive-etf-v5'], e['ledgers']['risk-balanced-v5'])}
    if t and t.get('last_session'):
        bench = t['ledgers'][alt.BENCHMARK]
        held, closed = living(store)
        out['thesis'] = {'last_session': t['last_session'], 'updated_at': t['updated_at'], 'since': t['created_at'], 'gaps': t['gaps'],
                         'portfolio': portfolio(t['ledgers'][alt.BOOK], bench, {'label': 'Thesis book', 'role': 'challenger',
                                                'policy': 'Buys only when the estimated edge probably covers costs. Every position carries a written exit.'}),
                         'benchmark': portfolio(bench, None, {'label': 'SPY hold', 'role': 'benchmark', 'policy': 'Bought once, never traded.'}),
                         'open': [{k: v for k, v in o.items() if k != 'entry_case'} for o in t['open'].values()], 'discoveries': t['discoveries'][-20:][::-1],
                         'main': held, 'main_closed': closed, 'recent': t['recent'], 'pending_outcomes': len(t['pending_outcomes'])}
    if i:
        out['intraday'] = {k: i.get(k) for k in ('equity', 'capital', 'session', 'updated_at', 'missed', 'orders')} | {
            'positions': [{'symbol': s, **p} for s, p in i['positions'].items()], 'trades': i['trades'][-30:][::-1],
            'marks': i['marks'], 'history': i['history'][-260:]}
    return out


def laboratory(store):
    t = alt.current(store)
    return {'report': store.get_state(etf.REPORT), 'sleeves': engine.SLEEVE_INFO, 'regimes': engine.REGIME_INFO,
            'trials': list(research_log.TRIALS), 'legacy_trials': research_log.legacy_trials(), 'total_trials': research_log.total_trials(),
            'beliefs': model.belief_table(t['beliefs']) if t else model.belief_table(model.initial_beliefs()),
            'outcomes': model.tally_view(t['tallies']) if t else {},
            'horizon': model.HORIZON}


def relationships(store):
    """What MiDAS has worked out about signals and each other, with every test it is running."""
    t = alt.current(store)
    beliefs = t['beliefs'] if t else model.initial_beliefs()
    rows = relations.table(beliefs)
    score, h = beliefs['scores'], relations.history()
    tiers = {}
    for r in rows.values():
        tiers[r['tier']] = tiers.get(r['tier'], 0)+1
    return {'rows': list(rows.values()), 'tiers': tiers, 'tested': len(rows), 'false_discovery_limit': relations.FALSE_DISCOVERY,
            'needs': {'cases': relations.MIN_CASES, 'companies': relations.MIN_COMPANIES, 'days': relations.MIN_DAYS},
            'live': {'events': beliefs['events'], 'effective': beliefs['effective'], 'scores': score, 'by_source': beliefs['by_source'],
                     'first_threshold': len(rows)/relations.FALSE_DISCOVERY,
                     'pending': len(t['pending_outcomes']) if t else 0, 'since': t['created_at'] if t else None},
            'history': {k: v for k, v in h.items() if k not in ('precision', 'shift', 'seen', 'placebo')} if h else None, 'history_weight': relations.HISTORY_WEIGHT,
            'learning': (t or {}).get('learning', [])[-260:], 'discoveries': (t or {}).get('discoveries', [])[::-1],
            'outcomes': model.tally_view(t['tallies']) if t else {}, 'horizon': model.HORIZON, 'version': model.VERSION}


def markers(store, symbol):
    """Every recorded simulated fill on this symbol, across portfolios, clearly labelled."""
    out = []
    for key in (etf.STATE, alt.STATE):
        state = store.get_state(key) or {}
        for name, l in (state.get('ledgers') or {}).items():
            for f in l['fills']:
                if f['symbol'] == symbol:
                    out.append({'portfolio': name, **{k: f[k] for k in ('id', 'side', 'session', 'decided', 'price', 'dollars', 'weight_before', 'weight_after', 'reason', 'realized')}})
    from ..experimental_funds import FAMILY_KEYS
    for family, key in FAMILY_KEYS.items():
        state = store.get_state(key) or {}
        main = store.get_state(funds.STATE+family) or {}
        for f in (main.get('ledger') or {}).get('fills', []):
            if f['symbol'] == symbol:
                out.append({'portfolio': family+'-primary', **{k: f[k] for k in ('id', 'side', 'session', 'decided', 'price', 'dollars', 'weight_before', 'weight_after', 'reason', 'realized')}})
        for f in (state.get('primary') or {}).get('trades', []):
            # After a handover the old rules only run as a control, so their later trades are not the fund's.
            if f.get('symbol') == symbol and f['session'] <= (main.get('handover') or '9999'):
                reason = f.get('reason') or {}
                out.append({'portfolio': family+'-primary', 'id': f['fill_id'][:24], 'side': f['side'], 'session': f['session'], 'decided': f['intent_session'],
                            'price': f['price'], 'dollars': f['notional'], 'reason': {'title': reason.get('title')}, 'raw_price': True})
    return sorted(out, key=lambda x: x['session'])


def market(store, symbol):
    row = store.get_state(etf.MARKET+symbol) or store.get_state(alt.CHART+symbol)
    return None if row is None else {**row, 'markers': markers(store, symbol)}


def main_trade(store, identity, symbol):
    """What the main alternative-data fund itself did on this event, before or after its handover."""
    new = main_fund(store, 'alternative')
    fund = new or (store.get_state(funds.OLD['alternative']) or {}).get('primary') or {}
    mine = lambda reason: reason and (reason.get('thesis_id') == identity or bool(reason.get('id')) and model.public_id(reason['id']) == identity)
    buy = next((x for x in fund.get('trades', []) if x['symbol'] == symbol and x['side'] == 'buy' and mine(x.get('reason'))), None)
    if not buy:
        return None
    sell = next((x for x in fund['trades'] if x['symbol'] == symbol and x['side'] == 'sell' and x['session'] > buy['session']), None)
    a, learned = (buy['reason'].get('assessment') or {}), bool(buy['reason'].get('thesis_id'))
    out = {'entry_session': buy['session'], 'entry_price': buy['price'], 'cost': buy['notional'], 'score': a.get('score'), 'exit': None, 'strategy': buy.get('strategy') or alt.BOOK if learned else 'event-points-v1',
           'rule': f'It closes after {model.HORIZON} sessions at the latest.' if learned else 'Bought under the old rules, so it is sold after 28 days unless a safety rule comes first.'}
    p = (fund.get('positions') or {}).get(symbol)
    if sell:
        out['exit'] = {'session': sell['session'], 'price': sell['price'], 'value': sell['notional'], 'reason': (sell.get('reason') or {}).get('title')}
    elif p and p['entry_session'] == buy['session']:
        out.update(value=p['qty']*p.get('mark', p['entry']), price=p.get('mark'), as_of=fund['last_session'])
    return out


def thesis_item(store, identity):
    t = store.get_state(alt.RECORD+identity) or store.get_state(funds.PREOPEN+'item:'+identity)
    if t is None:
        return None
    state = alt.current(store) or {}
    current = next((c for c in state.get('recent', []) if c['id'] == identity), {})
    held = next((o for o in (state.get('open') or {}).values() if o['id'] == identity), {})
    watched = next((o for rows in living(store) for o in rows if o['id'] == identity), {})
    ledger = (state.get('ledgers') or {}).get(alt.BOOK) or {'holdings': {}, 'fills': []}
    holding = ledger['holdings'].get(t['symbol']) if held else None
    follow = watched or held
    return {**t, 'updates': follow.get('updates') or current.get('updates') or [], 'now': follow.get('now'), 'main': main_trade(store, identity, t['symbol']), 'sessions_held': held.get('sessions_held'),
            'position': {k: holding.get(k) for k in ('value', 'basis', 'opened', 'entry_price', 'price')} if holding else None,
            'fills': [{k: f[k] for k in ('side', 'session', 'price', 'dollars', 'reason', 'realized')} for f in ledger['fills'] if f['symbol'] == t['symbol'] and (f['reason'] or {}).get('thesis_id') == identity],
            'status': current.get('status'), 'outcomes': current.get('outcomes', {}), 'closed_because': current.get('closed_because'),
            'relative_return': current.get('relative_return'), 'has_chart': store.get_state(alt.CHART+t['symbol']) is not None}
