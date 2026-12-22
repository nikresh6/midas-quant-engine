"""Small, dependency-free inference toolkit used by every v5 evaluation.

References
- Lo (2002), The Statistics of Sharpe Ratios.
- Bailey & Lopez de Prado (2012, 2014), Probabilistic and Deflated Sharpe Ratio.
- Politis & Romano (1994), the stationary bootstrap.
All Sharpe inputs named ``daily`` are per-observation, not annualised.
"""
from math import e, erf, isfinite, log, sqrt
from statistics import NormalDist
import numpy as np

YEAR = 252
EULER = 0.5772156649015329
NORMAL = NormalDist()


def phi(x):
    return .5*(1+erf(x/sqrt(2)))


def sharpe_daily(returns):
    r = np.asarray(returns, dtype=float)
    if len(r) < 3:
        return None
    sd = r.std(ddof=1)
    return float(r.mean()/sd) if sd > 1e-12 else None


def performance(returns):
    """Compounded, unlevered description of a daily net return series."""
    r = np.asarray(returns, dtype=float)
    if not len(r):
        return {'sessions': 0, 'total_return': None, 'annual_return': None, 'annual_volatility': None,
                'sharpe': None, 'max_drawdown': None}
    wealth = np.cumprod(1+r)
    peak = np.maximum.accumulate(np.r_[1., wealth])[1:]
    s = sharpe_daily(r)
    return {'sessions': int(len(r)), 'total_return': float(wealth[-1]-1),
            'annual_return': float(wealth[-1]**(YEAR/len(r))-1) if wealth[-1] > 0 else -1.,
            'annual_volatility': float(r.std(ddof=1)*sqrt(YEAR)) if len(r) > 1 else None,
            'sharpe': s*sqrt(YEAR) if s is not None else None,
            'max_drawdown': float((wealth/peak-1).min())}


def moments(returns):
    r = np.asarray(returns, dtype=float)
    sd = r.std()
    if sd <= 1e-12:
        return 0., 3.
    z = (r-r.mean())/sd
    return float((z**3).mean()), float((z**4).mean())


def probabilistic_sharpe(returns, benchmark_daily=0.):
    """P(true Sharpe > benchmark), allowing for skew, fat tails and sample length."""
    s = sharpe_daily(returns)
    n = len(returns)
    if s is None or n < 20:
        return None
    skew, kurt = moments(returns)
    denominator = 1-skew*s+(kurt-1)/4*s*s
    if denominator <= 0:
        return None
    return phi((s-benchmark_daily)*sqrt(n-1)/sqrt(denominator))


def expected_max_sharpe(trials, variance):
    """Best daily Sharpe expected from `trials` skill-less attempts."""
    if trials < 2:
        return 0.
    return sqrt(max(0., variance))*((1-EULER)*NORMAL.inv_cdf(1-1/trials)+EULER*NORMAL.inv_cdf(1-1/(trials*e)))


def deflated_sharpe(returns, trials, trial_variance=None):
    """PSR against the luck benchmark. Default variance is the null 1/(n-1)."""
    n = len(returns)
    if n < 20:
        return None
    variance = 1/(n-1) if trial_variance is None else trial_variance
    hurdle = expected_max_sharpe(max(1, int(trials)), variance)
    probability = probabilistic_sharpe(returns, hurdle)
    return None if probability is None else {
        'probability': probability, 'trials': int(trials), 'hurdle_sharpe': hurdle*sqrt(YEAR)}


def block_bootstrap(values, statistic, draws=1000, block=21, seed=7):
    """Stationary bootstrap of rows; keeps short-range dependence inside blocks."""
    x = np.asarray(values, dtype=float)
    n = len(x)
    if n < block*3:
        return None
    rng = np.random.default_rng(seed)
    out = np.empty(draws)
    for i in range(draws):
        restart = rng.random(n) < 1/block
        restart[0] = True
        starts = rng.integers(0, n, size=n)
        origin = np.maximum.accumulate(np.where(restart, np.arange(n), 0))
        index = (starts[origin]+np.arange(n)-origin) % n
        out[i] = statistic(x[index])
    out = out[np.isfinite(out)]
    return out if len(out) >= draws*.9 else None


def excess_interval(strategy, benchmark, draws=1000, block=21):
    """90% interval for annualised mean excess return and P(excess <= 0)."""
    d = np.asarray(strategy, dtype=float)-np.asarray(benchmark, dtype=float)
    sample = block_bootstrap(d, lambda v: v.mean(), draws, block)
    if sample is None:
        return None
    return {'annual_excess': float(d.mean()*YEAR), 'low': float(np.quantile(sample, .05)*YEAR),
            'high': float(np.quantile(sample, .95)*YEAR), 'share_not_positive': float((sample <= 0).mean()),
            'draws': int(draws), 'block_sessions': int(block)}


def sessions_needed(sharpe_annual, power=.8, alpha=.05):
    """Sessions before a true Sharpe of this size would usually be distinguishable from zero."""
    if not sharpe_annual or sharpe_annual <= 0 or not isfinite(sharpe_annual):
        return None
    z = NORMAL.inv_cdf(1-alpha)+NORMAL.inv_cdf(power)
    daily = sharpe_annual/sqrt(YEAR)
    return int(np.ceil((z*z)*(1+daily*daily/2)/(daily*daily)))
