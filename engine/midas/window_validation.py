"""Reproducible historical-window diagnostics, never forward evidence or trading approval.

Windows are selected from predetermined offsets and a fixed-seed sample, never
from realized strategy returns. Training and previously inspected holdout are
reported separately, preventing holdout leakage into parameter selection.
Overlapping windows remain correlated, regardless of how often they are run.
"""
import numpy as np
from .core import metrics

VERSION = "historical-window-v1"
HORIZONS = (63, 126, 252, 504, 756)
MAX_PER_HORIZON = 6
ENTRY_COST = 0.0008


def _offsets(available, horizon, seed):
    """Up to six reproducible, return-blind windows spanning a partition."""
    maximum = available - horizon
    if maximum < 0:
        return []
    if maximum == 0:
        return [0]
    offsets = {0, maximum, maximum // 3, (2 * maximum) // 3}
    # Keep two random windows as a sensitivity check, not independent trials.
    rng = np.random.default_rng(seed + horizon * 97)
    if maximum > 1:
        offsets.update(int(x) for x in rng.integers(0, maximum + 1, size=2))
    return sorted(offsets)[:MAX_PER_HORIZON]


def _summary(net, underlying, spy, positions, dates, first, last, seed):
    available = last - first

    def measure(lo, hi):
        sample = net[lo:hi].copy()
        # The original backtest already charges for a new position. Charge
        # an inherited position when a new window counterfactually starts.
        if lo > 0 and positions[lo] > 0 and positions[lo - 1] > 0:
            sample[0] -= ENTRY_COST
        etf = underlying[lo:hi].copy()
        etf[0] -= ENTRY_COST
        strategy_metrics = metrics(sample)
        etf_metrics = metrics(etf)
        record = {
            "start": dates[lo], "end": dates[hi - 1],
            "strategy_return": strategy_metrics["total_return"],
            "etf_return": etf_metrics["total_return"],
            "drawdown": strategy_metrics["max_drawdown"],
        }
        if spy is not None:
            spy_sample = spy[lo:hi].copy()
            spy_sample[0] -= ENTRY_COST
            record["spy_return"] = metrics(spy_sample)["total_return"]
        return record

    results = []
    for horizon in HORIZONS:
        offsets = _offsets(available, horizon, seed)
        if not offsets:
            continue
        records = [measure(first + x, first + x + horizon) for x in offsets]
        # Strictly disjoint chronological blocks expose period sensitivity
        # without disguising overlapping seeded windows as separate samples.
        disjoint = [measure(first + i * horizon, first + (i + 1) * horizon)
                    for i in range(available // horizon)]
        strategy_returns = [r["strategy_return"] for r in records]
        has_spy = spy is not None
        results.append({
            "horizon_sessions": horizon,
            "window_count": len(records),
            "disjoint_window_count": len(disjoint),
            "disjoint_positive_count": sum(r["strategy_return"] > 0 for r in disjoint),
            "disjoint_beat_etf_count": sum(r["strategy_return"] > r["etf_return"] for r in disjoint),
            "disjoint_beat_spy_count": (
                sum(r["strategy_return"] > r["spy_return"] for r in disjoint)
                if has_spy else None),
            "profitable_count": sum(r > 0 for r in strategy_returns),
            "beat_etf_count": sum(r["strategy_return"] > r["etf_return"] for r in records),
            "beat_spy_count": (sum(r["strategy_return"] > r["spy_return"] for r in records)
                               if has_spy else None),
            "median_return": float(np.median(strategy_returns)),
            "median_etf_return": float(np.median([r["etf_return"] for r in records])),
            "median_spy_return": (float(np.median([r["spy_return"] for r in records]))
                                  if has_spy else None),
            "median_excess_etf": float(np.median([
                r["strategy_return"] - r["etf_return"] for r in records])),
            "worst_return": min(strategy_returns),
            "worst_drawdown": min(r["drawdown"] for r in records),
            "examples": [records[i] for i in sorted(set((
                0,
                min(range(len(records)), key=lambda j: records[j]["strategy_return"]),
                len(records) - 1,
            )))],
        })
    return {
        "sessions": available,
        "start": dates[first] if available else None,
        "end": dates[last - 1] if available else None,
        "horizons": results,
    }

def historical_window_evidence(prices, net_returns, positions, training_end,
                               dates, spy_prices=None, seed=2026):
    """Assess fixed strategy returns on several sampled historical horizons.

    The split is immutable to this function. These diagnostics must never
    determine the training winner, qualify paper orders, or count as genuine
    forward sessions. The reused holdout is explicitly not untouched.
    """
    p = np.asarray(prices, dtype=float)
    net = np.asarray(net_returns, dtype=float)
    held = np.asarray(positions, dtype=float)
    if (p.ndim != 1 or net.ndim != 1 or held.ndim != 1 or
            len(p) != len(net) + 1 or len(held) != len(net) or
            len(dates) != len(p) or len(net) < 90 or
            not isinstance(training_end, (int, np.integer)) or
            training_end < 30 or len(net) - training_end < 30 or
            not np.isfinite(p).all() or (p <= 0).any() or
            not np.isfinite(net).all() or (net <= -1).any() or
            not np.isfinite(held).all() or
            (held < 0).any() or (held > 1).any()):
        raise ValueError("Invalid or unpartitioned historical window inputs")
    if any(not isinstance(d, str) or not d for d in dates):
        raise ValueError("Historical window dates must be supplied")
    underlying = p[1:] / p[:-1] - 1
    spy = None
    spy_status = "unavailable_not_aligned"
    if spy_prices is not None:
        aligned = np.asarray(spy_prices, dtype=float)
        if (aligned.shape == p.shape and np.isfinite(aligned).all()
                and (aligned > 0).all()):
            spy = aligned[1:] / aligned[:-1] - 1
            spy_status = "aligned"
    # The return for bar i spans date[i] to date[i+1]. Show the resolved date.
    return_dates = [str(x)[:10] for x in dates[1:]]
    return {
        "version": VERSION,
        "method": "fixed_anchors_and_seeded_return_blind_windows",
        "horizons_sessions": list(HORIZONS),
        "maximum_windows_per_horizon": MAX_PER_HORIZON,
        "seed": int(seed),
        "spy_status": spy_status,
        "selection_eligible": False,
        "paper_qualification_eligible": False,
        "independent_observations_added": 0,
        "overlapping_samples": True,
        "reused_holdout": True,
        "entry_model": "8bps at window start if already invested; no forced exit; passive benchmarks enter at 8bps",
        "training": _summary(net, underlying, spy, held, return_dates,
                             0, int(training_end), seed),
        "holdout": _summary(net, underlying, spy, held, return_dates,
                            int(training_end), len(net), seed + 41),
    }
