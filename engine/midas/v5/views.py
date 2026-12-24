"""Read models for the Adaptive Quant fund, the Balanced ETF fund's risk, and the alternative data sources.

Everything here comes from recorded state. Nothing is fetched, and nothing is decided.
"""
from datetime import date, timedelta
import numpy as np
from . import adaptive, alt_study, announced, etf_runtime as etf, funds, intraday_study, ledger as book, ownership, quant as q, relations, sleeve, thesis as model, thesis_runtime as alt

WINDOW = 120
STAGE_ORDER = {'trade': 0, 'setup': 1, 'followed': 2, 'close': 3, 'under_way': 4, 'quiet': 5}


# ---------- Adaptive Quant ----------

def orders(l, now_):
    p = l['pending'] or {'targets': {}, 'reasons': {}, 'session': None}
    return {s: {'side': 'buy' if w > now_.get(s, 0.) else 'sell', 'session': p['session'], 'target': w, 'now': now_.get(s, 0.), 'reason': p['reasons'].get(s) or {}} for s, w in p['targets'].items()}


def adaptive_fund(store):
    """The fund in the shape every fund page reads, plus where each ETF stands. None before its first close."""
    from .presentation import curve, exposure_matched, past_row, trade_row
    state = store.get_state(adaptive.STATE)
    if not state or not state.get('last_session'):
        return None
    l, every, spy = (state['ledgers'][k] for k in (adaptive.FUND, adaptive.EVERY, adaptive.SPY))
    journal = store.get_state(adaptive.JOURNAL+state['last_session']) or {'cells': {}, 'features': {}}
    now_, open_ = book.weights(l), state['open']
    cells = journal['cells']
    assets = []
    for s in q.UNIVERSE:
        mine = sorted((c for c in cells.values() if c['symbol'] == s), key=lambda c: (STAGE_ORDER[c['stage']], -c['probability']))
        if mine:
            assets.append({'symbol': s, 'regime': state['regimes'].get(s), 'features': journal['features'].get(s), 'held': now_.get(s, 0.),
                           'strategies': [{'strategy': c['strategy'], 'stage': c['stage'], 'probability': c['probability'], 'edge': c['edge'], 'gap': c['gap'],
                                           'missing': sum(r['passed'] is not True for r in c['conditions']), 'refused': (c.get('trade') or {}).get('refused')} for c in mine]})
    items = {s: {**o, 'now': (state['shadows'].get(o['cell']) or {}).get('now')} for s, o in open_.items()}
    first = {x['session'] for x in l['history']}
    return {'family': 'adaptive', 'version': state['version'], 'since': state['since'], 'last_session': state['last_session'], 'updated_at': state['updated_at'], 'capital': l['capital'], 'cash': l['cash'], 'equity': l['equity'],
            'history': [past_row(r) for r in l['history']], 'every': {'equity': every['equity'], 'history': [past_row(r) for r in every['history'] if r['session'] in first]},
            'spy': {'capital': spy['capital'], 'equity': spy['equity'], 'last_session': state['last_session'], 'history': [past_row(r) for r in spy['history']]},
            'matched': exposure_matched(l, spy), 'curve': curve(l),
            'positions': {s: {'qty': h['value']/h['price'], 'entry': h['basis']*h['price']/h['value'], 'mark': h['price'], 'mark_stale': s in l['unpriced'], 'entry_session': h['opened'],
                              'weight': now_[s], 'reason': h['reason'] or {}} for s, h in l['holdings'].items()},
            'pending': orders(l, now_), 'trades': [trade_row(f) for f in l['fills'][-60:]], 'open': items, 'assets': assets, 'decisions': state['decisions'][:40], 'closed': state['closed'][-60:][::-1],
            'live': {'trades': state['live']['trades'], 'following': len(state['shadows']), 'voice': state['voice'], 'check': state['check']}, 'learning': state['learning'][-1:], 'peak': l['peak'],
            'fall': l['equity']/l['peak']-1, 'scale': state['scale'], 'limits': q.LIMITS, 'sameday': {**state['sameday'], 'label': sleeve.STAGES[state['sameday']['stage']], 'needs': sleeve.SESSIONS, 'most': sleeve.FULL, 'study': intraday_study.progress(store)},
            'gaps': state['gaps'], 'missing': state['missing'], 'strategies': q.STRATEGIES, 'regimes': q.REGIMES, 'names': q.NAMES, 'tested': headline()}


def headline():
    """The one historical result that must be seen beside the fund."""
    past = adaptive.history()
    return {k: past['fund']['chosen'][k] for k in ('years', 'fund', 'spy', 'same_exposure')} | {'trades': past['trades'], 'first': past['first']}


def quant_symbol(store, symbol):
    """Everything the page needs to teach one ETF: prices, lines, rules, fills and similar moments."""
    chart = store.get_state(adaptive.CHART+symbol)
    if chart is None:
        return None
    state = store.get_state(adaptive.STATE)
    journal = store.get_state(adaptive.JOURNAL+state['last_session']) or {'cells': {}, 'features': {}}
    keep = lambda t: t['symbol'] == symbol
    past = adaptive.history()
    return {**chart, 'name': q.NAMES[symbol], 'regime_now': state['regimes'].get(symbol), 'features': [{'key': k, 'label': v} for k, v in q.FEATURES],
            'values': journal['features'].get(symbol), 'cells': {c['strategy']: {k: v for k, v in c.items() if k != 'opinions'} | {'opinions': {k: v[0] for k, v in c['opinions'].items()}} for c in journal['cells'].values() if keep(c)},
            'fills': [{k: f[k] for k in ('id', 'side', 'session', 'decided', 'price', 'dollars', 'weight_after', 'reason', 'realized')} for f in state['ledgers'][adaptive.FUND]['fills'] if keep(f)],
            'closed': [t for t in state['closed'] if keep(t)][-30:][::-1], 'history': {k: past['strategies'][k] for k in q.KEYS}, 'similar': store.get_state(adaptive.SIMILAR+symbol),
            'strategies': q.STRATEGIES, 'regimes': q.REGIMES, 'regime_test': past['regimes'], 'voice': state['voice'], 'similar_test': past['similar'], 'series': past['series'][symbol]}


def quant_research():
    """The fifty-year study, as shipped."""
    past = adaptive.history()
    return {k: past[k] for k in ('version', 'built', 'trades', 'first', 'strategies', 'views', 'regimes', 'similar', 'fund', 'series') if k in past}


# ---------- Balanced ETF ----------

def balance(store):
    """How the five holdings move together, and how much of the fund's swings each one causes. From saved closes."""
    fund = store.get_state(funds.STATE+'quant')
    rows = {s: store.get_state(etf.MARKET+s) for s in etf.engine.UNIVERSE}
    if any(v is None for v in rows.values()):
        return None
    shared = sorted(set.intersection(*(set(v['dates']) for v in rows.values())))[-WINDOW-1:]
    if len(shared) < 40:
        return None
    closes = np.array([[dict(zip(v['dates'], v['close']))[d] for d in shared] for v in rows.values()])
    r = np.diff(np.log(closes), axis=1)
    cov, corr, names = np.cov(r)*252, np.corrcoef(r), list(rows)
    held = book.weights(fund['ledger']) if fund and fund.get('last_session') else {}
    w = np.array([held.get(s, 0.) for s in names])
    total = float(w@cov@w)
    # The same money in only one of them, for scale.
    return etf.clean({'symbols': names, 'from': shared[0], 'to': shared[-1], 'days': len(shared)-1, 'volatility': list(np.sqrt(np.diag(cov))), 'correlation': [list(v) for v in corr], 'weights': list(w),
                      'risk': list(w*(cov@w)/total) if total > 0 else None, 'fund_volatility': total**.5, 'spy_volatility': float(np.sqrt(cov[0, 0])), 'undiversified': float(w@np.sqrt(np.diag(cov)))}, 4)


# ---------- Alternative data ----------

SOURCES = {'SEC Form 4': ('Insider purchases', 'When a company\'s own managers and directors buy its shares. Filed within two working days.'),
           'USAspending': ('Federal contracts', 'New government money awarded to listed companies. Defence awards appear about 90 days late.'),
           'Congressional disclosures': ('Lawmakers\' trades', 'Purchases by members of Congress. Filed up to 45 days late.'),
           'SEC 13D': ('New large owners', 'Someone passed 5% of a company and may want a say in it.'),
           'SEC 8-K': ('Company reports', 'News a company must report within four working days, such as deals, new managers or trouble.'),
           'Defense contract announcements': ('Defence announcements', 'The Pentagon\'s daily list of large contracts. Months faster than the full spending data.'),
           'SAM.gov award notices': ('Award notices', 'The government\'s own daily list of newly awarded contracts, defence included.'),
           'Issuer press releases': ('Company press releases', 'Contract news published by the companies themselves.')}
FINE = {'ok', 'completed', 'partial', 'empty', 'cached', 'not_modified'}


def answer(reports):
    """One verdict for a source with several official routes: it works if any of them does."""
    fine = [r for r in reports if r.get('status') in FINE]
    best = max(fine or reports, key=lambda r: r.get('checked_at') or r.get('last_success_at') or '', default={})
    out = {'status': 'working' if fine else 'problem' if best.get('status') else 'not_reported', 'detail': best.get('status'), 'why': None,
           'checked_at': best.get('checked_at') or best.get('last_success_at'), 'last_answer': max((r['last_success_at'] for r in reports if r.get('last_success_at')), default=None)}
    if out['status'] == 'problem':
        code = best.get('http_status')
        if code == 403:
            out.update(status='refused', why='Its website refuses automated readers. MiDAS respects that and asks again later.')
        elif code == 429:
            out['why'] = 'It limits how often it can be asked. MiDAS is waiting before it asks again.'
        elif code == 401 or best.get('status') == 'setup_required':
            out['why'] = 'It needs a free access key that works.'
        elif best.get('newest_notice'):
            out['why'] = 'It has published nothing new for several days.'
        else:
            out['why'] = 'It did not give a usable answer at the last check. MiDAS keeps asking.'
    return out


def sources(store):
    """What each source collects, whether it answered, and whether anything it found has mattered."""
    from ..early_contracts import DOD, KEY
    old = store.get_state(funds.OLD['alternative']) or {}
    scanned, early = old.get('sources') or {}, (store.get_state(KEY) or {}).get('sources') or {}
    lab = alt.current(store) or alt.initial()
    fund = store.get_state(funds.STATE+'alternative') or {}
    tallies, table = model.tally_view(lab['tallies']), relations.table(lab['beliefs'])
    held = {}
    for i in (fund.get('open') or {}).values():
        name = DOD if announced.mine(i.get('id')) else i.get('source')
        held[name] = held.get(name, 0)+1
    out = []
    for key, (label, plain) in SOURCES.items():
        reports = [v for k, v in early.items() if k.startswith(key)] or [scanned.get(key) or {}]
        if key == ownership.SOURCE:
            own = ownership.status(store) or {}
            reports = [{'status': own.get('status'), 'checked_at': own.get('checked_at'), 'count': (own.get('last') or {}).get('read')}]
        seen, short = lab['beliefs']['by_source'].get(key) or {}, relations.SHORT.get(key)
        # Pentagon announcements are judged as contracts, and shown under their own name.
        early_one = key == DOD
        recent = [c for c in lab['recent'] if announced.mine(c['id']) == early_one and (early_one or c['source'] == key)] if key in (DOD, announced.SOURCE) else [c for c in lab['recent'] if c['source'] == key]
        month = tallies.get('source:announced', {}).get('20') if early_one else (tallies.get('source:'+key) or tallies.get(key) or {}).get('20')
        tiers = [r['tier'] for k, r in table.items() if short and k.startswith(f'signal:{short}:')]
        verdict = answer(reports)
        if early_one and verdict['status'] == 'refused':
            verdict['why'] = 'The Pentagon\'s website refuses automated readers. MiDAS respects that and asks once a day. Until it opens, defence awards arrive through Award notices and, 90 days later, through Federal contracts.'
        out.append({'key': key, 'label': label, 'plain': plain, **verdict,
                    'latest_list': next((r['latest_list'] for r in reports if r.get('latest_list')), None), 'found': sum(r.get('count', r.get('observations')) or 0 for r in reports), 'recent': len(recent),
                    'learned': (month or {}).get('events', 0) if early_one else seen.get('events', 0), 'result': month, 'held': held.get(key, 0), 'trades': early_one or key in model.TRADEABLE,
                    'counts': 'supported' if 'supported' in tiers else 'possible' if 'possible' in tiers else 'unproven' if short or early_one else 'context'})
    return out


def connections(store, limit=12):
    """Companies where different kinds of records appeared close together, newest and richest first."""
    lab, fund = alt.current(store) or alt.initial(), store.get_state(funds.STATE+'alternative') or {}
    last = lab.get('last_session')
    if not last:
        return {'companies': [], 'singles': 0, 'window': relations.WINDOW_DAYS}
    since = (date.fromisoformat(last)-timedelta(days=relations.WINDOW_DAYS)).isoformat()
    table, known, out, singles = relations.table(lab['beliefs']), {c['id'] for c in lab['recent']}, [], 0
    for symbol, rows in lab['companies'].items():
        rows = sorted((r for r in rows if r['public'] >= since), key=lambda r: (r['acted'] or r['public'], r['id']))
        if len({r['source'] for r in rows}) < 2:
            singles += bool(rows)
            continue
        ties = []
        for n, a in enumerate(rows):
            for b in rows[n+1:]:
                x = relations.link(a, b)
                if x['pair'] and not any((t['a_source'], t['b_source'], t['kind']) == (a['source'], b['source'], x['kind']) for t in ties):
                    row = table.get('pair:'+x['pair']) or {}
                    ties.append({'a': a['id'], 'b': b['id'], 'a_source': a['source'], 'b_source': b['source'], 'kind': x['kind'], 'gap_days': x['gap_days'], 'why': x['why'],
                                 'tier': 'same' if x['kind'] == 'same_information' else row.get('tier', 'unproven')})
        ties = ties[:6]
        used = {x for t in ties for x in (t['a'], t['b'])}
        spare = [r for r in rows if r['id'] not in used]
        shown = [r for r in rows if r['id'] in used or r in spare[-max(1, 8-len(used)):]]
        out.append({'symbol': symbol, 'held': symbol in (fund.get('open') or {}), 'ties': ties, 'latest': max(r['public'] for r in rows),
                    'records': [{'id': r['id'], 'source': r['source'], 'acted': r['acted'], 'public': r['public'], 'text': model.describe(r['source'], r['amount'], r['distress'], r['items']).replace('Another insider', 'Insider'),
                                 'distress': r['distress'], 'opens': r['id'] in known} for r in shown]})
    out.sort(key=lambda c: (len({r['source'] for r in c['records']}), c['latest']), reverse=True)
    return {'companies': out[:limit], 'singles': singles, 'total': len(out), 'window': relations.WINDOW_DAYS, 'to': last}


def signals(store):
    """The alternative data fund's sources, connections, past study and its live test of large insider purchases."""
    lab = alt.current(store) or alt.initial()
    tallies = model.tally_view(lab['tallies'])
    rows = [c for c in lab['recent'] if c.get('large')]
    pending = set(lab['pending_outcomes'])
    return {'sources': sources(store), 'connections': connections(store), 'study': alt_study.load(),
            'large': {'from': model.LARGE, 'live': tallies.get('large_insider', {}), 'recent': rows[:12], 'waiting': sum(c['id'] in pending for c in rows)},
            'tracks': {k: {'label': v, 'live': tallies.get('track:'+k, {})} for k, v in model.TRACKS.items()}, 'horizon': model.HORIZON, 'version': model.VERSION, 'carried': lab.get('carried'),
            'limits': {'full': model.MIN_PROBABILITY, 'explore': model.MIN_EXPLORE, 'large': model.MIN_LARGE, 'size': model.EXPLORE_SIZE, 'most': model.MAX_EXPLORE, 'per_source': model.MAX_PER_SOURCE}}
