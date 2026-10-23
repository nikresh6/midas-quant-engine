import numpy as np
from midas.historical import historical_checks, _checks
from midas.learning import walk_forward_optimize
from midas.core import Strategy


def test_bounded_unique_training_windows_and_cost_order():
    p = 100*np.exp(np.cumsum(np.random.default_rng(12).normal(.001, .01, 525)))
    h = np.ones(524)
    result = historical_checks(p, h, 340)
    assert result['completed_checks'] == 100
    base = result['scenarios']['base_8bps']['checks']
    assert len({(c['start_return'], c['end_return_exclusive']) for c in base}) == 25
    for c, stressed in zip(base, result['scenarios']['cost_32bps']['checks']):
        assert 340 <= c['start_return'] < c['end_return_exclusive'] <= 524
        assert stressed['total_return'] <= c['total_return']
    assert result['independent'] is False and result['uses_holdout'] is False


def test_cash_is_not_success_and_short_coverage_is_honest():
    result = historical_checks(np.ones(50)*100, np.zeros(49), 10)
    assert result['completed_checks'] == 40
    assert result['profitable_checks'] == 0
    assert result['passed'] is False


def test_cache_reuses_only_identical_inputs_and_does_not_share_mutation():
    _checks.cache_clear()
    p = np.arange(100., 200.)
    h = np.ones(99)
    a = historical_checks(p, h, 60)
    a['completed_checks'] = -1
    assert historical_checks(p, h, 60)['completed_checks'] > 0
    assert _checks.cache_info().hits == 1
    p[-1] += 1
    historical_checks(p, h, 60)
    assert _checks.cache_info().misses == 2


def test_holdout_cannot_change_windows_scores_or_winner():
    p = 100*np.exp(np.cumsum(np.random.default_rng(8).normal(0, .01, 955)))
    candidates = [Strategy('a', 'reversion', 3, 25), Strategy('b', 'trend', 10, 60)]
    before = walk_forward_optimize(candidates, p)
    p[int(len(p)*.55):] *= 7
    after = walk_forward_optimize(candidates, p)
    assert before == after
    assert all(t['score'] <= t['training_robustness']['historical_checks']['score'] for t in before['trials'])


def test_flat_invested_window_pays_both_entry_and_exit():
    r = historical_checks(np.ones(100)*100, np.ones(99), 60)
    for c in r['scenarios']['base_8bps']['checks']:
        assert np.isclose(c['total_return'], (1-.0008)**2-1)
