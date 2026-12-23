"""Bounded read models for the dashboard. Reads recorded state; computes no signals."""
from datetime import datetime, timezone
from . import engine, relations, etf_runtime as etf, thesis as model, thesis_runtime as alt, intraday, ownership, feed, research_log, ledger as book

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
            'note': 'Passing opens a human review. It does not prove skill and never changes a fund by itself.'}


def overview(store, now=None):
    now = now or datetime.now(timezone.utc)
    e, t, i = store.get_state(etf.STATE), store.get_state(alt.STATE), store.get_state(intraday.STATE)
    journal = store.get_state(etf.JOURNAL+e['last_session']) if e and e.get('last_session') else None
    out = {'generated_at': now.isoformat(), 'fixture': store.get_state('v5:fixture'), 'model': {'etf': engine.VERSION, 'thesis': model.VERSION, 'intraday': intraday.VERSION},
           'feed': (store.get_state(feed.KEY) or {}).get('items', [])[:40], 'etf': None, 'thesis': None, 'intraday': None,
           'ownership': ownership.status(store)}
    if e and e.get('last_session'):
        bench = e['ledgers']['equal-hold-v5']
        out['etf'] = {'last_session': e['last_session'], 'updated_at': e['updated_at'], 'since': e['created_at'], 'gaps': e['gaps'],
                      'decision': (journal or {}).get('decision'), 'trails': e.get('trails', {}), 'plans': (journal or {}).get('plans'),
                      'portfolios': {k: portfolio(l, bench if k != 'equal-hold-v5' else None, etf.PORTFOLIOS[k]) for k, l in e['ledgers'].items()},
                      'promotion': promotion(e['ledgers']['adaptive-etf-v5'], e['ledgers']['risk-balanced-v5'])}
    if t and t.get('last_session'):
        bench = t['ledgers'][alt.BENCHMARK]
        out['thesis'] = {'last_session': t['last_session'], 'updated_at': t['updated_at'], 'since': t['created_at'], 'gaps': t['gaps'],
                         'portfolio': portfolio(t['ledgers'][alt.BOOK], bench, {'label': 'Thesis book', 'role': 'challenger',
                                                'policy': 'Buys only when the estimated edge probably covers costs. Every position carries a written exit.'}),
                         'benchmark': portfolio(bench, None, {'label': 'SPY hold', 'role': 'benchmark', 'policy': 'Bought once, never traded.'}),
                         'open': [{k: v for k, v in o.items() if k != 'entry_case'} for o in t['open'].values()], 'discoveries': t['discoveries'][-20:][::-1],
                         'main': [{k: v for k, v in o.items() if k != 'entry_case'} for o in t.get('main', {}).values()],
                         'main_closed': t.get('main_closed', []), 'recent': t['recent'], 'pending_outcomes': len(t['pending_outcomes'])}
    if i:
        out['intraday'] = {k: i.get(k) for k in ('equity', 'capital', 'session', 'updated_at', 'missed', 'orders')} | {
            'positions': [{'symbol': s, **p} for s, p in i['positions'].items()], 'trades': i['trades'][-30:][::-1],
            'marks': i['marks'], 'history': i['history'][-260:]}
    return out


def laboratory(store):
    t = store.get_state(alt.STATE)
    return {'report': store.get_state(etf.REPORT), 'sleeves': engine.SLEEVE_INFO, 'regimes': engine.REGIME_INFO,
            'trials': list(research_log.TRIALS), 'legacy_trials': research_log.legacy_trials(), 'total_trials': research_log.total_trials(),
            'beliefs': model.belief_table(t['beliefs']) if t else model.belief_table(model.initial_beliefs()),
            'outcomes': model.tally_view(t['tallies']) if t else {},
            'horizon': model.HORIZON}


def relationships(store):
    """What MiDAS has worked out about signals and each other, with every test it is running."""
    t = store.get_state(alt.STATE)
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
        for f in (state.get('primary') or {}).get('trades', []):
            if f.get('symbol') == symbol:
                reason = f.get('reason') or {}
                out.append({'portfolio': family+'-primary', 'id': f['fill_id'][:24], 'side': f['side'], 'session': f['session'], 'decided': f['intent_session'],
                            'price': f['price'], 'dollars': f['notional'], 'reason': {'title': reason.get('title')}, 'raw_price': True})
    return sorted(out, key=lambda x: x['session'])


def market(store, symbol):
    row = store.get_state(etf.MARKET+symbol) or store.get_state(alt.CHART+symbol)
    return None if row is None else {**row, 'markers': markers(store, symbol)}


def main_trade(store, identity, symbol):
    """What the main alternative-data fund itself did on this event, by its own rules."""
    from ..experimental_funds import FAMILY_KEYS
    fund = (store.get_state(FAMILY_KEYS['alternative']) or {}).get('primary') or {}
    mine = lambda reason: reason and model.public_id(reason.get('id')) == identity
    p = (fund.get('positions') or {}).get(symbol)
    buy = next((x for x in fund.get('trades', []) if x['symbol'] == symbol and x['side'] == 'buy' and mine(x.get('reason'))), None)
    if not buy:
        return None
    sell = next((x for x in fund['trades'] if x['symbol'] == symbol and x['side'] == 'sell' and x['session'] > buy['session']), None)
    a = (buy['reason'].get('assessment') or {})
    out = {'entry_session': buy['session'], 'entry_price': buy['price'], 'cost': buy['notional'], 'score': a.get('score'), 'exit': None,
           'rule': 'Your fund holds for 28 days, then sells.'}
    if sell:
        out['exit'] = {'session': sell['session'], 'price': sell['price'], 'value': sell['notional'], 'reason': (sell.get('reason') or {}).get('title')}
    elif p and mine(p.get('reason')):
        out.update(value=p['qty']*p.get('mark', p['entry']), price=p.get('mark'), as_of=p.get('mark_session'))
    return out


def thesis_item(store, identity):
    t = store.get_state(alt.RECORD+identity)
    if t is None:
        return None
    state = store.get_state(alt.STATE) or {}
    current = next((c for c in state.get('recent', []) if c['id'] == identity), {})
    held = next((o for o in (state.get('open') or {}).values() if o['id'] == identity), {})
    watched = next((o for o in [*(state.get('main') or {}).values(), *(state.get('main_closed') or [])] if o['id'] == identity), {})
    ledger = (state.get('ledgers') or {}).get(alt.BOOK) or {'holdings': {}, 'fills': []}
    holding = ledger['holdings'].get(t['symbol']) if held else None
    follow = held or watched
    return {**t, 'updates': follow.get('updates') or current.get('updates') or [], 'now': follow.get('now'), 'main': main_trade(store, identity, t['symbol']), 'sessions_held': held.get('sessions_held'),
            'position': {k: holding.get(k) for k in ('value', 'basis', 'opened', 'entry_price', 'price')} if holding else None,
            'fills': [{k: f[k] for k in ('side', 'session', 'price', 'dollars', 'reason', 'realized')} for f in ledger['fills'] if f['symbol'] == t['symbol'] and (f['reason'] or {}).get('thesis_id') == identity],
            'status': current.get('status'), 'outcomes': current.get('outcomes', {}), 'closed_because': current.get('closed_because'),
            'relative_return': current.get('relative_return'), 'has_chart': store.get_state(alt.CHART+t['symbol']) is not None}
