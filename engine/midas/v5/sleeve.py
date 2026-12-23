"""Same-day trading inside the Adaptive Quant fund.

It starts with 5% of the fund, because this fund exists to test active ideas
with small amounts. It loses that for good if it does badly, live or in the
replay of past prices with the real 16-minute delay. It grows to 10% only after
passing the replay AND 60 live sessions. A new version needs a new record.
"""
from math import sqrt
import numpy as np
from . import intraday, intraday_study, ledger as book

START, FULL = .05, .10
SESSIONS = 60
MAX_FALL = -.10
MAX_FAULTS = 6
STAGES = {'trial': 'Trying it with 5% of the fund', 'full': 'In use with 10% of the fund', 'stopped': 'Stopped for good'}


def returns(store):
    rows = (store.get_state(intraday.STATE) or {}).get('history') or []
    return {b['session']: b['equity']/a['equity']-1 for a, b in zip([{'equity': intraday.CAPITAL}, *rows], rows)}


def settle(ledger, side, earned, session):
    """Add the sleeve's own net result, each day once. It is flat every night, so its money is cash at each close."""
    days = sorted(d for d in earned if side.get('through', '9999') < d <= session)
    profit = 0.
    for d in days:
        profit += side['share']*ledger['equity']*earned[d]
    if days:
        side['through'] = days[-1]
    if profit:
        for k in ('cash', 'equity', 'realized'):
            ledger[k] += profit
        last = ledger['history'][-1]
        last['equity'], last['invested'] = ledger['equity'], 1-ledger['cash']/ledger['equity']
        ledger['peak'] = max(ledger['peak'], ledger['equity'])
        ledger['deepest'] = min(ledger.get('deepest', 0.), ledger['equity']/ledger['peak']-1)
        book.check(ledger)
    return profit


def record(rows):
    """Total, worst fall and a t-value for a list of daily net returns."""
    r = np.asarray(rows, float)
    if not len(r):
        return {'sessions': 0, 'total': 0., 'fall': 0., 't': 0.}
    w = np.cumprod(1+r)
    sd = r.std(ddof=1) if len(r) > 1 else 0.
    return {'sessions': len(r), 'total': float(w[-1]-1), 'fall': float((w/np.maximum.accumulate(np.r_[1., w])[1:]-1).min()), 't': float(r.mean()/sd*sqrt(len(r))) if sd > 1e-12 else 0.}


def begin(session):
    return {'stage': 'trial', 'share': START, 'since': session, 'through': session}


def decide(store, side, session):
    """The share for the next session, from recorded results only."""
    study, live = store.get_state(intraday_study.RESULT), returns(store)
    out = {**side, 'faults': (store.get_state(intraday.STATE) or {}).get('missed', 0), 'live': record([live[d] for d in sorted(live) if d > side['since']])}
    if out['stage'] == 'stopped':
        return out
    live = out['live']
    lost = bool(study) and study['strategy']['total_return'] <= 0
    if lost or live['fall'] <= MAX_FALL or live['sessions'] >= 20 and live['t'] <= -1.64:
        out.update(stage='stopped', share=0., stopped=session, why='It lost money when replayed on past prices.' if lost else 'It lost too much in live practice.')
    elif out['stage'] == 'trial' and study and study['passed'] and live['sessions'] >= SESSIONS and live['total'] > 0 and out['faults'] <= MAX_FAULTS:
        out.update(stage='full', share=FULL)
    return out
