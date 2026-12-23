"""What MiDAS believes about signals, the context they arrive in, and each other.

One Bayesian linear model holds every belief. Its columns form a hierarchy:

    signal            an insider bought; how large; how late
    context           the same signal in a turbulent market, a small company, after a fall
    pair              two different sources on one company
    pair condition    that pair when close in time, both material, or acted on unaware

Three rules keep it honest:

1. A second signal starts at exactly zero extra return. Adding events is not
   evidence, so only outcomes can move it. Until then the unknown makes the
   estimate wider, never higher.
2. Every narrow column shares a broad parent and starts near zero, so a
   combination seen five times is mostly judged by its family.
3. A positive relationship may raise a decision only once it is supported. A
   negative one counts immediately.

"Supported" uses the Bayes factor against zero as an e-value, which stays valid
when checked every day, and the e-BH procedure across every relationship tested,
which controls false discoveries even when the tests are dependent.
"""
from functools import lru_cache
from hashlib import sha256
from math import exp, log, pi, sqrt
from pathlib import Path
import json
import numpy as np
from .stats import phi

WINDOW_DAYS = 45
CLOSE_DAYS = 30
FALSE_DISCOVERY = .10
MIN_CASES, MIN_COMPANIES, MIN_DAYS = 30, 15, 30
MIN_CASES_POSSIBLE = 10
HISTORY_FILE = Path(__file__).with_name('relationship_history.json')
# Share of its weight that historical evidence keeps in the starting beliefs (a power prior).
HISTORY_WEIGHT = .25
# One unknown shock per decision day. Twenty-session outcomes overlap from day to day, so a shock
# of about 290 bp behaves like one of 290 x sqrt(20) when days are treated separately. The size was
# measured on 74,303 real events, 2010 to 2026 (trial H1). It began as a guess of 900, which was too small.
SHARED_BP = 1300.

# Pairs differ more from each other than they share, so one strong pair lifts an unseen one only a little.
SD_SIGNAL, SD_CONTEXT, SD_ANY_PAIR, SD_PAIR, SD_CONDITION, SD_PAIR_CONDITION, SD_REPEAT = 60., 20., 20., 30., 20., 15., 20.
SHORT = {'SEC Form 4': 'insider', 'USAspending': 'contract', 'Congressional disclosures': 'congress', 'SEC 13D': 'owner', 'SEC 8-K': 'report'}
NAMES = {'SEC Form 4': 'an insider purchase', 'USAspending': 'federal funding', 'Congressional disclosures': "a lawmaker's purchase",
         'SEC 13D': 'a new large owner', 'SEC 8-K': 'a company report'}
CONTEXTS = {'turbulent': ('in a turbulent market', 'Whether the market has been swinging more than usual.'),
            'small': ('in a smaller company', 'Fewer people watch small companies, so news may take longer to be priced in.'),
            'after_fall': ('after the stock fell', 'Whether the stock had just dropped against SPY.')}
CONDITIONS = {'close': ('close together in time', f'Both actions happened within days, not up to {CLOSE_DAYS} days apart.'),
              'material': ('when both are large', 'Each is big for its own kind of event.'),
              'unaware': ('when neither could copy the other', 'Each person acted before the other piece of news was public.')}
PEOPLE = {'SEC Form 4', 'Congressional disclosures', 'SEC 13D'}


def pair_key(a, b):
    return '+'.join(sorted((SHORT[a], SHORT[b])))


def pair_name(key):
    names = {SHORT[k]: v for k, v in NAMES.items()}
    a, b = key.split('+')
    return f'{names[a]} and {names[b]}'


PAIRS = sorted({pair_key(a, b) for a in SHORT for b in SHORT if a != b})


def signal_factors():
    from .thesis import FACTORS
    return FACTORS


@lru_cache(1)
def design():
    """Column names in a fixed order, with prior means and spreads."""
    rows = [(f'signal:{SHORT[s]}:{f[0]}', f[1], SD_SIGNAL) for s, fs in signal_factors().items() for f in fs]
    rows += [(f'context:any:{c}', 0., SD_CONTEXT) for c in CONTEXTS]
    rows += [(f'context:{SHORT[s]}:{c}', 0., SD_CONTEXT) for s in signal_factors() for c in CONTEXTS]
    rows += [('pair:any', 0., SD_ANY_PAIR)]+[(f'pair:{p}', 0., SD_PAIR) for p in PAIRS]
    rows += [(f'when:any:{c}', 0., SD_CONDITION) for c in CONDITIONS]
    rows += [(f'when:{p}:{c}', 0., SD_PAIR_CONDITION) for p in PAIRS for c in CONDITIONS]
    rows += [('repeat:any', 0., SD_REPEAT)]
    names = [r[0] for r in rows]
    return {'names': names, 'index': {n: i for i, n in enumerate(names)}, 'mean': np.array([r[1] for r in rows]), 'sd': np.array([r[2] for r in rows]),
            'signals': [i for i, n in enumerate(names) if n.startswith('signal:')],
            'id': sha256(json.dumps(rows).encode()).hexdigest()[:12]}


@lru_cache(1)
def registry():
    """Every relationship under test, fixed in code. This count is the honest number of comparisons."""
    out = {}
    def add(key, columns, kind, label, meaning):
        out[key] = {'key': key, 'columns': columns, 'kind': kind, 'label': label, 'meaning': meaning}
    for s, fs in signal_factors().items():
        for k, _, label, meaning in fs:
            add(f'signal:{SHORT[s]}:{k}', [f'signal:{SHORT[s]}:{k}'], 'signal', label, meaning)
        for c, (label, meaning) in CONTEXTS.items():
            add(f'context:{SHORT[s]}:{c}', ['context:any:'+c, f'context:{SHORT[s]}:{c}'], 'context', f'{NAMES[s][0].upper()+NAMES[s][1:]} {label}', meaning)
    for p in PAIRS:
        name = pair_name(p)
        add('pair:'+p, ['pair:any', 'pair:'+p], 'pair', name[0].upper()+name[1:], 'Extra return beyond the main signal alone when both appear.')
        for c, (label, meaning) in CONDITIONS.items():
            add(f'when:{p}:{c}', ['when:any:'+c, f'when:{p}:{c}'], 'condition', f'{name[0].upper()+name[1:]}, {label}', meaning)
    add('repeat:any', ['repeat:any'], 'repeat', 'The same news reported twice', 'Extra return when a second record describes the same event or person.')
    return out


# ---------- observed links between two records ----------

def compact(signal, materiality, session):
    """The few recorded fields needed to compare this event with later ones."""
    from .thesis import DISTRESS, public_id
    trades = sorted(d[:10] for d in signal.get('transaction_dates') or [] if isinstance(d, str))
    source = signal['source']
    owners = signal.get('reporting_owners') or []
    names = [o.get('name') or o.get('owner_name') for o in owners if isinstance(o, dict)]+[o for o in signal.get('owners') or [] if isinstance(o, str)]
    amount = signal.get('amount')
    return {'id': public_id(signal['signal_id']), 'source': source, 'session': session,
            'acted': trades[-1] if trades else (signal.get('event_date') or '')[:10] or None,
            'public': (signal.get('publication_date') or signal.get('observed_at') or session)[:10],
            'amount': amount if type(amount) in (int, float) else None, 'materiality': materiality,
            'distress': bool(set(signal.get('items') or []) & set(DISTRESS)), 'items': sorted(signal.get('items') or [])[:6],
            'people': sorted({''.join(ch for ch in n.lower() if ch.isalnum())[:60] for n in names if n} |
                             {'cik'+str(o['owner_cik']).lstrip('0') for o in owners if isinstance(o, dict) and o.get('owner_cik')})[:12],
            'award': (signal.get('provenance') or {}).get('award_id'), 'url': signal.get('url')}


def gap(a, b):
    from .thesis import days
    return None if not a or not b else abs(days(a, b)) if days(a, b) is not None else None


def link(a, b):
    """Describe two records on one company from their dates, people and awards. No outcome is used."""
    out = {'other': b['id'], 'source': b['source'], 'pair': None, 'gap_days': gap(a['acted'], b['acted']), 'conditions': {}}
    shared = set(a['people']) & set(b['people'])
    if a['source'] == b['source']:
        same = bool(shared) or (a['award'] and a['award'] == b['award'])
        return {**out, 'kind': 'same_information' if same else 'same_type',
                'why': 'The same person or award appears in both records.' if same else 'Both are the same kind of record, so they are weighed inside that signal.'}
    out['pair'] = pair_key(a['source'], b['source'])
    sources = {a['source'], b['source']}
    if shared:
        return {**out, 'kind': 'same_information', 'why': 'The same person filed both records, so they count once.'}
    if sources == {'USAspending', 'SEC 8-K'} and out['gap_days'] is not None and out['gap_days'] <= 5:
        return {**out, 'kind': 'same_information', 'why': 'The report came within five days of the contract action and may describe the same news, so they count once.'}
    unaware = None
    if a['acted'] and b['acted']:
        unaware = 1.
        for x, y in ((a, b), (b, a)):
            # A person who traded after the other record was public may simply have reacted to it.
            if x['source'] in PEOPLE and x['acted'] > y['public']:
                unaware = 0.
    known = [m for m in (a['materiality'], b['materiality'])]
    out['conditions'] = {'close': None if out['gap_days'] is None else max(0., 1-out['gap_days']/CLOSE_DAYS),
                         'material': None if None in known else min(known), 'unaware': unaware}
    why = {1.: 'Each acted before the other was public, so neither could be copying.', 0.: 'One acted after the other was public, so it may only be a reaction.',
           None: 'A trade date is missing, so the order is unknown.'}[unaware]
    return {**out, 'kind': 'separate', 'why': why}


def links(event, company):
    """The newest record from each other source, inside the window. Older repeats add nothing new to learn from."""
    from .thesis import days
    found, seen = [], set()
    for other in sorted(company, key=lambda e: (e['public'], e['id']), reverse=True):
        age = days(event['session'], other['public'])
        if other['id'] == event['id'] or age is None or not 0 <= age <= WINDOW_DAYS:
            continue
        x = link(event, other)
        if (x['source'], x['kind']) in seen:
            continue
        seen.add((x['source'], x['kind']))
        found.append({**x, 'acted': other['acted'], 'public': other['public'], 'amount': other['amount'], 'distress': other['distress'], 'items': other.get('items'), 'url': other['url']})
    return found[:8]


# ---------- case to columns ----------

def columns(source, factors, context=None, found=()):
    """Sparse design row. Conditions are centred, so an unmeasured one is neutral and never a zero reading."""
    s = SHORT[source]
    row = {f'signal:{s}:{k}': v for k, v in factors.items() if v is not None}
    for c, v in (context or {}).items():
        if v is not None:
            row['context:any:'+c] = row[f'context:{s}:{c}'] = v-.5
    separate = [x for x in found if x['kind'] == 'separate']
    if separate:
        row['pair:any'] = 1.
    for x in separate:
        row['pair:'+x['pair']] = 1.
        for c, v in x['conditions'].items():
            if v is not None:
                row[f"when:{x['pair']}:{c}"] = v-.5
                # Several partners share one market outcome, so the shared column takes their average.
                row['when:any:'+c] = row.get('when:any:'+c, 0.)+(v-.5)/len(separate)
    if any(x['kind'] == 'same_information' and x['pair'] for x in found):
        row['repeat:any'] = 1.
    if source != 'SEC 8-K' and any(x['distress'] for x in found):
        row['signal:report:distress'] = 1.
    return {k: v for k, v in row.items() if v}


def dense(row):
    d = design()
    x = np.zeros(len(d['names']))
    for k, v in row.items():
        if k in d['index']:
            x[d['index'][k]] = v
    return x


# ---------- evidence store ----------

def pack(matrix):
    i = np.triu_indices(matrix.shape[0])
    return {f'{a},{b}': float(f'{v:.9g}') for a, b, v in zip(*i, matrix[i]) if v}


def unpack(cells):
    n = len(design()['names'])
    out = np.zeros((n, n))
    for k, v in cells.items():
        a, b = map(int, k.split(','))
        out[a, b] = out[b, a] = v
    return out


def empty_evidence():
    return {'design': design()['id'], 'precision': {}, 'shift': {}, 'events': 0, 'effective': 0., 'by_source': {}, 'last': {}, 'seen': {},
            'scores': {'cases': 0., 'days': 0, 'nothing': 0., 'signals': 0., 'full': 0.}}


def add_day(precision, shift, X, y, covariance):
    """Generalised least squares for one day of cases that share a common shock."""
    active = np.flatnonzero(X.any(0))
    weighted = np.linalg.solve(covariance, np.column_stack([X[:, active], y]))
    precision[np.ix_(active, active)] += X[:, active].T@weighted[:, :-1]
    shift[active] += X[:, active].T@weighted[:, -1]


def note_seen(seen, row, weight, session, symbol):
    for key, r in registry().items():
        # A relationship is observed when its own narrowest column is present.
        if r['columns'][-1] not in row:
            continue
        s = seen.setdefault(key, {'cases': 0, 'effective': 0., 'days': 0, 'last_day': None, 'companies': []})
        s['cases'] += 1
        s['effective'] += weight
        if session != s['last_day']:
            s['days'] += 1
            s['last_day'] = session
        if symbol and symbol not in s['companies'] and len(s['companies']) < 40:
            s['companies'].append(symbol)


@lru_cache(1)
def history():
    """Frozen historical study, if one has been built. It is never mixed into forward evidence."""
    if not HISTORY_FILE.exists():
        return None
    h = json.loads(HISTORY_FILE.read_text())
    if h['design'] != design()['id']:
        raise ValueError('Historical study was built for a different model design')
    return h


def shift_vector(cells):
    out = np.zeros(len(design()['names']))
    for k, v in cells.items():
        out[int(k)] = v
    return out


def matrices(evidence=None, past=True):
    """Prior, discounted history and forward evidence, kept as separate terms and summed only here."""
    d = design()
    precision, shift = np.diag(1/d['sd']**2), d['mean']/d['sd']**2
    h = history() if past else None
    if h:
        precision = precision+HISTORY_WEIGHT*unpack(h['precision'])
        shift = shift+HISTORY_WEIGHT*shift_vector(h['shift'])
    if evidence:
        precision = precision+unpack(evidence['precision'])
        shift = shift+shift_vector(evidence['shift'])
    return precision, shift


def posterior(evidence=None, past=True, only=None):
    precision, shift = matrices(evidence, past)
    if only is not None:
        precision, shift = precision[np.ix_(only, only)], shift[only]
    covariance = np.linalg.inv(precision)
    return covariance@shift, covariance


# ---------- is a relationship supported? ----------

def e_value(mean, sd, prior_mean, prior_sd):
    """Bayes factor for "not zero" against "exactly zero" (Savage-Dickey ratio)."""
    log_ratio = -.5*(prior_mean/prior_sd)**2-log(prior_sd)+.5*(mean/sd)**2+log(sd)
    return exp(min(600., log_ratio))


def accepted(values, q=FALSE_DISCOVERY):
    """e-BH: the k largest pass when the k-th reaches K / (k q)."""
    ranked = sorted(values.items(), key=lambda x: -x[1])
    best = 0
    for k, (_, e) in enumerate(ranked, 1):
        if e >= len(ranked)/(k*q):
            best = k
    return {name for name, _ in ranked[:best]}


def estimates(evidence, past):
    """Effect, spread and e-value of every registered relationship on one kind of evidence."""
    d = design()
    mean, covariance = posterior(evidence, past)
    out = {}
    for key, r in registry().items():
        c = np.zeros(len(d['names']))
        c[[d['index'][n] for n in r['columns']]] = 1.
        m, s = float(c@mean), float(sqrt(c@covariance@c))
        out[key] = {'effect_bp': m, 'sd_bp': s, 'e': e_value(m, s, float(c@d['mean']), float(sqrt(c@d['sd']**2)))}
    return out


def study():
    """The historical study judged alone at full weight. Returns None when no study exists."""
    h = history()
    if not h:
        return None
    return estimates({'precision': h['precision'], 'shift': h['shift']}, past=False)


def enough(seen):
    return bool(seen) and seen['effective'] >= MIN_CASES and len(seen['companies']) >= MIN_COMPANIES and seen['days'] >= MIN_DAYS


def table(evidence):
    """Status of every relationship, with historical and forward evidence kept apart."""
    now, forward, past = estimates(evidence, True), estimates(evidence, False), study()
    h = history()
    pass_forward = accepted({k: v['e'] for k, v in forward.items()})
    pass_past = accepted({k: v['e'] for k, v in past.items()}) if past else set()
    prior = registry()
    out = {}
    for key, r in prior.items():
        seen = evidence['seen'].get(key)
        old = (h or {}).get('seen', {}).get(key)
        x, f, p = now[key], forward[key], past[key] if past else None
        by_forward = key in pass_forward and enough(seen)
        by_past = key in pass_past and enough(old)
        # The same events moved six months later should show nothing. When they lean the same way at
        # half the size or more, the past describes the kind of company, not the news.
        placebo = (h or {}).get('placebo', {}).get(key) if p else None
        echo = bool(placebo) and abs(p['effect_bp']) >= 10 and placebo[0]*p['effect_bp'] > 0 and abs(placebo[0]) >= .5*abs(p['effect_bp'])
        by_past = by_past and not echo
        # History cannot stand once live evidence leans clearly the other way.
        if by_past and seen and seen['effective'] >= MIN_CASES_POSSIBLE and f['effect_bp']*p['effect_bp'] < 0 and abs(f['effect_bp']) > 1.28*f['sd_bp']:
            by_past = False
        sure = phi(abs(x['effect_bp'])/x['sd_bp'])
        cases = (seen or {}).get('effective', 0.)+(old or {}).get('effective', 0.)
        d = design()
        start_mean = float(sum(d['mean'][d['index'][n]] for n in r['columns']))
        start_sd = float(sqrt(sum(d['sd'][d['index'][n]]**2 for n in r['columns'])))
        if by_forward or by_past:
            tier = 'supported'
        elif cases-(old or {}).get('effective', 0.)*echo >= MIN_CASES_POSSIBLE and sure >= .90:
            tier = 'possible'
        elif cases >= MIN_CASES and (p or f)['e'] < 1/3 and abs(x['effect_bp']) < 15:
            tier = 'no_effect'
        else:
            tier = 'unproven'
        out[key] = {'key': key, 'kind': r['kind'], 'label': r['label'], 'meaning': r['meaning'], 'tier': tier,
                    'basis': [b for b, on in (('forward', by_forward), ('historical', by_past)) if on] or (['published research'] if start_mean and tier != 'no_effect' else []),
                    'effect_bp': x['effect_bp'], 'sd_bp': x['sd_bp'], 'sign_probability': sure, 'start_bp': start_mean, 'start_sd_bp': start_sd,
                    'forward': {'effect_bp': f['effect_bp'], 'sd_bp': f['sd_bp'], 'e': f['e'], **counts(seen)},
                    'historical': {'effect_bp': p['effect_bp'], 'sd_bp': p['sd_bp'], 'e': p['e'], 'placebo_bp': placebo and placebo[0], 'echo': echo, **counts(old)} if p else None}
    return out


def counts(seen):
    s = seen or {}
    return {'cases': s.get('cases', 0), 'effective': s.get('effective', 0.), 'days': s.get('days', 0), 'companies': len(s.get('companies', []))}


# ---------- does looking at relationships help at all? ----------

def log_score(y, covariance, X=None, precision=None, shift=None):
    """Joint predictive log density of one day of outcomes, before they are learned from."""
    if X is not None:
        solved = np.linalg.solve(precision, np.column_stack([shift, X.T]))
        y, covariance = y-X@solved[:, 0], covariance+X@solved[:, 1:]
    return -.5*(len(y)*log(2*pi)+np.linalg.slogdet(covariance)[1]+float(y@np.linalg.solve(covariance, y)))
