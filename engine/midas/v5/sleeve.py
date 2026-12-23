"""A small, earned place for same-day trading inside the ETF fund.

Three gates, in order, each written before any result existed:
1. History. The rule is replayed on real prices with the real 16-minute delay.
2. Trial. 60 live sessions with its own $10,000, no serious fault or loss.
3. Pilot. 2.5% of the fund for 60 sessions, then at most 10%.
Failing the pilot removes it for good. A new version then needs a new study.
"""
from math import sqrt
import numpy as np
from . import intraday, intraday_study, ledger as book

PILOT, FULL = .025, .10
SESSIONS = 60
MAX_FALL = -.10
MAX_FAULTS = 3
STAGES = {'history': 'Testing on past prices', 'failed': 'Failed on past prices', 'trial': 'Live trial with its own money', 'pilot': 'Pilot, 2.5% of the fund',
          'full': 'In use, 10% of the fund', 'stopped': 'Removed after a poor pilot'}


def returns(store):
    rows = (store.get_state(intraday.STATE) or {}).get('history') or []
    return {b['session']: b['equity']/a['equity']-1 for a, b in zip([{'equity': intraday.CAPITAL}, *rows], rows)}


def settle(ledger, side, earned, previous, session):
    """Add the sleeve's own net result. It is flat every night, so its money is cash at each close."""
    profit = sum(side['share']*ledger['equity']*r for d, r in earned.items() if previous < d <= session)
    if not profit:
        return 0.
    ledger['cash'] += profit
    ledger['equity'] += profit
    ledger['realized'] += profit
    last = ledger['history'][-1]
    last['equity'] = ledger['equity']
    last['invested'] = 1-ledger['cash']/ledger['equity']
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


def decide(store, side, session):
    """The share for the next session, from recorded results only."""
    study, live = store.get_state(intraday_study.RESULT), returns(store)
    faults = (store.get_state(intraday.STATE) or {}).get('missed', 0)
    out = {**side, 'share': side.get('share', 0.), 'stage': side.get('stage', 'history'), 'faults': faults, 'trial': record([live[d] for d in sorted(live)])}
    def move(stage, share):
        out.update(stage=stage, share=share, since=session)
    if out['stage'] in ('history', 'failed'):
        out['stage'] = 'history' if not study else 'trial' if study['passed'] else 'failed'
    if out['stage'] == 'trial':
        t = out['trial']
        if t['sessions'] >= SESSIONS and t['total'] > 0 and t['fall'] > MAX_FALL and faults <= MAX_FAULTS:
            move('pilot', PILOT)
    elif out['stage'] in ('pilot', 'full'):
        p = out['pilot'] = record([live[d] for d in sorted(live) if d > side['since']]) if out['stage'] == 'pilot' else record([live[d] for d in sorted(live)][-SESSIONS*2:])
        if p['fall'] <= MAX_FALL or p['sessions'] >= 20 and p['t'] <= -1.64:
            move('stopped', 0.)
        elif out['stage'] == 'pilot' and p['sessions'] >= SESSIONS and p['total'] > 0 and faults <= MAX_FAULTS*2:
            move('full', FULL)
    return out
