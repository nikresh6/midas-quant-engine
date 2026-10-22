"""Synthetic fixtures only: causal anchor semantics and selection isolation."""
from datetime import date
import numpy as np
import pytest
from midas import learning
from midas.core import Strategy, signal, backtest, TRAIN_SHARE
from midas.research import (DAILY_IDEA_OVERRIDES, daily_idea, latest_dated_idea,
                            diversified_idea, all_candidates)
from midas.pipeline import evaluate
from test_pipeline import make_bars, setup_store


def candidate(distance=5):
    return Strategy('seasoned', 'seasoned_peak', distance, 252)


def oracle(prices, distance):
    result = []
    for t, close in enumerate(prices):
        if t < 251:
            result.append(0.)
            continue
        high, high_index = -float('inf'), -1
        for i in range(t-251, t+1):
            if prices[i] >= high:
                high, high_index = prices[i], i
        result.append(float(t-high_index >= 20 and close >= high*(100-distance)/100))
    return np.array(result)


@pytest.mark.parametrize('distance', [2, 5, 10])
def test_scalar_oracle_prefix_scale_and_bounds(distance):
    p = 100*np.exp(np.cumsum(np.random.default_rng(19).normal(0, .015, 900)))
    actual = signal(candidate(distance), p)
    np.testing.assert_array_equal(actual, oracle(p, distance))
    assert set(actual) == {0., 1.}
    assert not actual[:251].any()
    for end in (251, 252, 300, 600, 899):
        np.testing.assert_array_equal(signal(candidate(distance), p[:end]), actual[:end])
    np.testing.assert_array_equal(signal(candidate(distance), p*11), actual)
    # Changing the left edge cannot matter after the finite warmup.
    np.testing.assert_array_equal(signal(candidate(distance), p[123:])[251:], actual[374:])


def test_most_recent_tied_high_resets_age_and_exact_age_boundary():
    p = np.full(300, 96.)
    p[220] = p[240] = 100.
    out = signal(candidate(), p)
    assert out[259] == 0.  # Latest tied high is 19 bars old.
    assert out[260] == 1.  # Exactly 20 bars is eligible.
    p[261] = 100.
    out = signal(candidate(), p)
    assert not out[261:281].any()
    assert out[281] == 1.


@pytest.mark.parametrize('distance', [2, 5, 10])
def test_inclusive_distance_boundary_and_one_tick_outside(distance):
    p = np.full(300, 80.)
    p[270] = 100.
    p[-1] = 100-distance
    assert signal(candidate(distance), p)[-1] == 1
    p[-1] -= .00001
    assert signal(candidate(distance), p)[-1] == 0


def test_age_filter_is_not_a_breakout_or_unfiltered_proximity_rule():
    p = np.full(300, 96.)
    p[270] = 100.
    assert signal(candidate(), p)[-1] == 1
    # The same endpoint and maximum, moved to five bars ago, changes the signal.
    p[270], p[294] = 96., 100.
    assert signal(candidate(), p)[-1] == 0
    p[-1] = 101.  # Fresh high remains flat despite strong price momentum.
    assert signal(candidate(), p)[-1] == 0


@pytest.mark.parametrize('p', [np.full(500,100.), np.arange(1.,501.), np.arange(500.,0.,-1.)])
def test_flat_monotone_and_deep_drawdown_stay_cash(p):
    assert not signal(candidate(), p).any()


@pytest.mark.parametrize('p', [[100.,np.nan], [100.,np.inf], [100.,0.], [[100.,101.]], 100.])
def test_invalid_prices_fail(p):
    with pytest.raises(ValueError):
        signal(candidate(), p)


@pytest.mark.parametrize('fast,slow', [(3,252), (5,251), (5.,252), (True,252)])
def test_unregistered_parameter_meanings_rejected(fast,slow):
    with pytest.raises(ValueError):
        Strategy('bad','seasoned_peak',fast,slow).validate()


@pytest.mark.parametrize('bps', [8,16,32])
def test_next_return_and_turnover_match_scalar_accounting(bps):
    p = 100*np.exp(np.cumsum(np.random.default_rng(23).normal(0,.02,900)))
    weights = oracle(p,5)
    expected, previous = [], 0.
    for t in range(len(p)-1):
        expected.append(weights[t]*(p[t+1]/p[t]-1)-abs(weights[t]-previous)*bps/10000)
        previous = weights[t]
    np.testing.assert_allclose(backtest(candidate(),p,bps),expected,atol=1e-14)


def test_every_training_call_stays_in_prefix_and_holdout_cannot_change_choice(monkeypatch):
    p = np.array([b['c'] for b in make_bars(954)])
    idea = daily_idea(date(2026,10,22))
    original = learning.signal
    sizes = []
    def spy(s, prices):
        sizes.append(len(prices))
        return original(s,prices)
    monkeypatch.setattr(learning,'signal',spy)
    before = learning.walk_forward_optimize(idea['candidates'],p)
    boundary = int(len(p)*TRAIN_SHARE)
    changed = p.copy()
    changed[boundary:] = p[boundary-1]*np.exp(np.linspace(0,2,len(p)-boundary))
    assert before == learning.walk_forward_optimize(idea['candidates'],changed)
    assert sizes == [boundary]*6


def test_immutable_registration_prior_date_and_bounded_pool():
    assert DAILY_IDEA_OVERRIDES['2026-10-16'] == (
        'variance_ratio','Positive drift with statistically detectable return persistence',
        ((2,126),(4,126),(8,126)))
    with pytest.raises(TypeError):
        DAILY_IDEA_OVERRIDES['2026-10-22'] = ()
    assert latest_dated_idea(date(2026,10,21))['family'] == 'variance_ratio'
    assert latest_dated_idea(date(2026,10,23))['family'] == 'seasoned_peak'
    idea = diversified_idea(date(2026,10,22))
    assert len(idea['candidates']) <= 12
    assert {'seasoned_peak','trend','reversion'} <= {s.family for s in idea['candidates']}
    assert len([s for s in all_candidates() if s.family=='seasoned_peak']) == 3


def test_zero_activity_pipeline_suppresses_stress():
    bars = make_bars(954)
    for b in bars:
        b['c'] = 100.
    result = evaluate('SPY',bars,daily_idea(date(2026,10,22)),'daily',10000)
    assert result['robustness']['simulations'] == 0
    assert result['robustness']['sharpe_p05'] is None
    assert not result['passed_research_gates']
    assert len(result['gates']) == 8
    assert len(result['optimization']['trials']) == 3


def test_new_family_does_not_backfill_forward_evidence(tmp_path,monkeypatch):
    store = setup_store(tmp_path,monkeypatch)
    bars = make_bars(700)
    candidates = [candidate()]
    first = store.observe_shadow('SPY',bars,candidates)
    assert first['recorded'] == 1 and first['resolved'] == 0
    assert store.observe_shadow('SPY',bars,candidates)['resolved'] == 0
    assert store.observe_shadow('SPY',make_bars(701),candidates)['resolved'] == 1
    row = store.shadow_leaders(min_observations=60)[0]
    assert row['observations'] == 1 and row['eligible_shadow'] is False
