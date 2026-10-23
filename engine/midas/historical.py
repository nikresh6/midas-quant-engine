"""Bounded, deterministic training checks. Overlapping windows are correlated.

The cache is process-local and bounded; persisted experiment results remain the
audit record. A restart recomputes checks rather than inventing progress.
"""
from copy import deepcopy
from functools import lru_cache
import numpy as np
from .core import metrics


def historical_checks(training, held, start):
    p = np.asarray(training, dtype='<f8')
    h = np.asarray(held, dtype='<f8')
    if (p.ndim != 1 or h.ndim != 1 or len(h) != len(p)-1
            or not np.isfinite(p).all() or (p <= 0).any()
            or not np.isfinite(h).all() or (h < 0).any() or (h > 1).any()
            or not 0 <= start < len(h)):
        raise ValueError('Invalid training check inputs')
    return deepcopy(_checks(p.tobytes(), h.tobytes(), int(start)))


@lru_cache(maxsize=256)
def _checks(price_bytes, position_bytes, start):
    p = np.frombuffer(price_bytes, dtype='<f8')
    h = np.frombuffer(position_bytes, dtype='<f8')
    raw = p[1:] / p[:-1] - 1
    # Fixed coverage, independent of returns and candidate performance.
    available = [(lo, lo+length) for length in (30, 60, 90, 126)
                 for lo in range(start, len(h)-length+1)]
    indices = np.linspace(0, len(available)-1, min(25, len(available)), dtype=int)
    windows = [available[i] for i in indices]
    scenarios = {}
    for name, positions, bps in (
        ('base_8bps', h, 8), ('cost_16bps', h, 16),
        ('cost_32bps', h, 32), ('delay_one_bar', np.r_[0., h[:-1]], 8)):
        checks = []
        for lo, hi in windows:
            segment = positions[lo:hi]
            # Each window starts in cash and pays entry AND closing turnover.
            net = segment * raw[lo:hi] - np.abs(np.diff(np.r_[0., segment])) * bps/10000
            net[-1] -= segment[-1] * bps/10000
            m = metrics(net)
            checks.append({'start_return': lo, 'end_return_exclusive': hi, **m})
        scenarios[name] = {'checks': checks,
                           'profitable_checks': sum(c['total_return'] > 0 for c in checks)}
    all_checks = [c for s in scenarios.values() for c in s['checks']]
    p10 = float(np.quantile([np.clip(c['sharpe'], -5, 5) for c in all_checks], .10)) if all_checks else None
    worst_dd = min((c['max_drawdown'] for c in all_checks), default=None)
    return {'version': 'training-windows-v1', 'uses_holdout': False,
            'independent': False, 'window_count': len(windows),
            'completed_checks': len(all_checks), 'target_checks': 100,
            'profitable_checks': sum(c['total_return'] > 0 for c in all_checks),
            'sharpe_p10': p10, 'worst_drawdown': worst_dd,
            'score': p10 - 2*max(0., -.10-worst_dd) if all_checks else None,
            'passed': bool(windows) and all(s['profitable_checks']/len(windows) >= .60 for s in scenarios.values()),
            'scenarios': scenarios}
