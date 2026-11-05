"""Reporting-only research quality. Never an optimizer or execution approval."""
import numpy as np
from .core import metrics

SCORE_VERSION = 'research-score-v3-benchmark-alpha-windows'
# 35% explicitly rewards beating the ETF and SPY on the SAME holdout dates.
# These are retrospective diagnostics only. They cannot approve orders.
WEIGHTS = {'risk_adjusted': .20, 'regime_consistency': .10, 'robustness': .15,
           'drawdown': .10, 'evidence_quality': .10, 'benchmark_excess': .25,
           'risk_adjusted_excess': .10}


def effective_size(returns):
    """Conservative positive-sequence autocorrelation ESS, bounded by N/10.

    A fixed ten-session dependence floor avoids calling uncorrelated daily
    returns proof of independent strategy episodes. Not a confidence level.
    """
    x = np.asarray(returns, dtype=float)
    if x.ndim != 1 or not np.isfinite(x).all():
        raise ValueError('Finite returns required')
    if len(x) < 2 or np.std(x) < 1e-12:
        return 0.0
    centered = x - x.mean()
    variance = np.dot(centered, centered)
    correlations = []
    for lag in range(1, min(63, len(x)//4)):
        rho = float(np.dot(centered[lag:], centered[:-lag]) / variance)
        if rho <= 0:
            break
        correlations.append(rho)
    return round(float(len(x) / max(10., 1 + 2*sum(correlations))), 2)


def summarize(returns, trades, regimes, robust, forward=None, benchmark=None):
    r = np.asarray(returns, dtype=float)
    stats = metrics(r)
    ess = effective_size(r)
    forward = forward or {}
    sessions = int(forward.get('observations') or 0)
    usable = [x for x in regimes if x.get('bars', 0) >= 30 and x.get('metrics')]
    # Missing regime evidence earns no points; never impute average returns.
    consistency = sum(x['metrics']['total_return'] > 0 for x in usable) / max(3, len(usable))
    etf = (benchmark or {}).get('etf')
    spy = (benchmark or {}).get('spy')
    # Missing SPY comparisons never earn alpha points or confident status.
    has_comparable_benchmarks = isinstance(etf,dict) and isinstance(spy,dict)
    if has_comparable_benchmarks:
        relative = (etf,spy)
        # +10 percentage points of annualized CAGR excess earns full return
        # credit. Negative excess earns none. Equal weighting avoids treating
        # the five ETF sleeves as identical to an S&P 500-only portfolio.
        alpha_points = float(sum(np.clip(x['annualized_excess_return']/.10,0,1)
                                 for x in relative)/2)
        # Paired daily excess returns measure stability, not raw Sharpe alone.
        ir_points = float(sum(np.clip(x['information_ratio']/1.5,0,1)
                              for x in relative)/2)
    else:
        alpha_points=ir_points=0.
    components = {
        'benchmark_excess':alpha_points,
        'risk_adjusted_excess':ir_points,
        'risk_adjusted': float(np.clip(stats['sharpe']/2, 0, 1)),
        'regime_consistency': float(consistency),
        'robustness': float(bool(robust)),
        'drawdown': float(np.clip(1-abs(stats['max_drawdown'])/.30, 0, 1)),
        'evidence_quality': float(min(1, ess/252) * min(1, trades/30) * min(1, len(usable)/3)),
    }
    score = round(100 * sum(WEIGHTS[k]*v for k,v in components.items()), 1)
    if trades < 5 or ess < 30 or not has_comparable_benchmarks:
        score = min(score, 39.)
    elif not etf['outperformed'] and not spy['outperformed']:
        # A strategy that loses to both passive alternatives cannot receive
        # an excellent benchmark-oriented research score on other metrics.
        score = min(score, 59.)
    confidence = ('Limited' if ess < 60 or trades < 10 else
                  'Developing' if sessions < 60 or len(usable) < 3 else 'Supported')
    status = ('Established' if ess >= 252 and trades >= 30 and sessions >= 60 and len(usable) >= 3
              else 'Evaluating' if ess >= 60 and trades >= 10 else 'Developing')
    return {'version':SCORE_VERSION, 'score':score, 'components':components,
            'weights':WEIGHTS, 'benchmark':benchmark,
            'benchmark_evidence_available':has_comparable_benchmarks,
            'effective_observations':ess, 'historical_sessions':len(r),
            'trades':int(trades), 'regimes':usable, 'regime_coverage':len(usable),
            'confidence':confidence, 'status':status, 'forward_sessions':sessions,
            'historical':stats, 'paper_qualified':False,
            'current_market_fit':None, 'independent_holdout':False,
            'notes':'Benchmark-aware historical research heuristic, not a profit probability. ETF and SPY comparisons use aligned, cost-adjusted passive baselines; reused holdouts are not independent forward evidence.'}


def retirement_candidates(rows, limit=10):
    """Weekly review only: require long, weak forward AND historical evidence.

    Profitable niche regimes protect specialized strategies. Missing data
    never becomes evidence of failure. Returns keys, at most ten.
    """
    eligible = []
    for row in rows:
        s = row.get('research_quality') or {}
        f = row.get('forward') or {}
        h = s.get('historical') or {}
        if (s.get('status') == 'Retired' or s.get('effective_observations',0) < 252
                or s.get('trades',0) < 30 or s.get('regime_coverage',0) < 3
                or f.get('observations',0) < 120):
            continue
        if any(x['metrics']['total_return'] > .03 and x['metrics']['sharpe'] > .5 for x in s.get('regimes',[])):
            continue
        if (h.get('sharpe',1) <= 0 and h.get('total_return',1) < 0
                and f.get('sharpe',1) is not None and f.get('sharpe',1) <= 0
                and f.get('return',1) is not None and f.get('return',1) < 0
                and f.get('excess_total_return',1) is not None and f.get('excess_total_return',1) < 0):
            eligible.append(row)
    return [r['key'] for r in sorted(eligible,key=lambda r:(r['research_quality']['score'],r['key']))[:min(10,limit)]]
