"""Reporting-only historical periods. Never used for selection or promotion."""
import numpy as np
from .core import metrics


def period_diagnostics(bars, net, lower):
    dates = [b['t'][:10] for b in bars[1:]]
    p = np.asarray([float(b['c']) for b in bars])
    benchmark = p[1:]/p[:-1]-1

    def describe(label, lo, hi, requested_start=None, requested_end=None):
        count = hi-lo
        result = {'label':label, 'bars':count,
                  'requested_start':requested_start, 'requested_end':requested_end,
                  'start':dates[lo] if count else None,
                  'end':dates[hi-1] if count else None,
                  'partition':('holdout' if lo >= lower else 'training' if hi <= lower else 'mixed'),
                  'status':'available' if count >= 30 else 'insufficient',
                  'selection_uses_period':False}
        if count >= 30:
            base = benchmark[lo:hi].copy()
            base[0] -= .0008
            result.update(strategy=metrics(net[lo:hi]), benchmark=metrics(base))
        return result

    regimes = []
    for label, start, end in (
        ('2018 selloff', '2018-01-01', '2018-12-31'),
        ('2020 crash and recovery', '2020-01-01', '2020-12-31'),
        ('2022 bear market', '2022-01-01', '2022-12-31')):
        lo = int(np.searchsorted(dates, start))
        hi = int(np.searchsorted(dates, end, side='right'))
        row = describe(label, lo, hi, start, end)
        row['coverage'] = ('unavailable' if hi == lo else
                           'partial' if dates[0] > start or dates[-1] < end else 'within_dataset')
        regimes.append(row)
    # Fixed winner, 252-return reporting windows with 126-return stride, OOS only.
    rolling = [describe('252-bar holdout window', lo, lo+252)
               for lo in range(lower, len(net)-252+1, 126)]
    return {'regimes':regimes, 'rolling_holdout':rolling,
            'independent':False, 'parameters_refit':False,
            'notes':'Fixed strategy diagnostics. Rolling windows overlap. Training and mixed regimes are not out of sample.'}
