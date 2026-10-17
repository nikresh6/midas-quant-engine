"""Midas strategy and risk primitives, deliberately pure and testable.

No backtest result is a live return or permission to trade. Prices and timestamps
must come from a real feed, and all strategies use only previously closed bars.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from math import sqrt
import numpy as np

TRADING_DAYS = 252
TRAIN_SHARE = .55
PERSISTENCE_Z = 1.6448536269514722  # Fixed one-sided 5% asymptotic threshold.
SHOCK_Z = 2.5
MAD_NORMAL_SCALE = 1.482602218505602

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
        if self.family == 'variance_ratio' and not (2 <= self.fast and 4 * self.fast < self.slow):
            raise ValueError('Variance ratio needs q >= 2 and at least 4q returns')
        if self.family == 'shock_reversal' and (
                not isinstance(self.fast, (int, np.integer)) or isinstance(self.fast, bool) or
                not isinstance(self.slow, (int, np.integer)) or isinstance(self.slow, bool) or
                self.slow < 30):
            raise ValueError('Shock reversal needs integer horizons and >= 30 prior returns')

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


def shock_reversal_signal(prices, holding_bars, reference_returns):
    """Buy an isolated downside shock, then exit after a fixed number of bars.

    Median/MAD use ONLY returns strictly before the triggering return. Shocks
    during a holding period never extend it. Exit closes always remain flat,
    ensuring distinct entry events. This is a hypothesis, not a liquidity label.
    """
    Strategy('shock validation', 'shock_reversal', holding_bars, reference_returns).validate()
    p = np.asarray(prices, dtype=float)
    if p.ndim != 1 or not np.isfinite(p).all() or (p <= 0).any():
        raise ValueError('Shock reversal needs finite positive one-dimensional prices')
    changes = np.diff(np.log(p))
    positions = np.zeros(len(p), dtype=float)
    remaining = 0
    for t in range(reference_returns + 1, len(p)):
        if remaining:
            positions[t] = 1.0
            remaining -= 1
            continue
        if positions[t-1] > 0:
            continue  # Mandatory flat exit close, even if another shock arrives.
        history = changes[t-reference_returns-1:t-1]
        center = float(np.median(history))
        scale = MAD_NORMAL_SCALE * float(np.median(np.abs(history-center)))
        if scale <= 1e-12:
            continue  # No identifiable reference dispersion: no trade.
        current = changes[t-1]
        if current < 0 and current < center - SHOCK_Z * scale:
            positions[t] = 1.0
            remaining = holding_bars - 1
    return positions


def signal(strategy: Strategy, prices):
    """Long-only signal, with current-close information traded at the next bar.

    Produces one position per observed close. Positions are then shifted once
    inside `backtest` to prevent same-bar lookahead.
    """
    strategy.validate()
    p = np.asarray(prices, dtype=float)
    if np.any(~np.isfinite(p)) or np.any(p <= 0):
        raise ValueError('Invalid prices')
    if strategy.family == 'shock_reversal':
        return shock_reversal_signal(p, strategy.fast, strategy.slow)
    pos = np.zeros(len(p), dtype=float)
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
    if len(r) < 90 or n < 1 or block < 2 or block > len(r):
        raise ValueError('Insufficient OOS returns or invalid bootstrap config')
    rng = np.random.default_rng(seed)
    out = np.empty((n, 3), dtype=float)
    blocks = int(np.ceil(len(r) / block))
    for i in range(n):
        starts = rng.integers(0, len(r) - block + 1, size=blocks)
        sample = np.concatenate([r[s:s+block] for s in starts])[:len(r)]
        # Avoid pathological overfit to a single optimistic execution cost.
        sample = sample - rng.uniform(0, 0.00012)
        m = metrics(sample)
        out[i] = (m['cagr'], m['sharpe'], m['max_drawdown'])
    return {'simulations': n, 'block_size': block, 'seed': seed,
            'cagr_mean': float(out[:,0].mean()),
            'cagr_p05': float(np.quantile(out[:,0], .05)),
            'sharpe_mean': float(out[:,1].mean()),
            'sharpe_p05': float(np.quantile(out[:,1], .05)),
            'drawdown_p05': float(np.quantile(out[:,2], .05))}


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
