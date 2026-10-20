"""Validate the frozen 2026-10-20 hypothesis using a real Alpaca export.

Run from engine: PYTHONPATH=. python scripts/validate_gradual_momentum.py export.json
No network requests, generated prices, orders or production storage writes.
"""
import argparse
from datetime import date, datetime
from hashlib import sha256
import json
from pathlib import Path
from zoneinfo import ZoneInfo
import numpy as np
from midas.core import TRAIN_SHARE, metrics, signal, to_returns
from midas.pipeline import SYMBOLS, evaluate
from midas.research import daily_idea

DAY = date(2026, 10, 20)


def net_returns(prices, positions, cost_bps=8, delay=0):
    """Full close-return stream. Delay is extra completed bars after decision."""
    p = np.asarray(prices, dtype=float)
    pos = np.asarray(positions, dtype=float)
    if pos.shape != p.shape or not np.isfinite(pos).all() or ((pos < 0) | (pos > 1)).any():
        raise ValueError('Positions must align and remain long/cash')
    if not isinstance(delay, int) or delay < 0 or not np.isfinite(cost_bps) or cost_bps < 0:
        raise ValueError('Invalid latency or costs')
    held = np.r_[np.zeros(delay), pos][:len(p)-1]
    return held * to_returns(p) - np.abs(np.diff(np.r_[0., held])) * cost_bps / 10000


def next_open_returns(opens, positions, cost_bps=8):
    """Decide at close t, enter at open t+1, earn open t+1 to open t+2.

    Position changes are costed at that next open. These are bar-price
    assumptions, not quotes, guaranteed fills or a realistic market simulator.
    Return index j ends at bar j+2. The final close has no mature outcome.
    """
    o = np.asarray(opens, dtype=float)
    pos = np.asarray(positions, dtype=float)
    if (o.ndim != 1 or len(o) < 3 or pos.shape != o.shape or
            not np.isfinite(o).all() or (o <= 0).any() or
            not np.isfinite(pos).all() or ((pos < 0) | (pos > 1)).any() or
            not np.isfinite(cost_bps) or cost_bps < 0):
        raise ValueError('Need aligned positive opens and long/cash positions')
    held = pos[:-2]
    return held * (o[2:] / o[1:-1] - 1) - np.abs(np.diff(np.r_[0., held])) * cost_bps / 10000


def momentum_control(prices, skip, window):
    """Same formation and skip, without the signed-day condition."""
    p = np.asarray(prices, dtype=float)
    pos = np.zeros(len(p))
    for t in range(window+skip, len(p)):
        pos[t] = float(p[t-skip] > p[t-skip-window])
    return pos


def fixed_allocation_returns(prices, fraction, cost_bps=8):
    """One initial allocation and then fixed units plus zero-interest cash.

    Accepts the holdout price slice, including its starting close. Allocation
    is frozen on training data. No uncosted daily rebalancing is assumed.
    """
    p = np.asarray(prices, dtype=float)
    to_returns(p)  # Same finite, positive vector validation as the engine.
    if not np.isfinite(fraction) or not 0 <= fraction <= 1 or not 0 <= cost_bps < 10000:
        raise ValueError('Invalid initial allocation or cost')
    wealth = 1-fraction + fraction*(1-cost_bps/10000)*p/p[0]
    return wealth[1:] / np.r_[1.,wealth[1:-1]] - 1


def paired_excess(a, b, n=10_000, block=10, seed=2026):
    """Paired moving-block mean excess CI, retaining same-date dependence.

    CI is conditional on this already reused sample, not multiple-test-adjusted.
    It does not create independent evidence or enter parameter selection.
    """
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if a.ndim != 1 or a.shape != b.shape or len(a) < block or n < 1 or block < 2:
        raise ValueError('Need equal paired return streams and valid bootstrap config')
    if not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError('Nonfinite paired returns')
    delta = a - b
    rng = np.random.default_rng(seed)
    blocks = int(np.ceil(len(delta) / block))
    starts = rng.integers(0, len(delta)-block+1, size=(n, blocks))
    sampled = delta[starts[..., None] + np.arange(block)].reshape(n, -1)[:, :len(delta)]
    means = sampled.mean(axis=1)
    return {'simulations': n, 'block_size': block, 'seed': seed,
            'mean_daily_excess': float(delta.mean()),
            'mean_daily_excess_p05': float(np.quantile(means, .05)),
            'mean_daily_excess_p95': float(np.quantile(means, .95))}


def read_export(path):
    raw = path.read_bytes()
    data = json.loads(raw)
    if set(data['bars']) != set(SYMBOLS):
        raise ValueError('Export must contain exactly the five existing ETFs')
    for symbol, rows in data['bars'].items():
        times = [datetime.fromisoformat(b['timestamp'].replace('Z', '+00:00')) for b in rows]
        if any(t.tzinfo is None for t in times):
            raise ValueError('Timezone-aware source timestamps required')
        if any(t.astimezone(ZoneInfo('America/New_York')).time().isoformat() != '00:00:00'
               for t in times):
            raise ValueError('Daily session timestamps required, not intraday bars')
        sessions = [t.astimezone(ZoneInfo('America/New_York')).date() for t in times]
        if (len(times) < 400 or times != sorted(times) or len(set(sessions)) != len(times)
                or any(d >= DAY for d in sessions)):
            raise ValueError('Need unique chronological completed daily bars before hypothesis date')
        for b in rows:
            o, h, lo, c = [float(b[k]) for k in ('open', 'high', 'low', 'close')]
            if not np.isfinite([o,h,lo,c]).all() or not 0 < lo <= min(o,c) <= max(o,c) <= h:
                raise ValueError(symbol + ': invalid OHLC source bar')
    return raw, data


def validate(path):
    raw, data = read_export(path)
    idea = daily_idea(DAY)
    results = []
    for symbol in SYMBOLS:
        records = data['bars'][symbol]
        bars = [{'t': b['timestamp'], 'c': float(b['close'])} for b in records]
        p = np.asarray([b['c'] for b in bars])
        opens = np.asarray([float(b['open']) for b in records])
        boundary = int(len(p) * TRAIN_SHARE)
        lower = boundary-1
        # Only the first 55% can pick the window. No cross-asset OOS selection.
        result = evaluate(symbol, bars, idea, 'daily', 10_000)
        chosen = next(s for s in idea['candidates'] if (s.fast,s.slow) == (result['fast'],result['slow']))
        positions = signal(chosen, p)
        training_positions = signal(chosen, p[:boundary])[:-1]
        validation_start = result['optimization']['validation_return_boundaries'][0]
        fraction = float(training_positions[validation_start:].mean())
        controls = {
            'buy_and_hold': np.ones(len(p)),
            'same_window_momentum_without_breadth': momentum_control(p, chosen.fast, chosen.slow),
        }
        oos = net_returns(p, positions)[lower:]
        result['benchmark_diagnostics'] = {
            name: {'metrics': metrics(net_returns(p, pos)[lower:]),
                   'paired_excess': paired_excess(oos, net_returns(p, pos)[lower:])}
            for name, pos in controls.items()
        }
        static = fixed_allocation_returns(p[boundary-1:], fraction)
        result['benchmark_diagnostics']['static_train_allocation_buy_and_hold'] = {
            'metrics': metrics(static), 'paired_excess': paired_excess(oos, static)}
        # The scalar exposure is frozen on training, never matched on holdout.
        result['training_static_exposure'] = fraction
        result['execution_diagnostics'] = {
            'close_costs': {str(cost): metrics(net_returns(p, positions, cost)[lower:])
                            for cost in (8,16,32)},
            'extra_close_bar_delay_8bps': metrics(net_returns(p, positions, 8, 1)[lower:]),
            # Exclude open[boundary-1]->open[boundary], which starts before
            # the first holdout bar. Index lower ends at bar boundary+1.
            'next_open_costs': {str(cost): metrics(next_open_returns(opens, positions, cost)[lower:])
                                for cost in (8,16,32)},
            'next_open_buy_and_hold_8bps': metrics(next_open_returns(opens, np.ones(len(p)))[lower:]),
            'next_open_first_entry_bar': bars[boundary]['t'],
            'next_open_first_return_ends': bars[boundary+1]['t'],
            'next_open_observations': len(p)-boundary-1,
            'final_liquidation_assumed': False,
        }
        result['validation_metadata'] = {
            'source_sha256': sha256(raw).hexdigest(), 'first_bar': bars[0]['t'],
            'last_bar': bars[-1]['t'], 'training_prices': boundary,
            'training_last_close': bars[boundary-1]['t'],
            'first_oos_return_ends': bars[boundary]['t'],
            'corporate_action_adjustment': 'connector unspecified, not verified',
            'new_forward_sessions_from_this_run': 0,
        }
        results.append(result)
    return {'hypothesis_date': DAY.isoformat(), 'family': idea['family'],
            'source_sha256': sha256(raw).hexdigest(),
            'selection': 'first 55% per ETF, all five OOS reports retained, no asset winner',
            'results': results}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('export', type=Path)
    args = parser.parse_args()
    print(json.dumps(validate(args.export), indent=2, allow_nan=False))
