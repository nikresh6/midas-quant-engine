"""Midas strategy and risk primitives, deliberately pure and testable.

No backtest result is a live return or permission to trade. Prices and timestamps
must come from a real feed, and all strategies use only previously closed bars.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from math import sqrt, erf
from functools import lru_cache
import numpy as np

TRADING_DAYS = 252
TRAIN_SHARE = .55
PERSISTENCE_Z = 1.6448536269514722  # Fixed one-sided 5% asymptotic threshold.

@dataclass(frozen=True)
class Strategy:
    name: str
    family: str
    fast: int
    slow: int
    max_weight: float = 0.20

    def validate(self):
        if not 1 <= self.fast < self.slow <= 260:
            raise ValueError('Expected 1 <= fast < slow <= 260')
        if not 0 < self.max_weight <= 0.25:
            raise ValueError('Invalid max weight')
        if self.family == 'occupation_reclaim' and (
                type(self.fast) is not int or type(self.slow) is not int or
                not 1 <= self.fast < 100 or self.slow < 30):
            raise ValueError('Occupation reclaim needs integer percent 1..99 and >=30 intervals')
        if self.family == 'feedback_asymmetry' and (
                type(self.fast) is not int or type(self.slow) is not int or
                not 1 <= self.fast < 100 or self.slow < 30):
            raise ValueError('Feedback asymmetry needs integer correlation points and >=30 returns')
        if self.family == 'record_pressure' and (
                type(self.fast) is not int or type(self.slow) is not int or self.slow < 20):
            raise ValueError('Record pressure needs integer record threshold and >=20 return intervals')
        if self.family == 'bounce_relief' and (
                type(self.fast) is not int or type(self.slow) is not int or
                self.fast < 21 or self.slow-self.fast < 21):
            raise ValueError('Bounce relief needs integer windows with >=21 returns in each segment')
        if self.family == 'permutation_order' and (
                type(self.fast) is not int or type(self.slow) is not int or
                not 1 <= self.fast < 100 or self.slow < 99):
            raise ValueError('Permutation order needs integer entropy percent 1..99 and >=99 returns')
        if self.family == 'tail_compensation' and (
                type(self.fast) is not int or type(self.slow) is not int or
                self.fast < 5 or self.slow < 3*self.fast):
            raise ValueError('Tail compensation needs integer tail count >=5 and slow >=3*fast')
        if self.family == 'passage_speed' and (
                type(self.fast) is not int or type(self.slow) is not int or
                not 1 <= self.fast < 100 or self.slow < 30):
            raise ValueError('Passage speed needs integer log-percent threshold and >=30 returns')
        if self.family == 'median_block' and (
                type(self.fast) is not int or type(self.slow) is not int or
                self.fast < 3 or self.slow < 2*self.fast):
            raise ValueError('Median block needs integer block count >=3 and >=2 returns per block')
        if self.family == 'bipower_gap' and (
                type(self.fast) is not int or type(self.slow) is not int or
                not 1 <= self.fast < 100 or self.slow < 20):
            raise ValueError('Bipower gap needs integer threshold 1..99 and >=20 returns')
        if self.family == 'fip_continuity' and (
                type(self.fast) is not int or type(self.slow) is not int or
                not 1 <= self.fast < 100 or self.slow < 20):
            raise ValueError('FIP continuity needs integer threshold 1..99 and >=20 returns')
        if self.family == 'vol_stability' and (
                type(self.fast) is not int or type(self.slow) is not int or
                self.fast < 2 or self.slow-self.fast < 20):
            raise ValueError('Volatility stability needs integer windows and >=21 volatility estimates')
        if self.family == 'lskew_premium' and (
                type(self.fast) is not int or type(self.slow) is not int or
                not 1 <= self.fast < 100 or self.slow < 20):
            raise ValueError('L-skew premium needs integer threshold 1..99 and >=20 returns')
        if self.family == 'wealth_consensus' and (
                type(self.fast) is not int or type(self.slow) is not int or self.fast < 3):
            raise ValueError('Wealth consensus needs integer horizons and at least three allocation experts')
        if self.family == 'news_relief' and (
                type(self.fast) is not int or type(self.slow) is not int or
                self.fast < 5 or self.slow < 2*self.fast+1):
            raise ValueError('News relief needs integer windows, fast >=5 and slow >=2*fast+1')
        if self.family == 'threshold_response' and (
                type(self.fast) is not int or type(self.slow) is not int or
                self.fast < 5 or self.slow < 2*self.fast):
            raise ValueError('Threshold response needs integer windows, fast >=5 and slow >=2*fast')
        if self.family == 'latent_trend' and (
                type(self.fast) is not int or type(self.slow) is not int or
                self.fast < 2 or self.slow < 2*self.fast):
            raise ValueError('Latent trend needs integer windows and slow >= 2*fast')
        if self.family == 'rank_shift' and (
                type(self.fast) is not int or type(self.slow) is not int or
                self.fast < 5 or self.slow-self.fast < 20):
            raise ValueError('Rank shift requires integer windows, >=5 recent and >=20 reference returns')
        if self.family == 'variance_compensation' and (
                type(self.fast) is not int or type(self.slow) is not int or
                self.fast < 2 or self.slow-self.fast < 20):
            raise ValueError('Variance compensation needs integer windows and >=20 labeled pairs')
        if self.family == 'spell_hazard' and (
                type(self.fast) is not int or type(self.slow) is not int or self.fast < 2):
            raise ValueError('Spell hazard requires integer windows and at least two observations')
        if self.family == 'prospect_discount' and (
                type(self.fast) is not int or type(self.slow) is not int or
                self.slow // self.fast < 10):
            raise ValueError('Prospect discount needs integer horizons and at least ten blocks')
        if self.family == 'bayes_shift' and (
                type(self.fast) is not int or type(self.slow) is not int or
                self.fast < 2 or self.slow < 2*self.fast):
            raise ValueError('Bayesian shift requires integer segments and slow >= 2*fast')
        if self.family == 'ou_recovery' and (
                type(self.fast) is not int or type(self.slow) is not int or self.slow < 20):
            raise ValueError('OU recovery needs integer horizons and at least 20 prior closes')
        if self.family == 'max_cooling' and (
                type(self.fast) is not int or type(self.slow) is not int or
                self.fast < 2 or self.slow < 2*self.fast):
            raise ValueError('MAX cooling needs integer windows and slow >= 2*fast')
        if self.family == 'harmonic_phase' and (
                type(self.fast) is not int or type(self.slow) is not int or
                self.fast < 4 or self.slow < 3*self.fast):
            raise ValueError('Harmonic phase needs integer period >= 4 and >= 3 cycles')
        if self.family == 'extrema_recency' and (
                type(self.fast) is not int or type(self.slow) is not int or self.slow < 2):
            raise ValueError('Extrema recency needs integer horizons and slow >= 2')
        if self.family == 'variance_ratio' and not (2 <= self.fast and 4 * self.fast < self.slow):
            raise ValueError('Variance ratio needs q >= 2 and at least 4q returns')
        if self.family == 'efficiency_ratio' and self.fast < 2:
            raise ValueError('Efficiency ratio needs at least 2 return intervals')

DEFAULT_STRATEGIES = [
    Strategy('Trend · 20/80', 'trend', 20, 80),
    Strategy('Mean reversion · 5/30', 'reversion', 5, 30),
    Strategy('Breakout · 20/90', 'breakout', 20, 90),
]

def to_returns(prices):
    a = np.asarray(prices, dtype=float)
    if a.ndim != 1 or len(a) < 3 or np.any(~np.isfinite(a)) or np.any(a <= 0):
        raise ValueError('Prices must be a finite, positive series with >= 3 bars')
    return a[1:] / a[:-1] - 1


def signed_efficiency_ratio(prices):
    """Signed Kaufman directional efficiency, calculated from completed closes.

    Net price change / total absolute bar-to-bar price change, in [-1, 1].
    Flat windows return 0 (no directional evidence), not a trading signal.
    Unlike a momentum rule, this distinguishes smooth trends from noisy paths.
    """
    p = np.asarray(prices, dtype=float)
    if p.ndim != 1 or len(p) < 3 or not np.isfinite(p).all() or (p <= 0).any():
        raise ValueError('Efficiency ratio needs >= 3 finite positive prices')
    travelled = float(np.abs(np.diff(p)).sum())
    return float((p[-1] - p[0]) / travelled) if travelled > 0 else 0.0


def variance_ratio_statistic(prices, q):
    """Debiased overlapping Lo-MacKinlay VR with heteroskedasticity-robust Z.

    Returns (variance ratio, Z, mean log return). All inputs are closed bars.
    The asymptotic Z is a regime filter, not a probability of trading profit.
    Constant-return windows have no identifiable variance and stay neutral.
    """
    p = np.asarray(prices, dtype=float)
    if p.ndim != 1 or len(p) < 4 or not np.isfinite(p).all() or (p <= 0).any():
        raise ValueError('Variance ratio needs finite positive one-dimensional prices')
    n = len(p) - 1
    if not isinstance(q, (int, np.integer)) or isinstance(q, bool) or not 2 <= q < n:
        raise ValueError('Variance ratio needs integer 2 <= q < return count')
    x = np.log(p)
    r = np.diff(x)
    drift = float(r.mean())
    residual = r - drift
    # Scaling centered returns makes the fourth-moment calculation stable.
    scale = float(np.max(np.abs(residual)))
    if scale <= 1e-12:
        return 1.0, 0.0, drift
    squared = (residual / scale) ** 2
    ss = float(squared.sum())
    one_period = ss / (n - 1)
    aggregated = (x[q:] - x[:-q] - q * drift) / scale
    normalization = q * (n - q + 1) * (1 - q / n)
    ratio = float(np.dot(aggregated, aggregated) / normalization / one_period)
    variance = sum((2 * (1 - j / q)) ** 2 *
                   float(np.dot(squared[j:], squared[:-j])) / ss ** 2
                   for j in range(1, q))
    z = (ratio - 1) / sqrt(variance) if variance > 0 else 0.0
    return ratio, float(z), drift


@lru_cache(maxsize=32)
def _harmonic_design(period, size):
    x = np.arange(size, dtype=float)
    trend = np.column_stack((np.ones(size), x / size))
    phase = 2*np.pi*x/period
    full = np.column_stack((trend, np.sin(phase), np.cos(phase)))
    next_row = np.array([1., 1., np.sin(2*np.pi*size/period), np.cos(2*np.pi*size/period)])
    return trend, np.linalg.pinv(trend), full, np.linalg.pinv(full), next_row-full[-1]


def harmonic_projection(prices, period):
    """Return incremental cycle fit and fitted next-bar log gain.

    Fit log closes to intercept, linear trend, and a fixed-period sine/cosine.
    No period search, future padding, labels, or centered moving windows.
    """
    p = np.asarray(prices, dtype=float)
    if (p.ndim != 1 or type(period) is not int or period < 4 or
            len(p) < 3*period or not np.isfinite(p).all() or (p <= 0).any()):
        raise ValueError('Harmonic projection needs positive closes and at least three cycles')
    y = np.log(p) - np.log(p[0])
    trend, trend_inv, full, full_inv, increment = _harmonic_design(period, len(p))
    residual = y-trend@(trend_inv@y)
    base_sse = float(residual@residual)
    if base_sse <= 1e-16:
        return 0., 0.
    beta = full_inv@y
    errors = y-full@beta
    improvement = float(np.clip(1-float(errors@errors)/base_sse, 0, 1))
    return improvement, float(increment@beta)


def extrema_ages(prices):
    """Age in completed bars of the MOST RECENT maximum and minimum close.

    A finite window is intentional: replaying only the last slow+1 closes must
    reproduce the current decision without hidden position state.
    """
    p = np.asarray(prices, dtype=float)
    if p.ndim != 1 or len(p) < 3 or not np.isfinite(p).all() or (p <= 0).any():
        raise ValueError('Extrema ages need >= 3 finite positive closes')
    reversed_prices = p[::-1]
    return int(np.argmax(reversed_prices)), int(np.argmin(reversed_prices))


def ou_estimate(prices):
    """Lagged log-price AR(1) equilibrium, stationary scale and half-life.

    This is an indicator fit, not a stationarity test or proof of an OU law.
    Invalid/non-mean-reverting fits return None and cannot generate a position.
    """
    p = np.asarray(prices, dtype=float)
    if p.ndim != 1 or len(p) < 20 or not np.isfinite(p).all() or (p <= 0).any():
        raise ValueError('OU estimation requires >=20 finite positive closes')
    y = np.log(p) - np.log(p[0])
    x, z = y[:-1], y[1:]
    xc = x-x.mean()
    denominator = float(xc@xc)
    if denominator <= 1e-16:
        return None
    phi = float(xc@(z-z.mean())/denominator)
    if not 0 < phi < 1:
        return None
    intercept = float(z.mean()-phi*x.mean())
    residual = z-intercept-phi*x
    variance = float(np.mean(residual**2))
    if variance <= 1e-16:
        return None
    equilibrium = intercept/(1-phi)
    scale = float(np.sqrt(variance/(1-phi*phi)))
    half_life = float(-np.log(2)/np.log(phi))
    return equilibrium, scale, half_life, phi


def bayes_shift_posterior(returns, minimum):
    """Finite-window zero/one-break Gaussian model, not full online BOCPD.

    Known observation sigma=.01, segment mean prior N(0, sigma^2/minimum).
    Half prior mass on no break; half uniform over eligible split locations.
    Returns posterior break probability and P(current mean > .0016).
    """
    r = np.asarray(returns, dtype=float)
    if (r.ndim != 1 or type(minimum) is not int or minimum < 2 or
            len(r) < 2*minimum or not np.isfinite(r).all()):
        raise ValueError('Need finite returns and two eligible segments')
    n = len(r); sigma2 = .01**2
    k = np.arange(minimum, n-minimum+1)
    sums = np.cumsum(r); left = sums[k-1]; right = sums[-1]-left
    def evidence(count, total):
        # Constants and sum-of-squares cancel across every partition.
        return -.5*np.log1p(count/minimum) + total**2/(2*sigma2*(count+minimum))
    logs = np.r_[evidence(n,sums[-1]),
                 evidence(k,left)+evidence(n-k,right)-np.log(len(k))]
    weights = np.exp(logs-logs.max()); weights /= weights.sum()
    counts = np.r_[n,n-k]; totals = np.r_[sums[-1],right]
    means = totals/(counts+minimum)
    sd = np.sqrt(sigma2/(counts+minimum))
    probabilities = np.array([.5*(1+erf(float(z))) for z in (means-.0016)/(sd*np.sqrt(2))])
    return float(weights[1:].sum()), float(weights@probabilities)


def prospect_value(returns, probability_weighting=True):
    """Normalized cumulative prospect value of equally likely completed returns.

    Fixed literature preference parameters, not fitted on ETF outcomes.
    This is a descriptive score, not a probability or expected trading return.
    """
    r = np.asarray(returns, dtype=float)
    if r.ndim != 1 or len(r) < 2 or not np.isfinite(r).all() or (r <= -1).any():
        raise ValueError('Prospect value needs finite simple returns above -1')
    r = np.sort(r)
    magnitude = np.abs(r)**.88
    normalizer = float(magnitude.mean())
    if normalizer == 0:
        return 0.
    def weight(p, exponent):
        return p**exponent / (p**exponent + (1-p)**exponent)**(1/exponent)
    n = len(r)
    rank = np.arange(n, dtype=float)
    loss_weights = weight((rank+1)/n,.69)-weight(rank/n,.69)
    gain_weights = weight((n-rank)/n,.61)-weight((n-rank-1)/n,.61)
    weights = np.where(r < 0,loss_weights,gain_weights) if probability_weighting else np.full(n,1/n)
    value = np.where(r < 0,-2.25*magnitude,magnitude)
    return float(weights@value/normalizer)


def spell_evidence(returns, match_duration=True):
    """Observed next returns at the current negative-spell age.

    Left-censored spells are excluded until a nonnegative reset is observed.
    The final return never supplies an unobserved future label. Zero ends a spell.
    Returns (current age, sample count, smoothed termination hazard, mean outcome).
    """
    r = np.asarray(returns, dtype=float)
    if r.ndim != 1 or len(r) < 3 or not np.isfinite(r).all() or (r <= -1).any():
        raise ValueError('Spell evidence needs >=3 finite simple returns above -1')
    ages = np.zeros(len(r), dtype=int)
    known = False
    age = 0
    for i, value in enumerate(r):
        if value >= 0:
            known, age = True, 0
        elif known:
            age += 1
        ages[i] = age if known else -1
    current = int(ages[-1])
    if current <= 0:
        return current, 0, 0., 0.
    eligible = (ages[:-1] == current) if match_duration else (ages[:-1] > 0)
    outcomes = r[1:][eligible]
    n = len(outcomes)
    if n == 0:
        return current, 0, 0., 0.
    return current, n, float((np.count_nonzero(outcomes >= 0)+1)/(n+2)), float(outcomes.mean())


def variance_return_forecast(returns, window):
    """OLS next return on strictly preceding sample variance, with intercept.

    Fit only fully observed feature/outcome pairs. The last variance feature
    forecasts the unobserved next bar and has no target in this fit.
    Return standardized slope, prediction and interpolation eligibility, or None.
    """
    r = np.asarray(returns, dtype=float)
    if (r.ndim != 1 or type(window) is not int or window < 2 or
            len(r)-window < 20 or not np.isfinite(r).all() or (r <= -1).any()):
        raise ValueError('Variance forecast needs finite returns and >=20 labeled pairs')
    windows = np.lib.stride_tricks.sliding_window_view(r,window)
    variance = windows.var(axis=1,ddof=1)
    x, current = variance[:-1], float(variance[-1])
    y = r[window:]
    center, scale = float(x.mean()), float(x.std())
    if scale <= 1e-12:
        return None
    z = (x-center)/scale
    mean = float(y.mean())
    slope = float(z@(y-mean)/(z@z))
    prediction = mean+slope*(current-center)/scale
    return slope, float(prediction), bool(x.min() <= current <= x.max())


def rank_superiority(recent, reference):
    """Pairwise rank effect size, half credit for exact ties, not a p-value.

    Input observations may be dependent. The number of pairs is not an
    independent sample count. No distributional significance is asserted.
    """
    x, y = np.asarray(recent, dtype=float), np.asarray(reference, dtype=float)
    if (x.ndim != 1 or y.ndim != 1 or not len(x) or not len(y) or
            not np.isfinite(x).all() or not np.isfinite(y).all()):
        raise ValueError('Rank superiority requires nonempty finite one-dimensional samples')
    ordered = np.sort(y)
    lower = np.searchsorted(ordered, x, side='left')
    upper = np.searchsorted(ordered, x, side='right')
    return float(np.sum(lower + upper) / (2.0 * len(x) * len(y)))


@lru_cache(maxsize=64)
def _latent_trend_weights(fast, count):
    """Finite-window filtered state weights and unit-noise slope variance.

    Cache only fixed linear algebra, never prices or future observations.
    """
    transition = np.array([[1.,1.],[0.,1.]])
    process = np.diag([0.,float(fast)**-3])
    covariance = np.eye(2)
    weights = np.zeros((2,count)); weights[0,0] = 1.
    identity = np.eye(2); observation = np.array([1.,0.])
    for i in range(1,count):
        covariance = transition@covariance@transition.T + process
        weights = transition@weights
        gain = covariance[:,0] / (covariance[0,0]+1.)
        residual = identity - np.outer(gain,observation)
        weights = residual@weights; weights[:,i] += gain
        covariance = residual@covariance@residual.T + np.outer(gain,gain)
    weights.setflags(write=False)
    return weights, float(covariance[1,1])


def latent_trend_estimate(log_prices, fast):
    """Filtered latent slope and plug-in model standard error, not calibrated odds."""
    y = np.asarray(log_prices,dtype=float)
    if (y.ndim != 1 or not np.isfinite(y).all() or type(fast) is not int or
            fast < 2 or len(y) < 2*fast+1):
        raise ValueError('Latent trend requires finite log prices and >=2*fast intervals')
    weights, variance = _latent_trend_weights(fast,len(y))
    noise = max(float(np.var(np.diff(y),ddof=1)),1e-12)
    return float(weights[1]@(y-y[0])), sqrt(noise*variance)


def threshold_response_forecast(returns, minimum):
    """Fixed-zero two-regime AR(1), using completed predictor/outcome pairs.

    The terminal return selects a regime and is the next prediction's input.
    It may also be the last observed response, never an unobserved response.
    No extrapolation, threshold search or statistical significance claim.
    """
    r = np.asarray(returns, dtype=float)
    if (r.ndim != 1 or type(minimum) is not int or minimum < 5 or
            len(r) < 2*minimum or not np.isfinite(r).all() or (r <= -1).any()):
        raise ValueError('Threshold response needs valid simple returns and sufficient history')
    x, y, query = r[:-1], r[1:], r[-1]
    use = (x < 0) if query < 0 else (x >= 0)
    x, y = x[use], y[use]
    if len(x) < minimum or query < x.min() or query > x.max():
        return 0.0
    center = x-x.mean()
    ss = float(center@center)
    if ss <= 1e-24:
        return 0.0
    slope = float(center@(y-y.mean()))/ss
    return float(y.mean()+slope*(query-x.mean()))


def news_impact_forecast(returns, minimum):
    """Original finite-window asymmetric ARCH-like second-moment forecast.

    Fit completed next squared returns on separate negative/positive lagged
    squared returns. Raw returns proxy news, not estimated innovations. This
    is not a GARCH likelihood fit or a calibrated variance/profit probability.
    """
    r = np.asarray(returns, dtype=float)
    if (r.ndim != 1 or type(minimum) is not int or minimum < 5 or
            len(r) < 2*minimum+1 or not np.isfinite(r).all() or (r <= -1).any()):
        raise ValueError('News impact needs valid simple returns and sufficient history')
    lag, outcome = r[:-1], r[1:]**2
    negative = lag < 0
    if negative.sum() < minimum or (~negative).sum() < minimum:
        return None
    scale = float(np.mean(lag**2))
    if scale <= 1e-24:
        return None
    magnitude = lag**2/scale
    design = np.column_stack((np.ones(len(lag)),
                              magnitude*negative, magnitude*(~negative)))
    beta, _, rank, _ = np.linalg.lstsq(design,outcome/scale,rcond=None)
    if rank != 3 or not np.isfinite(beta).all():
        return None
    side = negative if r[-1] < 0 else ~negative
    if abs(r[-1]) > np.max(np.abs(lag[side])):
        return None
    forecast = scale*(beta[0]+beta[1 if r[-1] < 0 else 2]*r[-1]**2/scale)
    return float(forecast), float(outcome.mean()), tuple(float(b) for b in beta)


def wealth_allocation_vote(returns, experts):
    """Finite discrete wealth-weighted vote, not a universal-profit guarantee.

    Each expert is a frictionless fixed ETF/cash mix. Its virtual wealth is
    only a signal feature, not a broker account or a net-performance claim.
    """
    r = np.asarray(returns, dtype=float)
    if (r.ndim != 1 or len(r) < 2 or type(experts) is not int or experts < 3 or
            not np.isfinite(r).all() or (r <= -1).any()):
        raise ValueError('Wealth vote needs finite simple returns and >=3 experts')
    weights = np.linspace(0.,1.,experts)
    log_wealth = np.log1p(weights[:,None]*r[None,:]).sum(axis=1)
    relative = np.exp(log_wealth-log_wealth.max())
    return float(weights@relative/relative.sum())


def sample_lskew(returns):
    """Sample third/second L-moment ratio; constant windows are unidentified."""
    x = np.asarray(returns, dtype=float)
    if x.ndim != 1 or len(x) < 3 or not np.isfinite(x).all():
        raise ValueError('L-skewness needs at least three finite observations')
    # Center and scale before PWM arithmetic to avoid location cancellation.
    x = np.sort(x)
    span = x[-1]-x[0]
    if not np.isfinite(span):
        raise ValueError('L-skewness range overflow')
    if span == 0:
        return None
    x = (x-x[0])/span
    n = len(x); rank = np.arange(n,dtype=float)
    b0 = x.mean()
    b1 = np.mean(x*rank/(n-1))
    b2 = np.mean(x*rank*(rank-1)/((n-1)*(n-2)))
    l2 = 2*b1-b0
    if l2 <= 0:
        return None
    return float((6*b2-6*b1+b0)/l2)


def volatility_instability(returns, window):
    """Dispersion of trailing realized-volatility estimates, not implied risk."""
    r = np.asarray(returns, dtype=float)
    if (r.ndim != 1 or type(window) is not int or window < 2 or
            len(r)-window < 20 or not np.isfinite(r).all()):
        raise ValueError('Volatility instability needs finite returns and >=21 estimates')
    windows = np.lib.stride_tricks.sliding_window_view(r,window)
    vols = windows.std(axis=1,ddof=1)
    mean = float(vols.mean())
    if not np.isfinite(vols).all():
        raise ValueError('Volatility estimate overflow')
    if mean <= 1e-12:
        return None
    return float(vols.std(ddof=0)/mean)


def bipower_gap(returns):
    """Daily coarse-frequency proxy, not a statistically identified jump share.

    Finite-sample normalized adjacent absolute products versus squared returns.
    Scale before squaring. Zero variation is unidentified and remains cash.
    """
    r = np.asarray(returns, dtype=float)
    if r.ndim != 1 or len(r) < 3 or not np.isfinite(r).all():
        raise ValueError('Bipower gap needs >=3 finite log returns')
    scale = float(np.max(np.abs(r)))
    if scale <= 1e-12:
        return None
    x = r/scale
    rv = float(x@x)
    bv = float(np.pi/2 * len(x)/(len(x)-1) * np.sum(np.abs(x[1:]*x[:-1])))
    return max(0.,1-bv/rv)


def permutation_entropy4(returns):
    """Normalized four-value ordinal entropy, None for insufficient strict patterns.

    Adjacent sorted gaps <=1e-12 are treated as ties and excluded, without jitter.
    Ninety-six usable overlapping patterns are required, not independent samples.
    """
    r = np.asarray(returns, dtype=float)
    if r.ndim != 1 or not np.isfinite(r).all():
        raise ValueError('Permutation entropy needs finite one-dimensional returns')
    if len(r) < 99:
        return None
    windows = np.lib.stride_tricks.sliding_window_view(r, 4)
    valid = (np.diff(np.sort(windows, axis=1), axis=1) > 1e-12).all(axis=1)
    if valid.sum() < 96:
        return None
    order = np.argsort(windows[valid], axis=1)
    codes = order @ np.array([1, 4, 16, 64])
    counts = np.bincount(codes, minlength=256)
    probabilities = counts[counts > 0] / valid.sum()
    return float(-np.dot(probabilities, np.log(probabilities)) / np.log(24))


def roll_bounce_proxy(returns):
    """Return-based Roll-inspired proxy, NOT a verified executable spread.

    Sample lag-one covariance centers the two paired vectors separately.
    Nonnegative or numerically negligible covariance is unidentified, not zero cost.
    """
    r = np.asarray(returns, dtype=float)
    if r.ndim != 1 or not np.isfinite(r).all():
        raise ValueError('Bounce proxy needs finite one-dimensional returns')
    if len(r) < 21:
        return None
    x, y = r[:-1], r[1:]
    covariance = float(np.dot(x-x.mean(), y-y.mean()) / (len(x)-1))
    if not np.isfinite(covariance) or covariance >= -1e-24:
        return None
    return 2*sqrt(-covariance)


def feedback_correlations(returns):
    """Completed lag-one return/squared-return Pearson correlations in both directions.

    Neither direction uses an unobserved outcome. Undefined correlations return None.
    This is an effect-size diagnostic, not a significance or causation test.
    """
    r = np.asarray(returns, dtype=float)
    if r.ndim != 1 or len(r) < 30 or not np.isfinite(r).all() or (r <= -1).any():
        raise ValueError('Feedback correlations need >=30 finite simple returns above -1')
    scale = float(np.max(np.abs(r)))
    if scale == 0:
        return None
    r = r/scale
    def corr(x,y):
        x,y = x-x.mean(),y-y.mean()
        a,b = np.linalg.norm(x),np.linalg.norm(y)
        if a <= 1e-12 or b <= 1e-12:
            return None
        return float(np.clip((x/a)@(y/b),-1,1))
    forward = corr(r[:-1],r[1:]**2)
    reverse = corr(r[1:],r[:-1]**2)
    return None if forward is None or reverse is None else (forward,reverse)


def signal(strategy: Strategy, prices):
    """Long-only signal, with current-close information traded at the next bar.

    Produces one position per observed close. Positions are then shifted once
    inside `backtest` to prevent same-bar lookahead.
    """
    strategy.validate()
    p = np.asarray(prices, dtype=float)
    if np.any(~np.isfinite(p)) or np.any(p <= 0):
        raise ValueError('Invalid prices')
    pos = np.zeros(len(p), dtype=float)
    if strategy.family == 'occupation_reclaim':
        if p.ndim != 1:
            raise ValueError('Occupation reclaim requires one-dimensional prices')
        for t in range(strategy.slow,len(p)):
            w = p[t-strategy.slow:t+1]
            # Exclude the reference and decision closes from occupation measurement.
            below = int(np.count_nonzero(w[1:-1] < w[0]))
            pos[t] = (w[-1] > w[0] and
                      100*below >= strategy.fast*(strategy.slow-1))
        return pos
    if strategy.family == 'feedback_asymmetry':
        if p.ndim != 1:
            raise ValueError('Feedback asymmetry requires one-dimensional prices')
        for t in range(strategy.slow,len(p)):
            r = p[t-strategy.slow+1:t+1]/p[t-strategy.slow:t]-1
            pair = feedback_correlations(r)
            pos[t] = pair is not None and pair[0]-pair[1] > strategy.fast/100
        return pos
    if strategy.family == 'record_pressure':
        if p.ndim != 1:
            raise ValueError('Record pressure requires one-dimensional prices')
        for t in range(strategy.slow, len(p)):
            w = p[t-strategy.slow:t+1]
            # Initial close anchors both records but contributes to neither count.
            upper = np.count_nonzero(w[1:] > np.maximum.accumulate(w[:-1]))
            lower = np.count_nonzero(w[1:] < np.minimum.accumulate(w[:-1]))
            pos[t] = upper-lower >= strategy.fast
        return pos
    if strategy.family == 'bounce_relief':
        if p.ndim != 1:
            raise ValueError('Bounce relief requires one-dimensional prices')
        for t in range(strategy.slow, len(p)):
            r = np.diff(np.log(p[t-strategy.slow:t+1]))
            recent = roll_bounce_proxy(r[-strategy.fast:])
            older = roll_bounce_proxy(r[:-strategy.fast])
            pos[t] = recent is not None and older is not None and recent < .75*older
        return pos
    if strategy.family == 'permutation_order':
        if p.ndim != 1:
            raise ValueError('Permutation order requires one-dimensional prices')
        for t in range(strategy.slow, len(p)):
            r = np.diff(np.log(p[t-strategy.slow:t+1]))
            entropy = permutation_entropy4(r)
            pos[t] = (entropy is not None and entropy < strategy.fast/100
                      and p[t] > p[t-strategy.slow])
        return pos
    if strategy.family == 'tail_compensation':
        if p.ndim != 1:
            raise ValueError('Tail compensation requires one-dimensional prices')
        for t in range(strategy.slow, len(p)):
            r = np.diff(np.log(p[t-strategy.slow:t+1]))
            losses = np.sort(-r[r < 0])[::-1]
            k = strategy.fast
            if len(losses) <= k:
                continue
            # Difference of logs avoids overflow in extreme loss ratios.
            gamma = np.mean(np.log(losses[:k])-np.log(losses[k]))
            pos[t] = gamma > 1/3
        return pos
    if strategy.family == 'passage_speed':
        if p.ndim != 1:
            raise ValueError('Passage speed requires one-dimensional prices')
        for t in range(strategy.slow, len(p)):
            w = np.log(p[t-strategy.slow:t+1])
            paths = np.lib.stride_tricks.sliding_window_view(w, 11)
            changes = paths[:, 1:] - paths[:, :1]
            up = changes >= strategy.fast/100
            down = changes <= -strategy.fast/100
            # No-hit paths retain the fixed censor value; never drop them.
            tu = np.where(up.any(axis=1), up.argmax(axis=1)+1, 11)
            td = np.where(down.any(axis=1), down.argmax(axis=1)+1, 11)
            pos[t] = tu.sum() < td.sum()
        return pos
    if strategy.family == 'median_block':
        if p.ndim != 1:
            raise ValueError('Median block requires one-dimensional prices')
        k = strategy.fast
        m = strategy.slow // k
        for t in range(strategy.slow, len(p)):
            r = np.diff(np.log(p[t-k*m:t+1]))
            pos[t] = np.median(r.reshape(k, m).mean(axis=1)) > 0
        return pos
    if strategy.family == 'bipower_gap':
        if p.ndim != 1:
            raise ValueError('Bipower gap requires one-dimensional prices')
        for t in range(strategy.slow,len(p)):
            w = p[t-strategy.slow:t+1]
            gap = bipower_gap(np.diff(np.log(w)))
            pos[t] = w[-1] > w[0] and gap is not None and gap < strategy.fast/100
        return pos
    if strategy.family == 'fip_continuity':
        if p.ndim != 1:
            raise ValueError('FIP continuity requires one-dimensional prices')
        for t in range(strategy.slow,len(p)):
            window = p[t-strategy.slow:t+1]
            # Direct close comparisons avoid ratio overflow and preserve exact ties.
            up = int(np.count_nonzero(window[1:] > window[:-1]))
            down = int(np.count_nonzero(window[1:] < window[:-1]))
            # Zeros stay in the denominator. Integer arithmetic fixes the boundary.
            pos[t] = (window[-1] > window[0] and
                      100*(up-down) > strategy.fast*strategy.slow)
        return pos
    if strategy.family == 'vol_stability':
        if p.ndim != 1:
            raise ValueError('Volatility stability requires one-dimensional prices')
        for t in range(strategy.slow,len(p)):
            r = p[t-strategy.slow+1:t+1]/p[t-strategy.slow:t]-1
            instability = volatility_instability(r,strategy.fast)
            pos[t] = instability is not None and instability < .25
        return pos
    if strategy.family == 'lskew_premium':
        if p.ndim != 1:
            raise ValueError('L-skew premium requires one-dimensional prices')
        for t in range(strategy.slow,len(p)):
            r = p[t-strategy.slow+1:t+1]/p[t-strategy.slow:t]-1
            skew = sample_lskew(r)
            pos[t] = skew is not None and skew < -strategy.fast/100
        return pos
    if strategy.family == 'wealth_consensus':
        if p.ndim != 1:
            raise ValueError('Wealth consensus requires one-dimensional prices')
        for t in range(strategy.slow,len(p)):
            r = p[t-strategy.slow+1:t+1]/p[t-strategy.slow:t]-1
            pos[t] = wealth_allocation_vote(r,strategy.fast) > .55
        return pos
    if strategy.family == 'news_relief':
        if p.ndim != 1:
            raise ValueError('News relief requires one-dimensional prices')
        for t in range(strategy.slow,len(p)):
            r = p[t-strategy.slow+1:t+1]/p[t-strategy.slow:t]-1
            fit = news_impact_forecast(r,strategy.fast)
            if fit is not None:
                forecast, baseline, beta = fit
                pos[t] = (r.mean() > 0 and beta[0] >= 0 and
                          beta[1] > beta[2] >= 0 and 0 < forecast < .8*baseline)
        return pos
    if strategy.family == 'threshold_response':
        if p.ndim != 1:
            raise ValueError('Threshold response requires one-dimensional prices')
        for t in range(strategy.slow,len(p)):
            r = p[t-strategy.slow+1:t+1]/p[t-strategy.slow:t]-1
            pos[t] = threshold_response_forecast(r,strategy.fast) > .0016
        return pos
    if strategy.family == 'latent_trend':
        if p.ndim != 1:
            raise ValueError('Latent trend requires one-dimensional prices')
        for t in range(strategy.slow,len(p)):
            slope, error = latent_trend_estimate(np.log(p[t-strategy.slow:t+1]),strategy.fast)
            pos[t] = slope > .0016 + 1.645*error
        return pos
    if strategy.family == 'rank_shift':
        if p.ndim != 1:
            raise ValueError('Rank shift requires one-dimensional prices')
        for t in range(strategy.slow,len(p)):
            r = p[t-strategy.slow+1:t+1]/p[t-strategy.slow:t]-1
            recent, reference = r[-strategy.fast:], r[:-strategy.fast]
            pos[t] = (rank_superiority(recent,reference) > .60 and
                      np.median(recent) > 0)
        return pos
    if strategy.family == 'variance_compensation':
        if p.ndim != 1:
            raise ValueError('Variance compensation requires one-dimensional prices')
        for t in range(strategy.slow,len(p)):
            r = p[t-strategy.slow+1:t+1]/p[t-strategy.slow:t]-1
            fit = variance_return_forecast(r,strategy.fast)
            if fit is not None:
                slope, forecast, interpolating = fit
                pos[t] = slope > 0 and forecast > .0016 and interpolating
        return pos
    if strategy.family == 'spell_hazard':
        if p.ndim != 1:
            raise ValueError('Spell hazard requires one-dimensional prices')
        for t in range(strategy.slow,len(p)):
            r = p[t-strategy.slow+1:t+1]/p[t-strategy.slow:t]-1
            age, count, hazard, expected = spell_evidence(r)
            pos[t] = age > 0 and count >= strategy.fast and hazard > .6 and expected > .0016
        return pos
    if strategy.family == 'prospect_discount':
        if p.ndim != 1:
            raise ValueError('Prospect discount requires one-dimensional prices')
        blocks = strategy.slow // strategy.fast
        for t in range(strategy.slow,len(p)):
            # Anchor nonoverlapping blocks at the decision close, never future bars.
            endpoints = p[t-blocks*strategy.fast:t+1:strategy.fast]
            r = endpoints[1:]/endpoints[:-1]-1
            pos[t] = prospect_value(r) < -1.
        return pos
    if strategy.family == 'bayes_shift':
        if p.ndim != 1:
            raise ValueError('Bayesian shift requires one-dimensional prices')
        for t in range(strategy.slow,len(p)):
            r = np.diff(np.log(p[t-strategy.slow:t+1]))
            changed, positive = bayes_shift_posterior(r,strategy.fast)
            pos[t] = changed > .5 and positive > .8
        return pos
    if strategy.family == 'ou_recovery':
        if p.ndim != 1:
            raise ValueError('OU recovery requires one-dimensional prices')
        for t in range(strategy.slow, len(p)):
            # Exclude decision close from estimation; include it only in deviation.
            fit = ou_estimate(p[t-strategy.slow:t])
            if fit is None:
                continue
            equilibrium, scale, half_life, phi = fit
            current = float(np.log(p[t])-np.log(p[t-strategy.slow]))
            deviation = (current-equilibrium)/scale
            forecast = (1-phi)*(equilibrium-current)
            pos[t] = 1 <= half_life <= strategy.fast and deviation < -1 and forecast > .0016
        return pos
    if strategy.family == 'max_cooling':
        if p.ndim != 1:
            raise ValueError('MAX cooling requires one-dimensional prices')
        for t in range(strategy.slow, len(p)):
            r = p[t-strategy.slow+1:t+1] / p[t-strategy.slow:t] - 1
            recent = float(np.max(r[-strategy.fast:]))
            past = r[:-strategy.fast]
            maxima = np.lib.stride_tricks.sliding_window_view(past, strategy.fast).max(axis=1)
            # Reference windows end before the current fast-bar window begins.
            pos[t] = 0 < recent < float(np.median(maxima))
        return pos
    if strategy.family == 'harmonic_phase':
        if p.ndim != 1:
            raise ValueError('Harmonic phase requires one-dimensional prices')
        for t in range(strategy.slow-1, len(p)):
            fit, gain = harmonic_projection(p[t-strategy.slow+1:t+1], strategy.fast)
            pos[t] = fit >= .35 and gain > .0016
        return pos
    if strategy.family == 'extrema_recency':
        if p.ndim != 1:
            raise ValueError('Extrema recency requires one-dimensional prices')
        for t in range(strategy.slow, len(p)):
            high_age, low_age = extrema_ages(p[t-strategy.slow:t+1])
            # Close-only Aroon-inspired adaptation, not intraday high/low Aroon.
            # Integer comparison implements a >= 50 percentage-point age gap.
            pos[t] = high_age <= strategy.fast and 2*(low_age-high_age) >= strategy.slow
        return pos
    if strategy.family == 'ordinal_lift':
        # Code the order of three completed returns. Ties have no ordinal state.
        if len(p) < strategy.slow + 4:
            return pos
        r = to_returns(p)
        a, b, c = r[:-2], r[1:-1], r[2:]
        codes = 4*(a < b).astype(int) + 2*(b < c).astype(int) + (a < c)
        codes[(a == b) | (a == c) | (b == c)] = -1
        # At close t the last eligible label is the return ending at t.
        for t in range(strategy.slow + 3, len(p)):
            k = t - 3
            history = codes[k-strategy.slow:k]
            up = r[t-strategy.slow:t] > 0
            match = history == codes[k]
            n = int(match.sum())
            if codes[k] >= 0 and n >= strategy.fast:
                rate = (1 + up[match].sum()) / (2 + n)
                pos[t] = rate > max(.55, up.mean() + .10)
        return pos
    for t in range(strategy.slow - 1, len(p)):
        fast_mean = float(np.mean(p[t - strategy.fast + 1 : t + 1]))
        slow_mean = float(np.mean(p[t - strategy.slow + 1 : t + 1]))
        if strategy.family == 'trend':
            pos[t] = float(fast_mean > slow_mean)
        elif strategy.family == 'reversion':
            pos[t] = float(p[t] < fast_mean and p[t] > slow_mean * 0.94)
        elif strategy.family == 'breakout':
            old_high = np.max(p[t - strategy.fast : t]) if t >= strategy.fast else float('inf')
            pos[t] = float(p[t] > old_high and p[t] > slow_mean)
        elif strategy.family == 'momentum':
            # Absolute momentum across both horizons, no future returns used.
            pos[t] = float(p[t] > p[t-strategy.fast] and p[t] > p[t-strategy.slow+1])
        elif strategy.family == 'volatility':
            # Breakout with an absolute volatility filter computed using closes.
            window = p[t-strategy.slow+1:t+1]
            changes = window[1:] / window[:-1] - 1
            annual_vol = float(np.std(changes) * np.sqrt(252))
            previous_high = float(np.max(p[t-strategy.fast:t]))
            pos[t] = float(p[t] > previous_high and .06 < annual_vol < .35)
        elif strategy.family == 'variance_ratio':
            _, z, drift = variance_ratio_statistic(p[t-strategy.slow+1:t+1], strategy.fast)
            pos[t] = float(drift > 0 and z > PERSISTENCE_Z)
        elif strategy.family == 'efficiency_ratio':
            # Kaufman-inspired signed efficiency plus a long-window trend filter.
            # Fixed threshold, declared before holdout inspection: NOT proven alpha.
            efficiency = signed_efficiency_ratio(p[t-strategy.fast:t+1])
            pos[t] = float(efficiency > 0.30 and p[t] > slow_mean)
        else:
            raise ValueError('Unknown strategy family')
    return pos


def backtest(strategy: Strategy, prices, cost_bps=8.0):
    p = np.asarray(prices, dtype=float)
    if len(p) < strategy.slow + 80:
        raise ValueError('Insufficient historical data for meaningful test')
    positions = signal(strategy, p)
    daily = to_returns(p)
    held = positions[:-1]
    costs = np.abs(np.diff(np.r_[0.0, held])) * cost_bps / 10000
    net = held * daily - costs
    return net


def metrics(returns):
    r = np.asarray(returns, dtype=float)
    if r.ndim != 1 or len(r) < 30 or np.any(~np.isfinite(r)) or np.any(r <= -1):
        raise ValueError('Need >= 30 valid non-bankrupt returns')
    equity = np.cumprod(1 + r)
    peaks = np.maximum.accumulate(np.r_[1.0, equity])[1:]
    drawdown = equity / peaks - 1
    annual = float(equity[-1] ** (TRADING_DAYS / len(r)) - 1)
    std = float(np.std(r, ddof=1))
    # Constant bootstrap paths can retain rounding-sized variance. An undefined
    # Sharpe uses the existing neutral 0 convention, never a huge finite score.
    if std <= np.finfo(float).eps * max(1.0, float(np.max(np.abs(r)))):
        std = 0.0
    vol = std * sqrt(TRADING_DAYS)
    sharpe = float(np.mean(r) / std * sqrt(TRADING_DAYS)) if std > 0 else 0.0
    return {'cagr': annual, 'sharpe': sharpe, 'max_drawdown': float(np.min(drawdown)),
            'volatility': vol, 'total_return': float(equity[-1] - 1),
            'observations': len(r)}


def training_result(strategy: Strategy, prices, train_share=TRAIN_SHARE, cost_bps=8):
    """Score a candidate using only the initial training prefix."""
    arr = np.asarray(prices, dtype=float)
    boundary = int(len(arr) * train_share)
    if not 0 < train_share <= TRAIN_SHARE:
        raise ValueError('Training may use at most the first 55% of prices')
    if boundary < strategy.slow + 80 or len(arr) - boundary < 90:
        raise ValueError('Insufficient train or holdout history')
    return metrics(backtest(strategy, arr[:boundary], cost_bps))


def split_backtest(strategy: Strategy, prices, train_share=TRAIN_SHARE, cost_bps=8):
    """Walk-forward research starter: train parameters on first period, holdout unseen.

    Train result is used for shortlisting only. Never optimize parameters on
    OOS return sequence. Buffer warmup is retained, but OOS returns start
    strictly after the train cutoff.
    """
    arr = np.asarray(prices, dtype=float)
    boundary = int(len(arr) * train_share)
    if not 0 < train_share <= TRAIN_SHARE:
        raise ValueError('Training may use at most the first 55% of prices')
    if boundary < strategy.slow + 80 or len(arr) - boundary < 90:
        raise ValueError('Insufficient train or holdout history')
    r = backtest(strategy, arr, cost_bps)
    train = r[:boundary - 1]
    test = r[boundary - 1:]
    return {'train': metrics(train), 'test': metrics(test), 'test_returns': test}


def bootstrap_stress(returns, n=10_000, block=10, seed=2026):
    """Moving-block bootstrap for uncertainty, not 10,000 independent backtests.

    Outputs only aggregate quantiles; avoids storing simulated price paths.
    """
    r = np.asarray(returns, dtype=float)
    if (r.ndim != 1 or len(r) < 90 or not np.isfinite(r).all() or (r <= -1).any()
            or type(n) is not int or not 1 <= n <= 10000
            or type(block) is not int or not 2 <= block <= len(r)):
        raise ValueError('Insufficient OOS returns or invalid bootstrap config')
    rng = np.random.default_rng(seed)
    out = np.empty((n, 3), dtype=float)
    blocks = int(np.ceil(len(r)/block))
    # At most 16 paths at once; no N x history allocation on Render Free.
    for lo in range(0, n, 16):
        count = min(16, n-lo)
        starts = rng.integers(0, len(r)-block+1, size=(count, blocks))
        indices = (starts[:,:,None]+np.arange(block)).reshape(count,-1)[:,:len(r)]
        sample = r[indices]-rng.uniform(0,.00012,size=(count,1))
        equity = np.cumprod(1+sample,axis=1)
        peaks = np.maximum.accumulate(np.column_stack((np.ones(count),equity)),axis=1)[:,1:]
        vol = sample.std(axis=1,ddof=1)
        sharpe = np.divide(sample.mean(axis=1),vol,out=np.zeros(count),where=vol>1e-15)*np.sqrt(252)
        out[lo:lo+count,0]=equity[:,-1]**(252/len(r))-1
        out[lo:lo+count,1]=sharpe
        out[lo:lo+count,2]=(equity/peaks-1).min(axis=1)
    return {'simulations':n,'block_size':block,'seed':seed,'method':'dependent-moving-block-v2',
            'cagr_mean':float(out[:,0].mean()),'cagr_p05':float(np.quantile(out[:,0],.05)),
            'sharpe_mean':float(out[:,1].mean()),'sharpe_p05':float(np.quantile(out[:,1],.05)),
            'sharpe_p95':float(np.quantile(out[:,1],.95)),
            'drawdown_p05':float(np.quantile(out[:,2],.05)),
            'drawdown_p50':float(np.quantile(out[:,2],.5)),
            'probability_negative':float(np.mean(out[:,0]<0)),
            'probability_negative_sharpe':float(np.mean(out[:,1]<0)),
            'extra_cost_bps_per_bar':[0.,1.2], 'independent_observations_added':0}


def risk_allocation(strategies_with_scores, equity: float, drawdown: float):
    """Conservative initial sizing, cash permitted. This is not a learned allocator."""
    if equity <= 0 or drawdown <= -.10:
        return {}
    scale = .5 if drawdown <= -.08 else 1.0
    eligible = [(s, score) for s, score in strategies_with_scores if score > 0]
    if not eligible:
        return {}
    total = sum(score for _, score in eligible)
    return {s.name: round(min(s.max_weight, score / total * .6) * scale, 4)
            for s, score in eligible}
