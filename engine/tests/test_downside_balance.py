"""Synthetic fixtures test accounting and causality, not performance."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy, signal, backtest
from midas.learning import walk_forward_optimize
from midas.research import daily_idea, DAILY_IDEA_OVERRIDES, latest_dated_idea


def candidate(threshold=40):
    return Strategy('Downside balance', 'downside_balance', threshold, 126)


@pytest.mark.parametrize('drift,expected',[(.001,1),(-.001,0),(0,0)])
def test_warmup_direction_and_flat_path(drift, expected):
    p=100*np.exp(np.arange(400)*drift)
    s=signal(candidate(),p)
    assert not s[:125].any()
    assert np.all(s[125:]==expected)
    assert set(s).issubset({0.,1.})


def test_matches_independent_scalar_formula_and_scale_invariance():
    p=100*np.exp(np.cumsum(np.random.default_rng(71).normal(.001,.01,500)))
    actual=signal(candidate(),p)
    expected=np.zeros(len(p))
    for t in range(125,len(p)):
        w=p[t-125:t+1]
        r=[np.log(w[i]/w[i-1]) for i in range(1,len(w))]
        ratio=sum(x*x for x in r if x<0)/sum(x*x for x in r)
        expected[t]=w[-1]>w[0] and ratio<.40
    np.testing.assert_array_equal(actual,expected)
    np.testing.assert_array_equal(actual,signal(candidate(),p*1000))


def test_future_prices_cannot_change_signals_or_selection():
    p=100*np.exp(np.cumsum(np.random.default_rng(2).normal(.0003,.01,955)))
    altered=p.copy();cut=int(len(p)*.55)
    altered[cut:]*=np.exp(np.linspace(0,2,len(p)-cut))
    np.testing.assert_array_equal(signal(candidate(),p)[:cut],signal(candidate(),altered)[:cut])
    pool=[candidate(n) for n in (35,40,45)]
    assert walk_forward_optimize(pool,p)==walk_forward_optimize(pool,altered)


def test_next_bar_accounting_and_cost_drag():
    p=100*np.exp(np.cumsum(np.random.default_rng(4).normal(.001,.01,600)))
    held=signal(candidate(),p)[:-1]
    expected=held*(p[1:]/p[:-1]-1)-abs(np.diff(np.r_[0.,held]))*.0008
    np.testing.assert_allclose(backtest(candidate(),p),expected)
    assert np.prod(1+backtest(candidate(),p,32))<=np.prod(1+backtest(candidate(),p,8))


def test_less_restrictive_threshold_nests_positions():
    p=100*np.exp(np.cumsum(np.random.default_rng(9).normal(.0005,.01,700)))
    assert np.all(signal(candidate(35),p)<=signal(candidate(40),p))
    assert np.all(signal(candidate(40),p)<=signal(candidate(45),p))


@pytest.mark.parametrize('threshold,lookback',[(50,126),(0,126),(20,40)])
def test_invalid_configuration(threshold,lookback):
    with pytest.raises(ValueError): Strategy('bad','downside_balance',threshold,lookback).validate()


def test_dated_entry_is_immutable_and_does_not_rewrite_past():
    assert daily_idea(date(2026,10,24))['family']=='downside_balance'
    assert latest_dated_idea(date(2026,10,23))['family']=='variance_ratio'
    with pytest.raises(TypeError): DAILY_IDEA_OVERRIDES['2026-10-24']=None
