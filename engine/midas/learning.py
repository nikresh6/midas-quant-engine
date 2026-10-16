"""Chronological, training-only parameter selection with auditable fold scores.

All candidate selection uses the earliest 55% of completed observations.
The later 45% is strictly reporting-only and cannot influence the winner.
These fixed-parameter walk-forward checks are NOT incremental ML training.
"""
import numpy as np
from .core import TRAIN_SHARE, backtest, metrics, signal


def walk_forward_optimize(candidates, prices):
    """Select parameters on two NON-overlapping validation folds within train.

    The first 65% of the training window precedes the validation folds.
    Each candidate is evaluated once on the 55% prefix; its own earlier
    signal state may warm up a later fold, never the reverse. No holdout
    prices (the remaining 45%) enter this function.
    """
    p = np.asarray(prices, dtype=float)
    if p.ndim != 1 or len(p) < 400 or not np.isfinite(p).all() or (p <= 0).any():
        raise ValueError("Insufficient finite historical observations")
    if not candidates:
        raise ValueError("At least one strategy candidate is required")

    training_prices = int(len(p) * TRAIN_SHARE)
    training = p[:training_prices].copy()
    count = training_prices - 1
    a, b = int(count * .65), int(count * .825)
    if min(b - a, count - b) < 30:
        raise ValueError("Insufficient separate validation fold observations")

    trials = []
    for candidate in candidates:
        net = backtest(candidate, training)
        folds = [metrics(net[a:b]), metrics(net[b:count])]
        whole = metrics(net)
        held = signal(candidate, training)[:-1]
        active_by_fold = [int(np.count_nonzero(held[a:b])),
                          int(np.count_nonzero(held[b:count]))]
        active_total = int(np.count_nonzero(held))
        active_validation = sum(active_by_fold)
        # Risk-adjusted, fold-averaged objective. Bad folds matter; no using
        # OOS data for selection or chasing the latest holdout Sharpe.
        fold_sharpe = [max(-5., min(5., f["sharpe"])) for f in folds]
        # A candidate with no active validation bars has no measurable edge.
        # Retain its diagnostic score but never call it an optimized winner.
        score = float(sum(fold_sharpe) / 2
                      - 2 * max(0., -.10 - min(f["max_drawdown"] for f in folds))
                      - .25 * sum(f["total_return"] <= 0 for f in folds))
        trials.append({"name": candidate.name, "family":candidate.family,
                       "fast":candidate.fast, "slow":candidate.slow,
                       "score":score, "train":whole, "validation_folds":folds,
                       "active_training_bars":active_total,
                       "active_validation_bars":active_validation,
                       "active_validation_by_fold":active_by_fold,
                       "informative":active_validation > 0})
    eligible = [i for i,t in enumerate(trials) if t["informative"]]
    # If every candidate stays in cash, report the first as a diagnostic
    # reference only, not a statistically selected strategy.
    winner = max(eligible, key=lambda i: (trials[i]["score"], -i)) if eligible else 0
    informative = bool(eligible)
    # Keep JSON summaries only. The real closed bars are retrieved from Alpaca.
    return {"selected":candidates[winner], "score":trials[winner]["score"],
            "selection_informative":informative,
            "selection_status":"OPTIMIZED" if informative else "NO_ACTIVE_VALIDATION_SIGNALS",
            "train":trials[winner]["train"],
            "training_prices":training_prices,
            "validation_return_boundaries":[a,b,count],
            "trials":trials, "method":"two_chronological_train_only_folds"}
