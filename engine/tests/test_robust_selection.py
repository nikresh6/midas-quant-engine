"""Synthetic fixtures verify training boundaries and execution assumptions."""
from copy import deepcopy
import numpy as np
import pytest
from midas.core import Strategy, metrics, TRAIN_SHARE
from midas.learning import training_scenarios, walk_forward_optimize
from midas.pipeline import evaluate
from test_pipeline import make_bars, setup_store


def test_training_scenarios_match_independent_cost_and_latency_accounting():
    p = 100 * np.exp(np.cumsum(np.random.default_rng(7).normal(.0004, .01, 400)))
    held = np.tile([0., 0.5, 1., 1., 0.], 80)[:-1]
    bounds = (250, 320, 399)
    actual = training_scenarios(p, held, bounds)
    # Scalar accounting charges fractional entry, adjustment and exit turnover.
    for name, shift, bps in [('base_8bps', 0, 8), ('cost_32bps', 0, 32), ('delay_one_bar', 1, 8)]:
        net, previous = [], 0.
        for i in range(len(p)-1):
            weight = held[i-shift] if i >= shift else 0.
            net.append(weight*(p[i+1]/p[i]-1) - abs(weight-previous)*bps/10000)
            previous = weight
        assert actual['scenarios'][name]['folds'] == [metrics(net[250:320]), metrics(net[320:399])]
    worst = min(np.clip(f['sharpe'], -5, 5) for s in actual['scenarios'].values() for f in s['folds'])
    assert actual['score'] <= worst
    assert actual['uses_holdout'] is False


def test_profitable_base_can_fail_when_transaction_costs_erase_edge():
    p = 100 * 1.002**np.arange(400)
    held = np.tile([1., 0.], 200)[:-1]
    result = training_scenarios(p, held, (250, 320, 399))
    assert result['scenarios']['base_8bps']['positive_folds'] == 2
    assert result['scenarios']['cost_32bps']['positive_folds'] == 0
    assert result['passed'] is False
    assert result['score'] < 0


def test_holdout_cannot_change_any_training_scenario_or_choice():
    p = np.array([b['c'] for b in make_bars(710)])
    candidates = [Strategy('fast', 'reversion', 3, 25), Strategy('slow', 'reversion', 8, 40)]
    before = walk_forward_optimize(candidates, p)
    changed = p.copy()
    cutoff = int(len(p) * TRAIN_SHARE)
    changed[cutoff:] *= np.exp(np.linspace(0, -3, len(p)-cutoff))
    after = walk_forward_optimize(candidates, changed)
    assert before == after


def test_optimizer_ranks_weakest_execution_scenario_and_respects_activity():
    p = np.array([b['c'] for b in make_bars(710)])
    candidates = [Strategy('r3', 'reversion', 3, 25), Strategy('r5', 'reversion', 5, 30),
                  Strategy('r8', 'reversion', 8, 40)]
    result = walk_forward_optimize(candidates, p)
    eligible = [t for t in result['trials'] if t['informative']]
    assert eligible
    chosen = next(t for t in result['trials'] if t['fast'] == result['selected'].fast)
    # Training-only ETF alpha is now an explicit selection objective, not
    # merely the weakest stress-scenario Sharpe ratio.
    assert chosen['score'] == max(t['score'] for t in eligible)
    assert chosen['score'] == pytest.approx(
        chosen['training_robustness']['score'] +
        chosen['training_alpha']['selection_score_adjustment'])
    assert all(t['training_alpha']['uses_holdout'] is False for t in result['trials'])
    assert result['selection_robust'] == bool(
        chosen['training_robustness']['passed'] and
        chosen['training_alpha']['worst_fold_annualized_excess'] > 0)


def test_old_algorithm_cannot_supply_stress_to_new_same_bar_evaluation(tmp_path, monkeypatch):
    store = setup_store(tmp_path, monkeypatch)
    candidate = Strategy('r3', 'reversion', 3, 25)
    current = evaluate('SPY', make_bars(710), {'candidates': [candidate]}, 'daily', 10)
    old = deepcopy(current)
    old['evaluation_version'] = 'historical-checklist-v1'
    assert store.add_experiment('daily', old)
    assert store.add_experiment('daily', current)
    assert not store.add_experiment('daily', current)
    store.add_research(old)
    entry = store.strategy_dashboard(['SPY'], [candidate])[0]['evaluations']['daily']
    assert 'result' not in entry
    assert entry['trial']['training_robustness'] == current['training_robustness']
    store.add_research(current)
    entry = store.strategy_dashboard(['SPY'], [candidate])[0]['evaluations']['daily']
    assert entry['result']['evaluation_version'] == current['evaluation_version']
