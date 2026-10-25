"""Synthetic fixtures verify the state machine, not investment performance."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy, signal, backtest
from midas.learning import walk_forward_optimize
from midas.research import daily_idea, DAILY_IDEA_OVERRIDES, latest_dated_idea


def strategy(band=2, slow=126):
    return Strategy('Band memory', 'band_memory', band, slow)


def test_retains_both_long_and_cash_inside_band():
    p=np.r_[np.full(60,100.),110.,100.,90.,100.]
    s=signal(strategy(2,60),p)
    np.testing.assert_array_equal(s[-4:],[1,1,0,0])
    assert not s[:60].any()


def test_boundary_equality_retains_previous_state():
    # Integer-valued windows sum exactly to 6000, avoiding fixture rounding.
    upper=np.r_[98.,np.full(58,100.),102.]
    assert signal(strategy(2,60),upper)[-1]==0
    lower=np.r_[np.full(60,100.),110.,102.,np.full(58,100.),98.]
    s=signal(strategy(2,60),lower)
    assert s[60]==1 and s[-1]==1



@pytest.mark.parametrize('drift,expected',[(.001,1),(-.001,0),(0,0)])
def test_monotone_paths_and_warmup(drift,expected):
    p=100*np.exp(np.arange(400)*drift)
    s=signal(strategy(),p)
    assert not s[:125].any()
    assert np.all(s[125:]==expected)


def test_independent_scalar_state_machine_and_scale_invariance():
    p=100*np.exp(np.cumsum(np.random.default_rng(25).normal(.0005,.012,600)))
    expected=[];state=0
    for t,price in enumerate(p):
        if t>=125:
            avg=sum(p[t-125:t+1])/126
            if price>avg*1.02:state=1
            elif price<avg*.98:state=0
        expected.append(state)
    np.testing.assert_array_equal(signal(strategy(),p),expected)
    np.testing.assert_array_equal(signal(strategy(),p*1000),expected)


def test_prefix_and_training_selection_are_causal():
    p=100*np.exp(np.cumsum(np.random.default_rng(44).normal(.0004,.015,950)))
    changed=p.copy();cut=int(len(p)*.55);changed[cut:]*=np.exp(np.linspace(0,-3,len(p)-cut))
    np.testing.assert_array_equal(signal(strategy(),p)[:cut],signal(strategy(),changed)[:cut])
    np.testing.assert_array_equal(signal(strategy(),p[:cut]),signal(strategy(),p)[:cut])
    pool=[strategy(n) for n in (1,2,3)]
    assert walk_forward_optimize(pool,p)==walk_forward_optimize(pool,changed)


def test_next_bar_cost_accounting():
    p=100*np.exp(np.cumsum(np.random.default_rng(4).normal(.001,.015,600)))
    held=signal(strategy(),p)[:-1]
    expected=held*(p[1:]/p[:-1]-1)-abs(np.diff(np.r_[0.,held]))*.0008
    np.testing.assert_allclose(backtest(strategy(),p),expected)
    assert np.prod(1+backtest(strategy(),p,32))<=np.prod(1+backtest(strategy(),p,8))


@pytest.mark.parametrize('band,slow',[(0,126),(6,126),(2,40)])
def test_invalid_configuration(band,slow):
    with pytest.raises(ValueError):strategy(band,slow).validate()


def test_registry_preserves_past_and_is_immutable():
    assert daily_idea(date(2026,10,25))['family']=='band_memory'
    assert latest_dated_idea(date(2026,10,24))['family']=='variance_ratio'
    with pytest.raises(TypeError):DAILY_IDEA_OVERRIDES['2026-10-25']=None
