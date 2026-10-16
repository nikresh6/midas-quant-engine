"""Reproduce the dated SPY check from a real Alpaca connector JSON export.

Run from engine: PYTHONPATH=. python scripts/validate_variance_ratio.py export.json
No generated prices, network requests, orders, or production database writes.
"""
import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from midas.core import TRAIN_SHARE, signal, training_result
from midas.pipeline import evaluate
from midas.research import daily_idea


def validate(path):
    raw = path.read_bytes()
    exported = json.loads(raw)
    records = exported['bars']['SPY']
    bars = [{'t': b['timestamp'], 'c': b['close']} for b in records]
    if len({b['t'] for b in bars}) != len(bars) or bars != sorted(bars, key=lambda b: b['t']):
        raise ValueError('Export needs unique chronological bars')
    p = np.asarray([b['c'] for b in bars])
    idea = daily_idea(date(2026, 10, 16))
    result = evaluate('SPY', bars, idea, 'daily', 10_000)
    boundary = int(len(p) * TRAIN_SHARE)
    chosen = next(s for s in idea['candidates'] if s.fast == result['fast'])
    held = signal(chosen, p)[:-1][boundary-1:]
    result['validation_metadata'] = {
        'source_sha256': sha256(raw).hexdigest(),
        'first_bar': bars[0]['t'], 'last_bar': bars[-1]['t'],
        'training_last_close': bars[boundary-1]['t'],
        'first_oos_return_ends': bars[boundary]['t'],
        'training_price_count': boundary,
        'oos_exposure_bars': int(held.sum()),
        'oos_entry_count': int(np.sum(np.diff(np.r_[0., held]) > 0)),
        'candidate_train_metrics': [
            {'fast': s.fast, 'slow': s.slow, 'metrics': training_result(s, p)}
            for s in idea['candidates']],
    }
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('export', type=Path)
    args = parser.parse_args()
    print(json.dumps(validate(args.export), indent=2, allow_nan=False))
