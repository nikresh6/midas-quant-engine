"""Evidence-weighted theses for company events (``thesis-v7``).

The v1/v2 models add points until 75/100 means "buy". Points cannot say how
much an event might be worth, how sure we are, or what would prove us wrong.
This model answers in the units that matter: expected return versus SPY over
20 sessions, in basis points, with an uncertainty that only evidence can shrink.

    edge = signal + context + relationships     beliefs live in ``relations``
    decision uses P(edge > cost)                learned from EVERY resolved event,
                                                including the ones that were rejected

v7 changes only what is done with an estimate. Sixteen years of past events showed
that ideas above 70% confidence did no better than ideas between 50% and 70%, so the
middle group now gets small, capped, exploratory positions. Large insider purchases
get the same small size as a declared test of one clear question.

v6 replaced v5's fixed bonus for a second positive source. Two positive events
are not assumed to be stronger than one: see ``relations`` for how that is learned.
"""
from datetime import date, datetime
from hashlib import sha256
from math import isfinite, log10, sqrt
import json
import re
import numpy as np
from . import relations
from .stats import phi

VERSION = 'thesis-v7'
HORIZON = 20
COST_BP = 20.
MIN_PROBABILITY = .70
# A held position closes when new information leaves it no better than a coin flip.
MIN_KEEP = .50
MAX_POSITION = .05
MAX_POSITIONS = 10
# Small positions that exist to learn. Rules fixed on 2026-12-23, before any live result.
MIN_EXPLORE = .50
EXPLORE_SIZE, MAX_EXPLORE, MAX_EXPLORING, MAX_PER_SOURCE = .02, .20, 10, 6
LARGE, MIN_LARGE = 500_000, .30
TRACKS = {'full': 'Full position', 'explore': 'Small test position', 'large_insider': 'Large insider purchase test'}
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
        ('size', 40., 'Size of the purchase', 'A bigger cheque from an insider\'s own pocket is a stronger statement.'),
        ('seniority', 20., 'Who bought', 'The chief executive and finance chief usually know the business best.'),
        ('cluster', 60., 'Several insiders buying', 'Several people buying within two weeks is rarer than one, and harder to call routine.'),
        ('delay', -30., 'Slow disclosure', 'The longer the news took to reach MiDAS, the less of it is still new.'),
        ('priced_in', -60., 'Already moved', 'The price has already risen more than its normal wobble, so less may be left.')),
    'USAspending': (
        ('base', 0., 'A contract was funded', 'Contracts are often announced before the spending record appears, so this alone is worth nothing.'),
        ('materiality', 70., 'Size against revenue', 'A contract worth a tenth of yearly sales matters more than one worth a thousandth.'),
        ('delay', -20., 'Stale record', 'The contract was signed a while ago, so others may already know.'),
        ('priced_in', -50., 'Already moved', 'The price has already risen more than its normal wobble, so less may be left.')),
    'Congressional disclosures': (
        ('base', 0., 'A lawmaker reported buying', 'Lawmakers can report a trade up to 45 days late, so this alone is worth nothing.'),
        ('size', 0., 'Reported size', 'Lawmakers report a range. MiDAS uses the low end.'),
        ('delay', 0., 'Disclosure lag', 'How long the trade stayed private.')),
    'SEC 13D': (
        # The price jump around a 13D averages about 7%, but starts before the filing, and there is
        # no clear drift afterwards (Brav, Jiang, Partnoy and Thomas 2008). We see it a day late, so start at zero.
        ('base', 0., 'A large owner appeared', 'The usual jump comes before or on the day of the filing, so this alone is worth nothing.'),
        ('stake', 20., 'Size of the stake', 'A larger stake gives the owner more say.'),
        ('delay', -20., 'Slow disclosure', 'The owner has been above 5% for a while, so others may already know.'),
        ('priced_in', -40., 'Already moved', 'The price has already risen more than its normal wobble, so less may be left.')),
    'SEC 8-K': (
        ('base', 0., 'A material event was filed', 'A report can be good or bad news, so this alone is worth nothing.'),
        ('distress', -100., 'Distress item', 'Bankruptcy, a debt default, delisting or accounts that cannot be relied on.'),
        ('priced_in', 0., 'Already moved', 'The price has already risen more than its normal wobble, so less may be left.')),
}
TRADEABLE = {'SEC Form 4', 'USAspending'}
# Sources recorded only to learn from. Each may open positions once its own
# starting effect is supported by live evidence, and stops again if that goes.
LEARNING = {'Congressional disclosures', 'SEC 13D', 'SEC 8-K'}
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
                'delay': clip(age/30) if age is not None and age >= 0 else None, 'priced_in': priced}
    if source == 'SEC 8-K':
        items = set(signal.get('items') or [])
        return {'base': 1., 'distress': 1. if items & set(DISTRESS) else 0., 'priced_in': priced}
    lag = days(signal.get('publication_date') or '', (signal.get('transaction_dates') or [''])[0])
    return {'base': 1., 'size': log_scale(amount, 1_000, 1_000_000), 'delay': clip(lag/45) if lag is not None and lag >= 0 else None}


# ---------- learning ----------

def initial_beliefs():
    return relations.empty_evidence()


def fresh_share(previous, session):
    """Share of a 20-session outcome not already covered by the company's last one."""
    try:
        return clip(np.busday_count(previous, session)/HORIZON) if previous else 1.
    except ValueError:
        return 1.


def learn(beliefs, rows):
    """Exact conjugate update that knows which outcomes are shared.

    Companies decided the same day share market moves. That shock is modelled
    as one unknown per day, so a hundred companies on one day say little about
    the general level, while comparing them with each other still teaches.
    Records about one company within 20 sessions share most of the same return,
    whatever their source, so together they count only for the new part.

    Every day is predicted before it is learned from. Those running scores say
    whether context and relationships beat judging each signal alone.
    """
    if beliefs['design'] != relations.design()['id']:
        raise ValueError('Beliefs were saved by a different model design')
    by_day = {}
    for r in rows:
        by_day.setdefault(r['decision_session'], []).append(r)
    if not by_day:
        return beliefs
    precision, shift = relations.unpack(beliefs['precision']), relations.shift_vector(beliefs['shift'])
    base_precision, base_shift = relations.matrices(None)
    signals, last, score = relations.design()['signals'], beliefs['last'], beliefs['scores']
    for session, group in sorted(by_day.items()):
        names = [r.get('symbol') or f'event-{i}' for i, r in enumerate(group)]
        shares = {n: fresh_share(last.get(n), session) for n in names}
        X, y, noise, weights = [], [], [], []
        for name, r in zip(names, group):
            weight = shares[name]/names.count(name)
            row = r.get('columns') or relations.columns(r['source'], r['factors'])
            b = beliefs['by_source'].setdefault(r['source'], {'events': 0, 'effective': 0.})
            b['events'] += 1
            b['effective'] += weight
            beliefs['events'] += 1
            beliefs['effective'] += weight
            if not weight:
                continue
            sd = max(RESIDUAL_BP*.5, r.get('noise_bp') or RESIDUAL_BP)
            X.append(relations.dense(row))
            noise.append(sd)
            weights.append(weight)
            y.append(max(-3*sd, min(3*sd, r['excess_return']*1e4)))
            relations.note_seen(beliefs['seen'], row, weight, session, r.get('symbol'))
        if X:
            X, y, spread = np.array(X), np.array(y), np.array(noise)**2/np.array(weights)
            shared = np.diag(spread)+relations.SHARED_BP**2
            full = base_precision+precision, base_shift+shift
            part = full[0][np.ix_(signals, signals)], full[1][signals]
            score['cases'] += sum(weights)
            score['days'] += 1
            score['nothing'] += relations.log_score(y, shared)
            score['signals'] += relations.log_score(y, shared, X[:, signals], *part)
            score['full'] += relations.log_score(y, shared, X, *full)
            relations.add_day(precision, shift, X, y, shared)
        last.update({r['symbol']: session for r in group if r.get('symbol')})
        for k in [k for k, v in last.items() if fresh_share(v, session) >= 1]:
            del last[k]
    beliefs['precision'] = relations.pack(precision)
    beliefs['shift'] = {str(i): float(f'{v:.9g}') for i, v in enumerate(shift) if v}
    return beliefs


def prepare(beliefs):
    """Everything a session of decisions needs, solved once."""
    mean, covariance = relations.posterior(beliefs)
    return {'mean': mean, 'covariance': covariance, 'table': relations.table(beliefs)}


def belief_table(beliefs):
    rows = relations.table(beliefs)
    out = {}
    for source, factors_ in FACTORS.items():
        seen = beliefs['by_source'].get(source, {'events': 0, 'effective': 0.})
        short = relations.SHORT[source]
        out[source] = {'events': seen['events'], 'effective_events': seen['effective'], 'tradeable': source in TRADEABLE,
                       'factors': [{'key': k, 'label': label, 'meaning': meaning, 'prior_bp': prior, 'prior_sd_bp': PRIOR_SD_BP,
                                    'belief_bp': (r := rows[f'signal:{short}:{k}'])['effect_bp'], 'uncertainty_bp': r['sd_bp'],
                                    'learned_share': float(1-r['sd_bp']**2/PRIOR_SD_BP**2), 'tier': r['tier']}
                                   for k, prior, label, meaning in factors_]}
    return out


# ---------- decisions ----------

def setting(signal, market=None):
    """Context in [0, 1], known at the decision. Unknown stays None."""
    m = signal.get('market_context') or {}
    dollars, move = m.get('median_daily_dollar_volume_20'), reaction(signal)
    if finite(dollars) and 'IEX' in str(m.get('feed') or ''):
        # IEX carries a few percent of trading, so scale it to roughly the whole market.
        dollars *= 40
    size = log_scale(dollars, 1_000_000, 1_000_000_000)
    turbulent = (market or {}).get('turbulent')
    return {'turbulent': turbulent if finite(turbulent) else None, 'small': None if size is None else 1-size,
            'after_fall': clip(-move['z']/2) if move else None}


def weigh(row, view):
    """Split an estimate into named parts, holding back any positive relationship that is not supported yet."""
    mean, table, index = view['mean'], view['table'], relations.design()['index']
    pairs = [k for k in row if k.startswith('pair:') and k != 'pair:any']
    parts = {}
    for name, value in row.items():
        worth = float(mean[index[name]]*value)
        kind, owner, *rest = name.split(':')
        if kind == 'signal' or name == 'repeat:any':
            targets = [name]
        elif kind == 'context':
            targets = [k for k in row if k.startswith('context:') and not k.startswith('context:any') and k.endswith(':'+rest[0])] if owner == 'any' else [name]
        elif kind == 'pair':
            targets = pairs if owner == 'any' else [name]
        else:
            targets = [k for k in row if k.startswith('when:') and not k.startswith('when:any') and k.endswith(':'+rest[0])] if owner == 'any' else [name]
        for t in targets:
            parts[t] = parts.get(t, 0.)+worth/len(targets)
    out = []
    for key, bp in parts.items():
        r = table[key]
        held = r['kind'] != 'signal' and bp > 0 and r['tier'] != 'supported'
        out.append({'key': key, 'kind': r['kind'], 'label': r['label'], 'meaning': r['meaning'], 'tier': r['tier'], 'basis': r['basis'],
                    'estimate_bp': bp, 'counted_bp': 0. if held else bp, 'held_back': held})
    return out


def earned(source, view):
    """Has this learning-only source proven itself on MiDAS's own live record?"""
    r = view['table'][f'signal:{relations.SHORT[source]}:base'] if source in LEARNING else None
    return bool(r and r['tier'] == 'supported' and 'forward' in r['basis'] and r['effect_bp'] > 0)


def may_trade(signal, view):
    if signal.get('revision_detected'):
        return False
    return not signal.get('research_only') if signal['source'] in TRADEABLE else earned(signal['source'], view)


def is_large(signal):
    return signal.get('source') == 'SEC Form 4' and finite(signal.get('amount')) and signal['amount'] >= LARGE


def assess(signal, session, now, beliefs, historical=False, market=None, found=(), view=None):
    source = signal.get('source')
    if source not in FACTORS:
        return None
    view = view or prepare(beliefs)
    values, context = factors(signal, session), setting(signal, market)
    row = relations.columns(source, values, context, found)
    parts = weigh(row, view)
    x = relations.dense(row)
    edge, sd = sum(p['counted_bp'] for p in parts), float(sqrt(x@view['covariance']@x))
    probability = phi((edge-COST_BP)/sd) if sd > 0 else 0.
    names = {r[0]: r for r in FACTORS[source]}
    worth = {p['key']: p for p in parts}
    contributions = [{'key': k, 'label': names[k][2], 'meaning': names[k][3], 'value': values[k],
                      'belief_bp': (r := view['table'][f'signal:{relations.SHORT[source]}:{k}'])['effect_bp'], 'tier': r['tier'], 'basis': r['basis'],
                      'contribution_bp': worth.get(r['key'], {}).get('counted_bp', 0.) if values[k] is not None else None}
                     for k in values]
    known = sum(v is not None for v in values.values())/len(values)
    move = reaction(signal)
    market = signal.get('market_context') or {}
    vol = market.get('annualized_volatility_20')
    noise = vol*sqrt(HORIZON/252)*1e4 if finite(vol) and vol > 0 else None
    gates = []
    def gate(key, passed, text):
        gates.append({'key': key, 'passed': bool(passed), 'text': text})
    allowed = may_trade(signal, view)
    gate('source', allowed, 'This source may open positions.' if allowed else 'Watched for research only; it cannot open a position yet.')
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
    # A company in distress is not a clean test of insider purchases.
    large = is_large(signal) and not any(x.get('distress') for x in found)
    track = 'full' if probability >= MIN_PROBABILITY else 'large_insider' if large and probability >= MIN_LARGE else 'explore' if probability >= MIN_EXPLORE else None
    needed = MIN_LARGE if large else MIN_EXPLORE
    gate('edge', track, f'{probability:.0%} confidence that ideas like this cover their costs. A small test position needs {needed:.0%}, a full one {MIN_PROBABILITY:.0%}.')
    size = 0.
    if finite(vol) and vol > 0:
        size = (MAX_POSITION*clip((probability-.5)/.4) if track == 'full' else EXPLORE_SIZE)*min(1., .30/vol)
    passed = all(g['passed'] for g in gates)
    return {'edge_bp': edge, 'uncertainty_bp': sd, 'cost_bp': COST_BP, 'probability': probability,
            'contributions': contributions, 'relations': [p for p in parts if p['kind'] != 'signal' or p['key'] not in {f'signal:{relations.SHORT[source]}:{k}' for k in values}],
            'held_back_bp': sum(p['estimate_bp']-p['counted_bp'] for p in parts), 'context': context, 'columns': row,
            'factors': values, 'known_share': known, 'noise_bp': noise,
            'reaction': move, 'gates': gates, 'qualified': passed, 'track': track, 'large': large, 'size': size if passed else 0.}


def headline(signal, a):
    s, source = signal['symbol'], signal['source']
    amount = signal.get('amount')
    paid = f'${amount/1e9:.1f} billion' if finite(amount) and amount >= 1e9 else f'${amount/1e6:.1f} million' if finite(amount) and amount >= 1e6 else f'${amount/1e3:.0f} thousand' if finite(amount) and amount > 0 else 'an undisclosed amount'
    if source == 'SEC Form 4':
        return f'Insider bought {paid} of {s}'
    if source == 'USAspending':
        ratio = None
        revenue = (((signal.get('fundamentals') or {}).get('facts') or {}).get('revenue') or {}).get('value')
        if finite(revenue) and revenue > 0 and finite(amount):
            ratio = amount/revenue
        if signal.get('announced'):
            return f"The Pentagon announced a {money(signal['announced_value'])} contract for {s}"+(f', {ratio:.1%} of annual revenue now' if ratio else '')
        return f'{s} received {paid} in federal funding'+(f', {ratio:.1%} of annual revenue' if ratio else '')
    if source == 'SEC 13D':
        stake = signal.get('stake_percent')
        return f'New owner disclosed {stake:.1f}% of {s}' if finite(stake) else f'New owner disclosed a stake above 5% in {s}'
    if source == 'SEC 8-K':
        found = sorted(set(signal.get('items') or []) & set(DISTRESS))
        return f'{s} disclosed '+(DISTRESS[found[0]] if found else 'a material event')
    return f'Lawmaker reported buying {s}'


def money(x):
    return f'${x/1e9:.1f} billion' if x >= 1e9 else f'${x/1e6:.1f} million' if x >= 1e6 else f'${x/1e3:.0f} thousand'


def nice_date(d):
    try:
        return date.fromisoformat(d[:10]).strftime('%b %-d')
    except (TypeError, ValueError):
        return 'an unknown date'


REPORTS = {'1.01': 'signed a major agreement', '1.02': 'ended a major agreement', '2.01': 'completed a deal', '2.02': 'reported its results', '2.05': 'announced restructuring',
           '5.02': 'changed its leadership or board', '7.01': 'shared news with investors', '8.01': 'reported other news'}


def describe(source, amount, distress=False, items=()):
    if distress:
        return 'The company reported a distress event'
    if source == 'SEC 8-K':
        return 'The company '+next((REPORTS[i] for i in items or () if i in REPORTS), 'filed a report with the SEC')
    m = f' of {money(amount)}' if finite(amount) and amount > 0 else ''
    return {'SEC Form 4': f'Another insider purchase{m}', 'USAspending': f'Federal funding{m}', 'Congressional disclosures': "A lawmaker's purchase"+(f' of at least {money(amount)}' if m else ''),
            'SEC 13D': 'A new owner above 5%'}[source]


def facts(signal, a, found):
    """Only what a record states: who, how much, when. No interpretation."""
    out = [{'text': headline(signal, a)+'.', 'date': (sorted(signal.get('transaction_dates') or []) or [signal.get('event_date')])[-1],
            'public': signal.get('publication_date') or (signal.get('observed_at') or '')[:10], 'source': signal['source'], 'url': signal.get('url')}]
    others = ((signal.get('source_assessment') or {}).get('context') or {}).get('distinct_other_owners')
    if signal['source'] == 'SEC Form 4' and finite(others) and others > 0:
        out.append({'text': f"{others} other insider{'s' if others != 1 else ''} bought in the 14 days before.", 'date': None, 'public': None, 'source': 'SEC Form 4', 'url': None})
    for x in found:
        out.append({'text': describe(x['source'], x['amount'], x['distress'], x.get('items'))+'.', 'date': x['acted'], 'public': x['public'], 'source': x['source'], 'url': x.get('url'), 'link': x['kind']})
    r = a['reaction']
    if r:
        out.append({'text': f"The stock moved {r['relative_move']:+.1%} against SPY in the five sessions before.", 'date': None, 'public': None, 'source': 'Prices', 'url': None})
    return out


def points(v):
    return f'{v:+.0f} bp'.replace('-', '\u2212')


def research_note(row):
    """What MiDAS's own checks say about a starting belief taken from published research."""
    past = row['historical'] or {}
    if past.get('echo'):
        return "Based on published research. MiDAS saw the same lean in past events, but also six months after them, so it may describe the company more than the news"
    if past.get('effective', 0) >= relations.MIN_CASES:
        return f"Based on published research. MiDAS's own check of {round(past['effective']):,} past cases did not confirm it"
    return 'Based on published research. MiDAS has not confirmed it yet'


def evidence(signal, a, found, view):
    """Sort everything known into five honest groups. Nothing appears without a recorded number or link."""
    out = {'facts': facts(signal, a, found), 'supported': [], 'possible': [], 'against': [], 'unproven': []}
    for c in a['contributions']:
        if c['value'] is None:
            out['unproven'].append({'key': c['key'], 'label': c['label'], 'text': 'Not measured, so it earned nothing.', 'bp': None, 'counted': False})
            continue
        bp = c['contribution_bp']
        if abs(bp) < 1:
            continue
        basis = ('Confirmed by ' + ' and '.join({'forward': "MiDAS's own live record", 'historical': 'past events'}.get(b, b) for b in c['basis'])) if c['tier'] == 'supported' else \
            research_note(view['table'][f"signal:{relations.SHORT[signal['source']]}:{c['key']}"]) if 'published research' in c['basis'] else 'The early record leans this way'
        item = {'key': c['key'], 'label': c['label'], 'text': f"{c['meaning']} {basis}.", 'bp': bp, 'counted': True, 'tier': c['tier']}
        out['against' if bp < 0 else 'supported' if c['tier'] == 'supported' else 'possible'].append(item)
    for p in a['relations']:
        r = view['table'][p['key']]
        cases = round(r['forward']['effective']+((r['historical'] or {}).get('effective') or 0))
        seen = f"{cases:,} independent past case{'s' if cases != 1 else ''}" if cases else 'no past cases'
        if p['kind'] in ('context', 'condition') and p['tier'] == 'unproven':
            continue
        item = {'key': p['key'], 'label': p['label'], 'bp': p['counted_bp'], 'estimate_bp': p['estimate_bp'], 'counted': not p['held_back'], 'tier': p['tier'], 'cases': cases}
        if p['tier'] == 'no_effect':
            out['unproven'].append({**item, 'text': f'Tested on {seen}. No useful extra information was found.'})
        elif p['estimate_bp'] <= -1 and p['tier'] == 'unproven':
            out['against'].append({**item, 'text': f'Together these have done slightly worse so far ({seen}). That could be luck, but MiDAS subtracts it to be careful.'})
        elif p['estimate_bp'] <= -1:
            out['against'].append({**item, 'text': f"{p['meaning']} The record so far lowers the estimate ({seen})."})
        elif p['tier'] == 'supported':
            out['supported'].append({**item, 'text': f"{p['meaning']} This held up across {seen}."})
        elif p['tier'] == 'possible':
            out['possible'].append({**item, 'text': f'Early signs are positive from {seen}, but it has not passed the test, so it adds nothing to the decision.'})
        elif cases >= relations.MIN_CASES:
            out['unproven'].append({**item, 'text': f'Tested on {seen}, with no clear answer. It adds nothing to the decision.'})
        else:
            out['unproven'].append({**item, 'text': f'MiDAS has {seen} to judge this from. It adds nothing until that is enough.'})
    for x in found:
        if x['kind'] == 'separate':
            out['possible'].append({'key': 'link:'+x['other'], 'label': 'These could be connected' if x['conditions'].get('unaware') else 'These may not be independent',
                                    'text': x['why'], 'bp': None, 'counted': False, 'tier': 'link'})
        elif x['kind'] == 'same_information' and x['pair']:
            out['against'].append({'key': 'link:'+x['other'], 'label': 'Counts once', 'text': x['why'], 'bp': None, 'counted': False, 'tier': 'link'})
    out['against'].append({'key': 'skeptic', 'label': 'The usual objection', 'text': SKEPTICISM[signal['source']], 'bp': None, 'counted': False})
    if not [x for x in found if x['pair']]:
        out['unproven'].append({'key': 'alone', 'label': 'No second source', 'text': f'No other kind of record about this company appeared in the last {relations.WINDOW_DAYS} days.', 'bp': None, 'counted': False})
    return out


def story(signal, a, found, view):
    """A short thesis in plain words, built only from recorded facts and tested beliefs."""
    text = [headline(signal, a)+'.']
    others = ((signal.get('source_assessment') or {}).get('context') or {}).get('distinct_other_owners')
    if signal['source'] == 'SEC Form 4' and finite(others) and others > 0:
        text.append(f"{others} other insider{'s' if others != 1 else ''} bought recently too.")
    partners = [x for x in found if x['kind'] == 'separate'][:2]
    verdicts = {}
    for x in partners:
        what = describe(x['source'], x['amount'], x['distress'], x.get('items'))
        # A gap is only known when both records carry a date.
        when = f"{x['gap_days']} day{'s' if x['gap_days'] != 1 else ''} apart" if x['gap_days'] else 'the same day' if x['gap_days'] == 0 else 'recently'
        text.append(f"{what}, {when}." if x['gap_days'] is not None else f'{what} {when}.')
        r = view['table']['pair:'+x['pair']]
        verdicts.setdefault((r['tier'], r['effect_bp'] > 0), []).append(x)
    for (tier, positive), group in verdicts.items():
        many = len(group) > 1
        old, new = (view['table']['pair:'+group[0]['pair']][k] or {} for k in ('historical', 'forward'))
        studied = old.get('effective', 0)+new.get('effective', 0) >= relations.MIN_CASES
        text.append({'supported': 'Past cases show the two together '+('say more than one alone.' if positive else 'are a worse sign than one alone.'),
                     'possible': 'Together they look promising, but that is not proven, so it adds nothing yet.' if positive else 'Early cases suggest the combination is a worse sign.',
                     'no_effect': 'Past cases show this adds nothing useful.',
                     'unproven': 'Past cases gave no clear answer about the combination, so the second record does not help.' if studied and not many else
                                 f"MiDAS does not yet know whether {'these are' if many else 'the two are'} related, so {'they add' if many else 'the second adds'} nothing."}[tier])
    if any(x['kind'] == 'same_information' and x['pair'] for x in found):
        text.append('A second record seems to describe the same news, so it counts once.')
    r = a['reaction']
    if r and r['z'] >= 2:
        text.append('The stock has already jumped, so much of this may be in the price.')
    elif r and r['z'] <= -2:
        text.append('The stock has fallen sharply, which argues against the idea.')
    return ' '.join(text)


def invalidation(a, entry=None):
    # A test position starts below the full bar, so it closes only when the case has clearly weakened since entry.
    keep = MIN_KEEP if a.get('track') in (None, 'full') else max(.20, round(a['probability']-.15, 2))
    stop = 2*(a['noise_bp'] or RESIDUAL_BP)/1e4
    return [{'key': 'lag', 'threshold': -stop, 'text': f'It trails SPY by more than {stop:.0%} after entry, twice its normal {HORIZON}-session noise.',
             'closed': f'Closed after trailing SPY by more than {stop:.0%}, the limit written at entry.'},
            {'key': 'distress', 'text': 'The company files an 8-K for bankruptcy, debt acceleration, delisting or unreliable financials.',
             'closed': 'Closed because the company reported a distress event.'},
            {'key': 'reasoning', 'threshold': keep, 'text': f'New information cuts the confidence below {keep:.0%}.',
             'closed': f'Closed because new information cut the confidence below {keep:.0%}.'},
            {'key': 'time', 'sessions': HORIZON, 'text': f'{HORIZON} sessions pass. The thesis was about this window, so the position closes either way.',
             'closed': f'Closed on schedule after {HORIZON} sessions.'}]


def build(signal, session, now, beliefs, historical=False, market=None, company=(), view=None):
    if signal.get('source') not in FACTORS:
        return None
    view = view or prepare(beliefs)
    record = event_record(signal, session)
    found = relations.links(record, company)
    a = assess(signal, session, now, beliefs, historical, market, found, view)
    move = a['reaction']
    pricing = 'Recent price reaction was unavailable, so nothing can be said about what is priced in.' if not move else \
        f"The stock moved {move['relative_move']:+.1%} against SPY in five sessions; {move['normal_move']:.1%} is normal noise for it."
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
            'recorded_at': now.isoformat(), 'assessment': a, 'story': story(signal, a, found, view), 'evidence': evidence(signal, a, found, view), 'links': found, 'pricing': pricing,
            'invalidation': invalidation(a), 'timeline': [t for i, t in sorted(enumerate(timeline), key=lambda x: (x[1]['date'], x[0])) if t not in timeline[:i]],
            'historical': historical, 'market': signal.get('market_context'), 'record': record,
            'excerpt': signal.get('excerpt'), 'owners': signal.get('owners'),
            'verdict': 'candidate' if a['qualified'] else 'rejected' if may_trade(signal, view) else 'watching',
            'why_not': [g['text'] for g in failed]}
    body['digest'] = sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()[:20]
    return body


def materiality(signal, session):
    """How big this event is for its own kind, or None when nothing says so."""
    v = factors(signal, session)
    return next((v[k] for k in ('materiality', 'stake', 'size') if v.get(k) is not None), None)


def event_record(signal, session):
    return relations.compact(signal, materiality(signal, session), session)


def reassess(item, session, company, view):
    """Would MiDAS still make this case today? Entry facts stay frozen; only later records and newer beliefs enter.

    The change is split in two so a reader can see whether the company changed
    or MiDAS did.
    """
    entry = item['entry_case']
    # Older context leaves the window as time passes, which is not a development, so links seen at entry are kept.
    old = entry['links']
    seen = {x['other'] for x in old} | {entry['record']['id']}
    fresh = [x for x in relations.links({**entry['record'], 'session': session}, company) if x['other'] not in seen and x['kind'] != 'same_type']
    def chance(found, v):
        row = relations.columns(entry['source'], entry['factors'], entry['context'], found)
        x = relations.dense(row)
        parts = weigh(row, v)
        edge, sd = sum(p['counted_bp'] for p in parts), float(sqrt(x@v['covariance']@x))
        return phi((edge-COST_BP)/sd), edge, sd, parts
    learned = chance(old, view)
    now_ = chance([*old, *fresh], view)
    return {'session': session, 'probability': now_[0], 'edge_bp': now_[1], 'uncertainty_bp': now_[2],
            'from_learning': learned[0]-item['probability'], 'from_developments': now_[0]-learned[0],
            'new': [{**x, 'text': describe(x['source'], x['amount'], x['distress'], x.get('items'))+'.',
                     'effect': 'Weakens the case.' if x['distress'] else 'Counts once: '+x['why'] if x['kind'] == 'same_information'
                     else {'supported': 'Past cases show this matters, so it moves the estimate.', 'possible': 'Looks relevant, but it is not proven, so it adds nothing yet.',
                           'no_effect': 'Past cases show this adds nothing useful.', 'unproven': 'MiDAS cannot yet say whether this helps, so it adds nothing.'}[view['table']['pair:'+x['pair']]['tier']]}
                    for x in fresh]}


# ---------- honest scorekeeping ----------

def empty_tally():
    return {'n': 0, 'days': {}, 'sum': 0., 'squares': 0., 'wins': 0}


def score(tallies, thesis, resolved):
    """Outcome groups include every rejected event, by the first gate that stopped it."""
    h = str(resolved['horizon'])
    failed = [g['key'] for g in thesis['gates'] if not g['passed']]
    groups = ['all', 'source:'+thesis['source'], 'verdict:'+thesis['verdict']]+(['blocked:'+failed[0]] if failed else [])
    # Every large purchase is counted here, bought or not, so the test cannot flatter itself.
    groups += (['source:announced'] if str(resolved.get('event_id')).startswith('announced:') else [])
    groups += (['large_insider'] if thesis.get('large') else [])+(['track:'+thesis['track']] if thesis.get('track') and thesis['verdict'] == 'candidate' else [])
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
