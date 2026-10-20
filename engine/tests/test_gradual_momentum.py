"""Synthetic price paths below are isolated correctness tests, never research data."""
from datetime import date
import numpy as np
import pytest
from midas import core, learning, pipeline, research
from midas.core import Strategy, signal, backtest, TRAIN_SHARE
from midas.storage import Storage
from scripts.validate_gradual_momentum import (
    fixed_allocation_returns, momentum_control, net_returns, next_open_returns,
    paired_excess, read_export)


def candidate(window=63):
    return Strategy('gradual', 'gradual_momentum', 5, window)


def path(n=952):
    return 100 * np.exp(np.cumsum(np.random.default_rng(517).normal(.0005,.012,n)))


def oracle(prices, skip, window):
    # Deliberately scalar, with explicit close-to-close sign counting.
    answer = []
    for t in range(len(prices)):
        if t < skip + window:
            answer.append(0.)
            continue
        right = t-skip
        positive, negative = 0, 0
        for i in range(right-window+1, right+1):
            positive += prices[i] > prices[i-1]
            negative += prices[i] < prices[i-1]
        answer.append(float(prices[right] > prices[right-window]
                            and 5 * (positive-negative) >= window))
    return np.array(answer)


@pytest.mark.parametrize('window', [63,126,189])
def test_independent_scalar_oracle_warmup_and_binary_bounds(window):
    p = path()
    actual = signal(candidate(window), p)
    np.testing.assert_array_equal(actual, oracle(p,5,window))
    assert not actual[:window+5].any()
    assert set(actual).issubset({0.,1.})


def test_equal_total_gain_different_information_path():
    gradual = np.r_[np.linspace(100,110,11), np.full(2,110.)]
    jump = np.r_[np.full(10,100.),110.,110.,110.]
    assert gradual[-3] == jump[-3]
    assert core.gradual_momentum_signal(gradual,2,10)[-1] == 1
    assert core.gradual_momentum_signal(jump,2,10)[-1] == 0


def test_exact_threshold_zeros_and_positive_return_are_separate_conditions():
    # Six positive and four negative returns: imbalance 2/10, exact pass.
    increments = np.array([2.,-1.,2.,-1.,2.,-1.,2.,-1.,2.,2.])
    p = np.r_[100.,100+np.cumsum(increments),105.,105.]
    assert core.gradual_momentum_signal(p,2,10)[-1] == 1
    # Five positives and four negatives plus one zero gives 1/10, fails.
    increments[-1] = 0
    p = np.r_[100.,100+np.cumsum(increments),105.,105.]
    assert core.gradual_momentum_signal(p,2,10)[-1] == 0
    # Positive sign breadth is insufficient when the formation loses money.
    increments = np.r_[np.ones(6),np.full(4,-3.)]
    p = np.r_[100.,100+np.cumsum(increments),105.,105.]
    assert core.gradual_momentum_signal(p,2,10)[-1] == 0


def test_recent_skipped_returns_cannot_affect_formation():
    p = np.r_[np.linspace(100,120,64), np.full(5,120.)]
    a = signal(candidate(),p)[-1]
    p[-5:] = [500,1,900,2,700]
    assert a == 1 == signal(candidate(),p)[-1]


@pytest.mark.parametrize('cutoff', [200,500,800])
def test_prefix_causality_and_scale_invariance(cutoff):
    p = path()
    s = candidate()
    np.testing.assert_array_equal(signal(s,p)[:cutoff],signal(s,p[:cutoff]))
    np.testing.assert_array_equal(signal(s,p),signal(s,p*1024))
    changed = p.copy()
    changed[cutoff:] *= np.exp(np.linspace(-1,1,len(p)-cutoff))
    np.testing.assert_array_equal(signal(s,p)[:cutoff],signal(s,changed)[:cutoff])


@pytest.mark.parametrize('p', [np.ones(400)*100, np.linspace(500,100,400)])
def test_flat_and_declining_prices_stay_cash(p):
    assert not signal(candidate(),p).any()


@pytest.mark.parametrize('p', [[100.,np.nan,101.], [100.,np.inf], [0.,100.], [-1.,100.], [[1.,2.],[3.,4.]]])
def test_invalid_prices_rejected(p):
    with pytest.raises(ValueError):
        signal(candidate(),p)


@pytest.mark.parametrize('skip,window', [(True,63),(5.,63),(5,63.5),(0,63),(63,63),(5,261)])
def test_invalid_windows_rejected(skip,window):
    with pytest.raises(ValueError):
        signal(Strategy('invalid','gradual_momentum',skip,window),path())


def test_return_shift_and_transition_costs():
    p = path()
    s = candidate()
    sig = signal(s,p)
    # Independent scalar accounting verifies no same-bar return is earned.
    previous = 0.
    expected = []
    for i in range(len(p)-1):
        held = sig[i]
        expected.append(held*(p[i+1]/p[i]-1)-abs(held-previous)*.0008)
        previous = held
    np.testing.assert_allclose(backtest(s,p),expected,rtol=0,atol=1e-15)
    np.testing.assert_allclose(net_returns(p,sig),expected,rtol=0,atol=1e-15)
    extra_cost = backtest(s,p,32)-backtest(s,p,8)
    np.testing.assert_allclose(extra_cost,-np.abs(np.diff(np.r_[0.,sig[:-1]]))*.0024,atol=1e-15)


def test_next_open_accounting_excludes_close_to_next_open_jump():
    opens = np.array([90.,100.,110.,99.,120.])
    positions = np.array([1.,1.,0.,1.,0.])
    np.testing.assert_allclose(next_open_returns(opens,positions),[.1-.0008,-.1,-.0008])
    # Last two close decisions have no mature open-to-open outcome.
    positions[-2:] = 0
    np.testing.assert_allclose(next_open_returns(opens,positions),[.1-.0008,-.1,-.0008])
    np.testing.assert_allclose(net_returns(opens,np.ones(5),8,1),[0.,.1-.0008,-.1,120/99-1])


def test_ablation_uses_identical_formation_and_skip():
    p = path()
    s = candidate()
    simple = momentum_control(p,s.fast,s.slow)
    assert np.all(signal(s,p) <= simple)
    assert not simple[:s.fast+s.slow].any()


def test_static_control_keeps_fixed_units_and_includes_initial_cost():
    p = np.array([100.,120.,90.,110.])
    actual = fixed_allocation_returns(p,.4,8)
    units = .4*(1-.0008)/100
    equity = .6 + units*p[1:]
    np.testing.assert_allclose(actual,equity/np.r_[1.,equity[:-1]]-1)
    np.testing.assert_array_equal(fixed_allocation_returns(p,0),np.zeros(3))
    assert np.prod(1+actual) == pytest.approx(.6+units*p[-1])


@pytest.mark.parametrize('bad', ['duplicate','unordered','naive','intraday','forming','ohlc','missing_symbol'])
def test_export_rejects_invalid_or_uncompleted_source_data(tmp_path,bad):
    from datetime import datetime,timedelta,timezone
    from zoneinfo import ZoneInfo
    import json
    rows = [{'timestamp':(datetime(2023,1,1,tzinfo=ZoneInfo('America/New_York'))+timedelta(days=i)).astimezone(timezone.utc).isoformat(),
             'open':100.,'high':110.,'low':90.,'close':101.} for i in range(400)]
    data = {'bars':{symbol:[dict(row) for row in rows] for symbol in pipeline.SYMBOLS}}
    source = tmp_path/'source.json'
    source.write_text(json.dumps(data))
    assert read_export(source)[1] == data
    if bad == 'duplicate':
        data['bars']['SPY'][-1] = dict(rows[-2])
    elif bad == 'unordered':
        data['bars']['SPY'][0],data['bars']['SPY'][1] = data['bars']['SPY'][1],data['bars']['SPY'][0]
    elif bad == 'naive':
        data['bars']['SPY'][0]['timestamp'] = '2023-01-01T05:00:00'
    elif bad == 'intraday':
        data['bars']['SPY'][0]['timestamp'] = '2023-01-01T16:00:00+00:00'
    elif bad == 'forming':
        data['bars']['SPY'][-1]['timestamp'] = '2026-10-20T04:00:00+00:00'
    elif bad == 'ohlc':
        data['bars']['SPY'][0]['low'] = 105.
    elif bad == 'missing_symbol':
        del data['bars']['GLD']
    source.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        read_export(source)


def test_bootstrap_pairs_dates_and_reports_zero_for_identical_controls():
    r = np.diff(path())/path()[:-1]
    out = paired_excess(r,r,n=23)
    assert out['mean_daily_excess'] == out['mean_daily_excess_p05'] == out['mean_daily_excess_p95'] == 0
    assert out == paired_excess(r,r,n=23)
    shift = paired_excess(r+.001,r,n=23)
    assert shift['mean_daily_excess_p05'] == pytest.approx(.001)


def test_first_55_percent_only_and_holdout_perturbation(monkeypatch):
    p = path()
    idea = research.daily_idea(date(2026,10,20))
    boundary = int(len(p)*TRAIN_SHARE)
    real_backtest, real_signal = learning.backtest, learning.signal
    seen = []
    def checked_backtest(s, x):
        seen.append(len(x))
        np.testing.assert_array_equal(x,p[:boundary])
        return real_backtest(s,x)
    def checked_signal(s,x):
        np.testing.assert_array_equal(x,p[:boundary])
        return real_signal(s,x)
    monkeypatch.setattr(learning,'backtest',checked_backtest)
    monkeypatch.setattr(learning,'signal',checked_signal)
    before = learning.walk_forward_optimize(idea['candidates'],p)
    changed = p.copy()
    changed[boundary:] *= np.exp(np.linspace(-1,1,len(p)-boundary))
    after = learning.walk_forward_optimize(idea['candidates'],changed)
    assert before == after
    assert seen == [boundary]*6


def test_registry_append_only_and_bounded_search():
    assert research.DAILY_IDEA_OVERRIDES['2026-10-16'] == (
        'variance_ratio','Positive drift with statistically detectable return persistence',((2,126),(4,126),(8,126)))
    with pytest.raises(TypeError):
        research.DAILY_IDEA_OVERRIDES['2026-10-20'] = ()
    latest = research.latest_dated_idea(date(2026,10,21))
    assert latest['family'] == 'gradual_momentum'
    assert [(s.fast,s.slow) for s in latest['candidates']] == [(5,63),(5,126),(5,189)]
    pool = research.diversified_idea(date(2026,10,20))['candidates']
    assert len(pool) <= 12
    assert set(latest['candidates']).issubset(set(pool))
    assert set(latest['candidates']).issubset(set(research.all_candidates()))


def test_sparse_holdout_never_runs_bootstrap(monkeypatch):
    bars = [{'t':f'bar-{i:04}', 'c':100.} for i in range(952)]
    def forbidden(*args,**kwargs):
        raise AssertionError('No stress on cash-only evidence')
    monkeypatch.setattr(pipeline,'bootstrap_stress',forbidden)
    result = pipeline.evaluate('SPY',bars,research.daily_idea(date(2026,10,20)),'daily',10000)
    assert result['robustness']['simulations'] == 0
    assert result['robustness']['sharpe_p05'] is None
    assert not result['passed_research_gates']


def test_new_family_forward_samples_are_not_backfilled(tmp_path,monkeypatch):
    from datetime import datetime,timedelta,timezone
    monkeypatch.delenv('MIDAS_ENV',raising=False)
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'forward.db'))
    store = Storage()
    p = path(501)
    bars = [{'t':(datetime(2023,1,1,tzinfo=timezone.utc)+timedelta(days=i)).isoformat(),'c':float(c)} for i,c in enumerate(p)]
    store.observe_shadow('SPY',bars[:500],[candidate()])
    assert store.shadow_leaders()[0]['observations'] == 0
    store.observe_shadow('SPY',bars[:500],[candidate()])
    assert store.shadow_leaders()[0]['observations'] == 0
    store.observe_shadow('SPY',bars,[candidate()],record_signals=False)
    entry = store.shadow_leaders()[0]
    assert entry['observations'] == 1
    assert not entry['eligible_shadow']
    store.observe_shadow('SPY',bars,[candidate()],record_signals=False)
    assert store.shadow_leaders()[0]['observations'] == 1
