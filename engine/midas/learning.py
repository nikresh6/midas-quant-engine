"""Chronological, training-only parameter selection with auditable fold scores.

All candidate selection uses the earliest 55% of completed observations.
The later 45% is strictly reporting-only and cannot influence the winner.
These fixed-parameter walk-forward checks are NOT incremental ML training.
"""
import numpy as np
from .core import TRAIN_SHARE, backtest, metrics, signal
from .historical import historical_checks

# Conservative research screening thresholds; not proof of profitability.
MIN_TRAIN_ENTRIES = 3
MIN_VALIDATION_FOLD_ENTRIES = 1
MIN_HOLDOUT_ENTRIES = 5
MIN_HOLDOUT_ACTIVE_BARS = 20
SELECTION_METHOD = 'train_only_windows_v4_etf_alpha'


def training_scenarios(training, held, bounds):
    """Fixed stress scenarios using the training prefix exclusively.

    Each scenario is scored on the same two chronological validation folds.
    Taking the minimum clipped Sharpe penalizes reliance on one favorable fold
    or one execution assumption. This is a conservative heuristic, not a PBO
    estimate or evidence that the strategy generalizes.
    """
    raw = training[1:] / training[:-1] - 1
    delayed = np.r_[0., held[:-1]]
    scenarios = {}
    for name, positions, bps in (('base_8bps', held, 8),
                                  ('cost_32bps', held, 32),
                                  ('delay_one_bar', delayed, 8)):
        costs = np.abs(np.diff(np.r_[0., positions])) * bps / 10000
        net = positions * raw - costs
        a, b, end = bounds
        folds = [metrics(net[a:b]), metrics(net[b:end])]
        scenarios[name] = {'folds': folds,
                           'worst_fold_sharpe': min(float(np.clip(f['sharpe'], -5, 5)) for f in folds),
                           'positive_folds': sum(f['total_return'] > 0 for f in folds)}
    worst = min(s['worst_fold_sharpe'] for s in scenarios.values())
    worst_dd = min(f['max_drawdown'] for s in scenarios.values() for f in s['folds'])
    score = worst - 2 * max(0., -.10 - worst_dd)
    return {'method': SELECTION_METHOD, 'scenarios': scenarios,
            'worst_fold_sharpe': worst, 'score': float(score),
            'passed': all(s['positive_folds'] == 2 for s in scenarios.values()),
            'uses_holdout': False}


def entry_indices(held):
    """Entry locations for positions held over each next-bar return.

    Counting position changes (rather than invested sessions) prevents a
    single buy-and-hold event from masquerading as dozens of trades.
    """
    p = np.asarray(held, dtype=float)
    if p.ndim != 1 or not np.isfinite(p).all():
        raise ValueError("Positions must be a finite vector")
    active = p > 0
    return np.flatnonzero(active & ~np.r_[False, active[:-1]])



def walk_forward_optimize(candidates, prices, training_count=None, retired=()):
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

    training_prices = int(len(p) * TRAIN_SHARE) if training_count is None else training_count
    if type(training_prices) is not int or not 1 <= training_prices <= int(len(p)*TRAIN_SHARE):
        raise ValueError("Frozen training boundary must remain inside first 55 percent")
    training = p[:training_prices].copy()
    count = training_prices - 1
    a, b = int(count * .65), int(count * .825)
    if min(b - a, count - b) < 30:
        raise ValueError("Insufficient separate validation fold observations")

    baseline_returns=training[1:]/training[:-1]-1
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
        entry_times = entry_indices(held)
        train_entries = int(len(entry_times))
        fold_entries = [int(np.count_nonzero((entry_times >= lo) & (entry_times < hi)))
                        for lo,hi in ((a,b),(b,count))]
        # Require independent ENTER events rather than only a few invested
        # bars. Exclude the warm-up period from the fold activity requirement.
        informative = (train_entries >= MIN_TRAIN_ENTRIES and
                       all(n >= MIN_VALIDATION_FOLD_ENTRIES for n in fold_entries) and
                       active_validation >= 10)
        # Risk-adjusted, fold-averaged objective. Bad folds matter; no using
        # OOS data for selection or chasing the latest holdout Sharpe.
        fold_sharpe = [max(-5., min(5., f["sharpe"])) for f in folds]
        # A candidate with no active validation bars has no measurable edge.
        # Retain its diagnostic score but never call it an optimized winner.
        legacy_score = float(sum(fold_sharpe) / 2
                      - 2 * max(0., -.10 - min(f["max_drawdown"] for f in folds))
                      - .25 * sum(f["total_return"] <= 0 for f in folds))
        robustness = training_scenarios(training, held, (a, b, count))
        coverage = historical_checks(training, held, a)
        robustness['historical_checks'] = coverage
        robustness['score'] = min(robustness['score'], coverage['score']) if coverage['score'] is not None else robustness['score']
        robustness['passed'] = robustness['passed'] and coverage['passed']
        # Selection only sees the first 55% training prefix.
        # Reward repeatable ETF outperformance on both separate validation
        # folds. Never use protected holdout or retrospective SPY results to
        # tune strategy parameters.
        fold_alpha=[]
        for lo,hi in ((a,b),(b,count)):
            passive=baseline_returns[lo:hi].copy()
            passive[0]-=.0008  # Same single 8bps benchmark entry cost.
            fold_alpha.append(float(metrics(net[lo:hi])['cagr']-
                                    metrics(passive)['cagr']))
        worst_alpha=min(fold_alpha)
        alpha_adjustment=float(np.clip(worst_alpha/.10,-1.,1.)*.35)
        score=float(robustness['score']+alpha_adjustment)
        trials.append({"name": candidate.name, "family":candidate.family,
                       "fast":candidate.fast, "slow":candidate.slow,
                       "score":score, "legacy_score":legacy_score,
                       "training_alpha":{'benchmark':'same_ETF_buy_hold','fold_annualized_excess':fold_alpha,
                                         'worst_fold_annualized_excess':worst_alpha,
                                         'selection_score_adjustment':alpha_adjustment,
                                         'uses_holdout':False},
                       "training_robustness":robustness,
                       "train":whole, "validation_folds":folds,
                       "active_training_bars":active_total,
                       "active_validation_bars":active_validation,
                       "active_validation_by_fold":active_by_fold,
                       "training_entries":train_entries,
                       "validation_entries":sum(fold_entries),
                       "validation_entries_by_fold":fold_entries,
                       "informative":bool(informative)})
    eligible = [i for i,t in enumerate(trials) if t["informative"] and
                f'{t["family"]}:{t["fast"]}:{t["slow"]}' not in retired]
    # If every candidate stays in cash, report the first as a diagnostic
    # reference only, not a statistically selected strategy.
    winner = max(eligible, key=lambda i: (trials[i]["score"], -i)) if eligible else 0
    informative = bool(eligible)
    any_active = any(t["active_validation_bars"] > 0 for t in trials)
    # A candidate that repeatedly underperforms its own passive benchmark
    # within training cannot pass the robust-selection gate, even with a
    # superficially high absolute Sharpe ratio.
    robust = (informative and trials[winner]['training_robustness']['passed'] and
              trials[winner]['training_alpha']['worst_fold_annualized_excess']>0)
    status = ("ROBUST_TRAINING_SELECTION" if robust else
              "FRAGILE_TRAINING_SELECTION" if informative else
              "INSUFFICIENT_VALIDATION_TRADES" if any_active else
              "NO_ACTIVE_VALIDATION_SIGNALS")
    # Keep JSON summaries only. The real closed bars are retrieved from Alpaca.
    return {"selected":candidates[winner], "score":trials[winner]["score"],
            "selection_informative":informative,
            "selection_robust":bool(robust),
            "selection_status":status,
            "train":trials[winner]["train"],
            "training_prices":training_prices,
            "validation_return_boundaries":[a,b,count],
            "trials":trials, "method":SELECTION_METHOD}
