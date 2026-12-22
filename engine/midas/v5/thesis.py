"""Evidence-weighted theses for company events (``thesis-v5``).

The v1/v2 models add points until 75/100 means "buy". Points cannot say how
much an event might be worth, how sure we are, or what would prove us wrong.
This model answers in the units that matter: expected return versus SPY over
20 sessions, in basis points, with an uncertainty that only evidence can shrink.

    edge = sum(factor x belief)          beliefs start as weak, literature-sized
    decision uses P(edge > cost)         priors and are updated by Bayesian linear
                                         regression on EVERY resolved event,
                                         including the ones that were rejected.
"""
from datetime import date, datetime
from hashlib import sha256
from math import isfinite, log10, sqrt
import json
import re
import numpy as np
from .stats import phi

VERSION = 'thesis-v5'
HORIZON = 20
COST_BP = 20.
MIN_PROBABILITY = .70
MAX_POSITION = .05
MAX_POSITIONS = 10
MAX_GROUP = .15
MAX_AGE_HOURS = 72
MIN_OBSERVED_FACTORS = .6
PRIOR_SD_BP = 60.
RESIDUAL_BP = 900.
DISTRESS = {'1.03': 'bankruptcy or receivership', '2.04': 'accelerated debt obligation',
            '3.01': 'delisting notice', '4.02': 'prior financials no longer reliable'}
# (key, prior mean in bp when the factor is fully present, label, meaning)
FACTORS = {
    'SEC Form 4': (
        # Published opportunistic trades earned about 82 bp a month and routine ones about zero
        # (Cohen, Malloy and Pomorski 2012). We cannot tell them apart up front, so start near a third.
        ('base', 25., 'An insider bought', 'Open-market purchases have carried more information than sales, mostly when they are not routine.'),
        ('size', 40., 'Size of the purchase', 'Log scale from $25 thousand to $10 million.'),
        ('seniority', 20., 'Who bought', 'Chief executive or finance chief 1.0, other officers 0.7, directors 0.5, large owners 0.2.'),
        ('cluster', 60., 'Several insiders buying', 'Distinct other reporting owners with verified purchases in 14 days.'),
        ('delay', -30., 'Slow disclosure', 'Days from trade to filing plus days since filing, against ten.'),
        ('priced_in', -60., 'Already moved', 'Recent gain over SPY measured against the stock\'s own normal noise.')),
    'USAspending': (
        ('base', 0., 'A contract was funded', 'No assumed edge: spending data is public and often lags the announcement.'),
        ('materiality', 70., 'Size against revenue', 'New obligation divided by filed annual revenue, log scale from 0.1% to 10%.'),
        ('corroboration', 30., 'Independent support', 'A separate official positive event observed within 14 days.'),
        ('delay', -20., 'Stale record', 'Days since the contract action, against thirty.'),
        ('priced_in', -50., 'Already moved', 'Recent gain over SPY measured against the stock\'s own normal noise.')),
    'Congressional disclosures': (
        ('base', 0., 'A lawmaker reported buying', 'No assumed edge. Disclosures can lag trades by 45 days.'),
        ('size', 0., 'Reported size', 'Lower bound of the reported range.'),
        ('delay', 0., 'Disclosure lag', 'Days from trade to disclosure, against 45.')),
    'SEC 13D': (
        # The price jump around a 13D averages about 7%, but starts before the filing, and there is
        # no clear drift afterwards (Brav, Jiang, Partnoy and Thomas 2008). We see it a day late, so start at zero.
        ('base', 0., 'A large owner appeared', 'No assumed edge: the usual jump comes before or on the filing day.'),
        ('stake', 20., 'Size of the stake', 'From 5% of the company to 20%.'),
        ('delay', -20., 'Slow disclosure', 'Days since the owner passed 5%, against ten.'),
        ('priced_in', -40., 'Already moved', 'Recent gain over SPY measured against the stock\'s own normal noise.')),
    'SEC 8-K': (
        ('base', 0., 'A material event was filed', 'No assumed direction.'),
        ('distress', -100., 'Distress item', 'Bankruptcy, acceleration, delisting or unreliable financials.'),
        ('priced_in', 0., 'Already moved', 'Recent gain over SPY measured against the stock\'s own normal noise.')),
}
TRADEABLE = {'SEC Form 4', 'USAspending'}
REQUIRED = {'SEC Form 4': ('size', 'priced_in'), 'USAspending': ('materiality', 'priced_in')}
SKEPTICISM = {
    'SEC Form 4': 'Insiders buy for reasons other than value, and small filings are widely followed within hours.',
    'USAspending': 'An obligation is not revenue, may have been announced earlier, and may already be in guidance.',
    'Congressional disclosures': 'The trade is old by the time it is public and the reason for it is unknown.',
    'SEC 13D': 'The filing is public to everyone at once, and many of these owners never change anything.',
    'SEC 8-K': 'The filing category does not say whether the news is good.'}


def public_id(signal_id):
    """Short id safe for storage keys and links. Long ids differ only at the end, so they are hashed, never cut."""
    text = str(signal_id)
    if re.fullmatch(r'[A-Za-z0-9:._-]{1,90}', text) and text.strip('.'):
        return text
    return re.sub(r'[^A-Za-z0-9:._-]', '-', text)[:60]+'-'+sha256(text.encode()).hexdigest()[:20]


def finite(x):
    return type(x) in (int, float) and isfinite(x)


def clip(x):
    return max(0., min(1., float(x)))


def days(a, b):
    try:
        return (date.fromisoformat(a[:10])-date.fromisoformat(b[:10])).days
    except (TypeError, ValueError):
        return None


def log_scale(value, low, high):
    return clip((log10(value)-log10(low))/(log10(high)-log10(low))) if finite(value) and value > 0 else None


def reaction(signal):
    """Five-session move against SPY, in units of the stock's own five-session noise."""
    m = signal.get('market_context') or {}
    move, vol = m.get('relative_five_session_move'), m.get('annualized_volatility_20')
    if not finite(move) or not finite(vol) or vol <= 0:
        return None
    return {'relative_move': move, 'normal_move': vol*sqrt(5/252), 'z': move/(vol*sqrt(5/252))}


def seniority(signal):
    best = None
    for o in signal.get('reporting_owners') or []:
        if not isinstance(o, dict):
            continue
        title = str(o.get('officer_title') or '').lower()
        chief = o.get('officer') and any(t in title for t in ('ceo', 'chief executive', 'cfo', 'chief financial'))
        value = 1. if chief else .7 if o.get('officer') else .5 if o.get('director') else .2
        best = value if best is None else max(best, value)
    return best


def factors(signal, session):
    """Point-in-time factor values in [0, 1]. Unknown stays None and is disclosed."""
    source = signal.get('source')
    if source not in FACTORS:
        return {}
    assessment = signal.get('source_assessment') or {}
    context = assessment.get('context') or {}
    move = reaction(signal)
    priced = clip(move['z']/2) if move else None
    amount = signal.get('amount')
    age = days(session, signal.get('publication_date') or signal.get('event_date'))
    if source == 'SEC Form 4':
        trades = [days(session, d) for d in signal.get('transaction_dates') or []]
        trades = [d for d in trades if d is not None and d >= 0]
        others = context.get('distinct_other_owners')
        return {'base': 1., 'size': log_scale(amount, 25_000, 10_000_000), 'seniority': seniority(signal),
                'cluster': clip(others/3) if finite(others) and others > 0 else 0. if others == 0 else None,
                'delay': clip(max(trades)/10) if trades else clip(age/10) if age is not None and age >= 0 else None,
                'priced_in': priced}
    if source == 'SEC 13D':
        stake = signal.get('stake_percent')
        crossed = [days(session, d) for d in signal.get('transaction_dates') or []]
        crossed = [d for d in crossed if d is not None and d >= 0]
        return {'base': 1., 'stake': clip((stake-5)/15) if finite(stake) else None,
                'delay': clip(max(crossed)/10) if crossed else None, 'priced_in': priced}
    if source == 'USAspending':
        revenue = (((signal.get('fundamentals') or {}).get('facts') or {}).get('revenue') or {}).get('value')
        ratio = amount/revenue if finite(amount) and finite(revenue) and revenue > 0 else None
        return {'base': 1., 'materiality': log_scale(ratio, .001, .10) if ratio else None,
                'corroboration': 1. if context.get('corroborating_sources') else 0.,
                'delay': clip(age/30) if age is not None and age >= 0 else None, 'priced_in': priced}
    if source == 'SEC 8-K':
        items = set(signal.get('items') or [])
        return {'base': 1., 'distress': 1. if items & set(DISTRESS) else 0., 'priced_in': priced}
    lag = days(signal.get('publication_date') or '', (signal.get('transaction_dates') or [''])[0])
    return {'base': 1., 'size': log_scale(amount, 1_000, 1_000_000), 'delay': clip(lag/45) if lag is not None and lag >= 0 else None}


# ---------- learning ----------

def initial_beliefs():
    out = {}
    for source, rows in FACTORS.items():
        k = len(rows)
        out[source] = {'keys': [r[0] for r in rows], 'precision': (np.eye(k)/PRIOR_SD_BP**2).tolist(),
                       'shift': [r[1]/PRIOR_SD_BP**2 for r in rows], 'events': 0, 'effective': 0.}
    return out


def solve(belief):
    precision = np.array(belief['precision'])
    covariance = np.linalg.inv(precision)
    return covariance@np.array(belief['shift']), covariance


def vector(source, values):
    """Missing factors enter as zero for the estimate; their absence is reported separately."""
    return np.array([values.get(r[0]) if values.get(r[0]) is not None else 0. for r in FACTORS[source]])


def fresh_share(previous, session):
    """Share of a 20-session outcome not already covered by the company's last one."""
    try:
        return clip(np.busday_count(previous, session)/HORIZON) if previous else 1.
    except ValueError:
        return 1.


def learn(beliefs, rows):
    """Exact conjugate update, discounted for shared outcomes.

    Companies decided the same day on the same source share one market shock, so k
    of them count as sqrt(k). Filings about one company within 20 sessions share
    most of the same return, so together they count only for the new part of it.
    """
    crowd = {}
    for r in rows:
        crowd.setdefault((r['decision_session'], r['source']), []).append(r)
    for (session, source), group in sorted(crowd.items()):
        if source not in beliefs:
            continue
        b = beliefs[source]
        last = b.setdefault('last', {})
        names = [r.get('symbol') or f'event-{i}' for i, r in enumerate(group)]
        shares = {n: fresh_share(last.get(n), session) for n in names}
        precision, shift = np.array(b['precision']), np.array(b['shift'])
        for name, r in zip(names, group):
            weight = shares[name]/names.count(name)/sqrt(len(shares))
            x = vector(source, r['factors'])
            noise = max(RESIDUAL_BP*.5, r.get('noise_bp') or RESIDUAL_BP)
            y = max(-3*noise, min(3*noise, r['excess_return']*1e4))
            precision += weight*np.outer(x, x)/noise**2
            shift += weight*x*y/noise**2
            b['events'] += 1
            b['effective'] += weight
        b['precision'], b['shift'] = precision.tolist(), shift.tolist()
        last.update({r['symbol']: session for r in group if r.get('symbol')})
        b['last'] = {k: v for k, v in last.items() if fresh_share(v, session) < 1}
    return beliefs


def belief_table(beliefs):
    out = {}
    for source, rows in FACTORS.items():
        mean, covariance = solve(beliefs[source])
        out[source] = {'events': beliefs[source]['events'], 'effective_events': beliefs[source]['effective'],
                       'tradeable': source in TRADEABLE,
                       'factors': [{'key': k, 'label': label, 'meaning': meaning, 'prior_bp': prior, 'prior_sd_bp': PRIOR_SD_BP,
                                    'belief_bp': float(mean[i]), 'uncertainty_bp': float(sqrt(covariance[i, i])),
                                    'learned_share': float(1-covariance[i, i]/PRIOR_SD_BP**2)}
                                   for i, (k, prior, label, meaning) in enumerate(rows)]}
    return out


# ---------- decisions ----------

def assess(signal, session, now, beliefs, historical=False):
    source = signal.get('source')
    if source not in FACTORS:
        return None
    values = factors(signal, session)
    mean, covariance = solve(beliefs[source])
    x = vector(source, values)
    edge, sd = float(x@mean), float(sqrt(x@covariance@x))
    probability = phi((edge-COST_BP)/sd) if sd > 0 else 0.
    names = {r[0]: r for r in FACTORS[source]}
    contributions = [{'key': k, 'label': names[k][2], 'meaning': names[k][3], 'value': values[k],
                      'belief_bp': float(mean[i]), 'contribution_bp': float(mean[i]*x[i]) if values[k] is not None else None}
                     for i, k in enumerate(values)]
    known = sum(v is not None for v in values.values())/len(values)
    move = reaction(signal)
    market = signal.get('market_context') or {}
    vol = market.get('annualized_volatility_20')
    noise = vol*sqrt(HORIZON/252)*1e4 if finite(vol) and vol > 0 else None
    gates = []
    def gate(key, passed, text):
        gates.append({'key': key, 'passed': bool(passed), 'text': text})
    gate('source', source in TRADEABLE and not signal.get('research_only'),
         'This source may open positions.' if source in TRADEABLE and not signal.get('research_only') else 'Watched for research only; it cannot open a position yet.')
    missing = [names[k][2].lower() for k in REQUIRED.get(source, ()) if values.get(k) is None]
    gate('evidence', not missing and known >= MIN_OBSERVED_FACTORS,
         f'{known:.0%} of factors were measured.' if not missing else 'Missing '+', '.join(missing)+'.')
    try:
        observed = datetime.fromisoformat(signal['observed_at'])
        hours = (now-observed).total_seconds()/3600
        fresh = historical is False and 0 <= hours <= MAX_AGE_HOURS
        text = f'First seen {hours:.0f} hours before the decision.'
    except (KeyError, TypeError, ValueError):
        fresh, text = False, 'Observation time was not recorded.'
    gate('timely', fresh, text)
    gate('liquid', market.get('liquidity_proxy_passed') and signal.get('expanded_universe_eligible') is not False,
         'Trades enough on IEX to simulate a fill.' if market.get('liquidity_proxy_passed') else 'Liquidity could not be verified.')
    disagree = bool(move and move['z'] <= -2)
    gate('market_agrees', not disagree, 'The stock has fallen sharply against SPY, which contradicts the thesis.' if disagree
         else 'The price has not contradicted the thesis.')
    gate('edge', probability >= MIN_PROBABILITY, f'{probability:.0%} chance the edge covers costs; {MIN_PROBABILITY:.0%} is needed.')
    size = 0.
    if finite(vol) and vol > 0:
        size = MAX_POSITION*clip((probability-.5)/.4)*min(1., .30/vol)
    passed = all(g['passed'] for g in gates)
    return {'edge_bp': edge, 'uncertainty_bp': sd, 'cost_bp': COST_BP, 'probability': probability,
            'contributions': contributions, 'factors': values, 'known_share': known, 'noise_bp': noise,
            'reaction': move, 'gates': gates, 'qualified': passed, 'size': size if passed else 0.}


def headline(signal, a):
    s, source = signal['symbol'], signal['source']
    amount = signal.get('amount')
    money = f'${amount/1e9:.1f} billion' if finite(amount) and amount >= 1e9 else f'${amount/1e6:.1f} million' if finite(amount) and amount >= 1e6 else f'${amount/1e3:.0f} thousand' if finite(amount) and amount > 0 else 'an undisclosed amount'
    if source == 'SEC Form 4':
        return f'Insider bought {money} of {s}'
    if source == 'USAspending':
        ratio = None
        revenue = (((signal.get('fundamentals') or {}).get('facts') or {}).get('revenue') or {}).get('value')
        if finite(revenue) and revenue > 0 and finite(amount):
            ratio = amount/revenue
        return f'{s} received {money} in federal funding'+(f', {ratio:.1%} of annual revenue' if ratio else '')
    if source == 'SEC 13D':
        stake = signal.get('stake_percent')
        return f'New owner disclosed {stake:.1f}% of {s}' if finite(stake) else f'New owner disclosed a stake above 5% in {s}'
    if source == 'SEC 8-K':
        found = sorted(set(signal.get('items') or []) & set(DISTRESS))
        return f'{s} disclosed '+(DISTRESS[found[0]] if found else 'a material event')
    return f'Lawmaker reported buying {s}'


def narrative(signal, a):
    """Sentences built only from recorded numbers."""
    support, against = [], []
    points = lambda v: f'{v:+.0f} bp'.replace('-', '\u2212')
    for c in a['contributions']:
        if c['value'] is None:
            against.append(f"{c['label']}: not measured, so it earned nothing.")
        elif c['key'] == 'base':
            if abs(c['belief_bp']) >= 1:
                (support if c['belief_bp'] > 0 else against).append(f"{c['label']}: worth {points(c['belief_bp'])} before any detail.")
        elif abs(c['contribution_bp']) >= 1:
            (support if c['contribution_bp'] > 0 else against).append(f"{c['label']}: {points(c['contribution_bp'])}. {c['meaning']}")
    r = a['reaction']
    if r:
        text = f"The stock moved {r['relative_move']:+.1%} against SPY in five sessions; {r['normal_move']:.1%} is normal noise for it."
        priced = 'much of the news may already be in the price' if r['z'] >= 2 else 'part of it may be in the price' if r['z'] >= .75 else 'no clear sign it is priced in'
        pricing = text+' On that evidence, '+priced+'.'
    else:
        pricing = 'Recent price reaction was unavailable, so nothing can be said about what is priced in.'
    against.append(SKEPTICISM[signal['source']])
    return support, against, pricing


def invalidation(a, entry=None):
    stop = 2*(a['noise_bp'] or RESIDUAL_BP)/1e4
    return [{'key': 'lag', 'threshold': -stop, 'text': f'It trails SPY by more than {stop:.0%} after entry, twice its normal {HORIZON}-session noise.',
             'closed': f'Closed after trailing SPY by more than {stop:.0%}, the limit written at entry.'},
            {'key': 'distress', 'text': 'The company files an 8-K for bankruptcy, debt acceleration, delisting or unreliable financials.',
             'closed': 'Closed because the company reported a distress event.'},
            {'key': 'time', 'sessions': HORIZON, 'text': f'{HORIZON} sessions pass. The thesis was about this window, so the position closes either way.',
             'closed': f'Closed on schedule after {HORIZON} sessions.'}]


def build(signal, session, now, beliefs, historical=False):
    a = assess(signal, session, now, beliefs, historical)
    if a is None:
        return None
    support, against, pricing = narrative(signal, a)
    failed = [g for g in a['gates'] if not g['passed']]
    title = headline(signal, a)
    timeline = []
    for d in signal.get('transaction_dates') or []:
        timeline.append({'date': d[:10], 'label': 'Passed 5%' if signal.get('source') == 'SEC 13D' else 'Trade or action'})
    if signal.get('source') == 'USAspending' and signal.get('event_date'):
        timeline.append({'date': signal['event_date'][:10], 'label': 'Contract action'})
    if signal.get('publication_date'):
        timeline.append({'date': signal['publication_date'][:10], 'label': 'Made public'})
    if signal.get('observed_at'):
        timeline.append({'date': signal['observed_at'][:10], 'label': 'MiDAS saw it'})
    timeline.append({'date': session, 'label': 'Decision'})
    body = {'id': public_id(signal['signal_id']), 'signal_id': signal['signal_id'], 'version': VERSION, 'symbol': signal['symbol'], 'source': signal['source'],
            'title': title, 'original_title': signal.get('title'), 'url': signal.get('url'), 'session': session,
            'recorded_at': now.isoformat(), 'assessment': a, 'support': support, 'against': against, 'pricing': pricing,
            'invalidation': invalidation(a), 'timeline': [t for i, t in sorted(enumerate(timeline), key=lambda x: (x[1]['date'], x[0])) if t not in timeline[:i]],
            'historical': historical, 'market': signal.get('market_context'),
            'excerpt': signal.get('excerpt'), 'owners': signal.get('owners'),
            'verdict': 'candidate' if a['qualified'] else 'rejected' if signal['source'] in TRADEABLE and not signal.get('research_only') else 'watching',
            'why_not': [g['text'] for g in failed]}
    body['digest'] = sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()[:20]
    return body


# ---------- honest scorekeeping ----------

def empty_tally():
    return {'n': 0, 'days': {}, 'sum': 0., 'squares': 0., 'wins': 0}


def score(tallies, thesis, resolved):
    """Outcome groups include every rejected event, by the first gate that stopped it."""
    h = str(resolved['horizon'])
    failed = [g['key'] for g in thesis['gates'] if not g['passed']]
    groups = ['all', 'source:'+thesis['source'], 'verdict:'+thesis['verdict']]+(['blocked:'+failed[0]] if failed else [])
    for g in groups:
        t = tallies.setdefault(g, {}).setdefault(h, empty_tally())
        x = resolved['excess_return']
        t['n'] += 1
        t['sum'] += x
        t['squares'] += x*x
        t['wins'] += x > 0
        t['days'][resolved['decision_session']] = t['days'].get(resolved['decision_session'], 0)+1
    return tallies


def tally_view(tallies):
    out = {}
    for g, by_h in tallies.items():
        out[g] = {}
        for h, t in by_h.items():
            n = t['n']
            mean = t['sum']/n
            variance = max(0., t['squares']/n-mean*mean)
            # Same-day events share a market shock; decision days are the honest sample size.
            independent = len(t['days'])
            error = sqrt(variance/independent) if independent > 1 else None
            out[g][h] = {'events': n, 'decision_days': independent, 'mean_excess': mean, 'hit_rate': t['wins']/n,
                         'low': mean-1.64*error if error else None, 'high': mean+1.64*error if error else None}
    return out
