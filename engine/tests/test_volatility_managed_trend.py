"""Mechanical tests for the 2026-10-21 hypothesis, not evidence of an edge."""
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pytest

from midas import core, pipeline, research
from midas.core import Strategy, TRAIN_SHARE, VOLATILITY_TARGET, signal


def strategy(fast=20):
    return Strategy('Volatility-managed trend', 'volatility_managed_trend', fast, 126)


def prices(n=710):
    r = .00045 + .012 * np.sin(np.arange(n) / 5) + .004 * np.sin(np.arange(n) / 17)
    return 100 * np.exp(np.cumsum(r))


def bars(values):
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    return [{'t': (start + timedelta(days=i)).isoformat(), 'c': float(value)}
            for i, value in enumerate(values)]


def scalar_oracle(values, fast=20, slow=126):
    expected = np.zeros(len(values))
    for t in range(slow - 1, len(values)):
        returns = [np.log(values[i] / values[i-1]) for i in range(t-fast+1, t+1)]
        annual_vol = float(np.std(returns, ddof=1) * np.sqrt(252))
        if values[t] > values[t-slow+1] and annual_vol > np.finfo(float).eps:
            expected[t] = min(1., VOLATILITY_TARGET / annual_vol)
    return expected


def test_signal_matches_independent_scalar_oracle_and_is_fractional():
    p = prices(360)
    actual = signal(strategy(), p)
    assert np.allclose(actual, scalar_oracle(p), atol=1e-13)
    assert np.any((actual > 0) & (actual < 1))
    assert np.all((0 <= actual) & (actual <= 1))


@pytest.mark.parametrize('fast', [20, 40, 60])
def test_signal_is_causal_scale_invariant_and_warmed_up(fast):
    p = prices(450)
    positions = signal(strategy(fast), p)
    assert not positions[:125].any()
    assert np.allclose(positions, signal(strategy(fast), p * 1_000))
    for cutoff in (126, 220, 360):
        assert np.allclose(positions[:cutoff], signal(strategy(fast), p[:cutoff]))
        changed = p.copy()
        changed[cutoff:] *= 3
        assert np.allclose(positions[:cutoff], signal(strategy(fast), changed)[:cutoff])


def test_flat_and_negative_trends_remain_in_cash():
    assert signal(strategy(), np.ones(200) * 100)[-1] == 0
    assert signal(strategy(), np.exp(-.001 * np.arange(200)) * 100)[-1] == 0


def test_more_realized_volatility_reduces_weight_for_same_positive_trend():
    index = np.arange(200)
    low = 100 * np.exp(.001 * index + .001 * np.sin(index))
    high = 100 * np.exp(.001 * index + .012 * np.sin(index))
    low_weight = signal(strategy(), low)[-1]
    high_weight = signal(strategy(), high)[-1]
    assert 0 < high_weight < low_weight <= 1


def test_next_bar_accounting_and_costs_are_exact():
    p = prices(420)
    s = strategy()
    positions = signal(s, p)
    gross = positions[:-1] * (p[1:] / p[:-1] - 1)
    turnover = np.abs(np.diff(np.r_[0., positions[:-1]]))
    assert np.allclose(core.backtest(s, p, cost_bps=0), gross)
    for bps in (8, 16, 32):
        assert np.allclose(core.backtest(s, p, cost_bps=bps),
                           gross - turnover * bps / 10_000)
    totals = [core.metrics(core.backtest(s, p, cost_bps=bps))['total_return']
              for bps in (8, 16, 32)]
    assert totals[0] > totals[1] > totals[2]


def test_dated_hypothesis_is_registered_without_rewriting_history():
    old = research.daily_idea(date(2026, 10, 16))
    assert old['family'] == 'variance_ratio'
    idea = research.daily_idea(date(2026, 10, 21))
    assert idea['family'] == 'volatility_managed_trend'
    assert [(x.fast, x.slow) for x in idea['candidates']] == [(20,126),(40,126),(60,126)]
    assert research.latest_dated_idea(date(2026, 10, 21)) == idea
    with pytest.raises(TypeError):
        research.DAILY_IDEA_OVERRIDES['2026-10-21'] = ('trend', 'replacement', ())
    registered = {(x.family, x.fast, x.slow) for x in research.all_candidates()}
    assert {('volatility_managed_trend', x, 126) for x in (20,40,60)} <= registered


def test_holdout_mutation_cannot_change_parameter_selection():
    p = prices()
    boundary = int(len(p) * TRAIN_SHARE)
    changed = p.copy()
    changed[boundary:] = p[boundary-1] * np.exp(np.linspace(0, -.8, len(p)-boundary))
    idea = research.daily_idea(date(2026, 10, 21))
    before = pipeline.evaluate('SPY', bars(p), idea, 'daily', 20)
    after = pipeline.evaluate('SPY', bars(changed), idea, 'daily', 20)
    for key in ('strategy_key', 'selection_score_train', 'train'):
        assert before[key] == after[key]


def test_invalid_two_point_volatility_estimator_is_rejected():
    with pytest.raises(ValueError, match='two returns'):
        signal(Strategy('bad', 'volatility_managed_trend', 1, 126), prices(200))
