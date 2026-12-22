"""The engine must be causal, reproducible, unlevered and honest about uncertainty."""
import numpy as np
import pytest
from midas.v5 import engine, stats


@pytest.fixture(scope='module')
def full(market):
    return engine.run(market)


@pytest.mark.parametrize('cut', [420, 610, 899])
def test_past_decisions_never_change_when_future_arrives(market, full, cut):
    short = engine.run({s: rows[:cut] for s, rows in market.items()})
    np.testing.assert_allclose(short['target'], full['target'][:, :cut], atol=1e-12)
    np.testing.assert_allclose(short['regimes'], full['regimes'][:, :, :cut], atol=1e-12)
    np.testing.assert_allclose(short['trust_path'], full['trust_path'][:, :cut], atol=1e-12)


def test_future_shock_cannot_leak_backwards(market, full):
    changed = {s: [dict(r) for r in rows] for s, rows in market.items()}
    for r in changed['SPY'][700:]:
        for k in 'ohlc':
            r[k] *= 5
    other = engine.run(changed)
    np.testing.assert_allclose(other['target'][:, :700], full['target'][:, :700], atol=1e-12)


def test_regimes_are_probabilities_and_weights_are_long_only_unlevered(full):
    p = full['regimes'][:, :, engine.WARMUP:]
    np.testing.assert_allclose(p.sum(axis=0), 1, atol=1e-9)
    assert (p >= 0).all()
    assert (full['target'] >= 0).all() and (full['target'].sum(axis=0) <= 1+1e-9).all()
    assert (full['target'] <= engine.CONFIG['max_weight']+1e-9).all()


def test_no_evidence_means_hold_the_base_portfolio(market):
    prior = engine.run(market, learn=False)
    np.testing.assert_allclose(prior['target'], prior['static'])


def test_evidence_that_standing_aside_paid_reduces_the_weight():
    zero = np.zeros((5, 4, 5))
    saved, days = zero.copy(), zero.copy()
    saved[1, 3], days[1, 3] = 60., 300.
    mean, _ = engine.posterior(saved, days)['regime']
    assert mean[1, 3] > mean[1, 0] > 0
    assert mean[0, 3] == 0
    lost = engine.posterior(-saved, days)['regime'][0]
    assert lost[1, 3] < 0


def test_shrinkage_strengthens_with_evidence():
    def estimate(n):
        s, d = np.zeros((5, 4, 5)), np.zeros((5, 4, 5))
        s[0, 0], d[0, 0] = .1*n, n
        return engine.posterior(s, d)['regime'][0][0, 0]
    assert 0 < estimate(20) < estimate(200) < estimate(20000) < .1


def test_explanation_reproduces_the_target(full):
    x = engine.explain(full)
    for row in x['assets']:
        assert row['target_weight'] == pytest.approx(row['base_weight']*(1-row['agreement']*row['confidence']))
        for s in row['sleeves']:
            checks = s['conditions']
            if s['sleeve'] == 'momentum':
                assert s['position'] == pytest.approx(sum(c['passed'] for c in checks)/4)
            if s['sleeve'] == 'trend_filter':
                assert s['position'] == pytest.approx(sum(c['passed'] for c in checks)/2)
            if s['sleeve'] == 'relative_strength':
                assert s['position'] == float(all(c['passed'] for c in checks))


def test_simulation_costs_are_charged_on_turnover_only():
    c = np.full((1, 60), 100.)
    target = np.ones((1, 60))*.5
    net, turnover, _ = engine.simulate(c, c, target, 0, .001, .02)
    assert turnover[0] == pytest.approx(.5) and turnover[1:].sum() == 0
    assert np.prod(1+net) == pytest.approx(1-.0005)


def test_simulation_matches_buy_and_hold_when_fully_invested():
    rng = np.random.default_rng(1)
    c = 100*np.exp(np.cumsum(rng.normal(0, .01, (1, 80)), axis=1))
    net, _, _ = engine.simulate(c, c, np.ones((1, 80)), 0, 0., .02)
    assert np.prod(1+net) == pytest.approx(c[0, -1]/c[0, 1])


def test_report_labels_itself_as_simulation(full):
    report, _ = engine.evaluate(full, trials=200, draws=100)
    assert report['kind'] == 'historical_simulation'
    assert report['deflated_sharpe']['probability'] <= report['probabilistic_sharpe']


def test_analogues_exclude_unfinished_outcomes_and_report_skill(full):
    a = engine.analogues(full, 'SPY')
    last_allowed = full['dates'][-1-21]
    assert a['matches'] and all(m['date'] < last_allowed for m in a['matches'])
    assert set(a['summary']) >= {'median', 'worst', 'best', 'positive', 'count'}


def test_deflated_sharpe_falls_as_trials_rise():
    r = np.random.default_rng(2).normal(.0006, .01, 1500)
    p = [stats.deflated_sharpe(r, n)['probability'] for n in (1, 10, 1000)]
    assert p[0] > p[1] > p[2]


def test_duplicate_or_short_history_is_refused(market):
    with pytest.raises(ValueError):
        engine.run({s: rows[:200] for s, rows in market.items()})
    broken = {**market, 'SPY': market['SPY']+[market['SPY'][-1]]}
    with pytest.raises(ValueError):
        engine.run(broken)
