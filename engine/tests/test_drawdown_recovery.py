"""Synthetic fixtures test causality and arithmetic, never claimed returns."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy, signal, backtest
from midas.learning import walk_forward_optimize
from midas.research import daily_idea, DAILY_IDEA_OVERRIDES

def strategy(threshold=50):
    return Strategy('recovery', 'drawdown_recovery', threshold, 126)

def path(last):
    return np.r_[np.full(60,100.), np.linspace(99,80,40), np.full(25,80.),last]

@pytest.mark.parametrize('threshold,last,expected',[(50,89.99,0),(50,90,1),(65,92.99,0),(65,93,1),(80,96,1),(50,100,0),(50,80,0)])
def test_known_recovery(threshold,last,expected):
    out=signal(strategy(threshold),path(last))
    assert np.count_nonzero(out[:-1])==0
    assert out[-1]==expected

def test_no_drawdown_or_small_decline_stays_cash():
    for p in [np.full(200,100.), np.linspace(80,100,200),np.r_[np.full(100,100.),98,99,np.full(24,99.)]]:
        assert not signal(strategy(),p).any()

def test_peak_must_precede_trough():
    # Global min before global max must not masquerade as a 20% drawdown.
    p=np.r_[np.full(60,80.),np.linspace(80,100,40),np.full(26,99.)]
    assert signal(strategy(),p)[-1]==0

def test_prefix_invariance_and_bounded_replay():
    p=100*np.exp(np.cumsum(np.random.default_rng(29).normal(0,.02,500)))
    out=signal(strategy(),p)
    for end in (126,200,400,500):
        assert signal(strategy(),p[:end])[-1]==out[end-1]
        assert signal(strategy(),p[end-126:end])[-1]==out[end-1]
    assert set(out)<= {0.,1.}
    np.testing.assert_array_equal(out,signal(strategy(),p*7))

def test_return_is_shifted_and_cost_is_charged():
    p=np.r_[path(90),99.,np.full(100,99.)]
    r=backtest(strategy(),p)
    assert r[124]==0  # Recovery bar is not held.
    assert r[125]==pytest.approx(.1-.0008)

def test_holdout_cannot_change_selection():
    p=100*np.exp(.08*np.sin(np.arange(900)/15))
    pool=daily_idea(date(2026,10,29))['candidates']
    a=walk_forward_optimize(pool,p)
    q=p.copy();q[495:]*=np.linspace(.5,3,405)
    b=walk_forward_optimize(pool,q)
    assert a['selected']==b['selected']
    assert a['score']==b['score']

def test_registry_immutable_and_parameters_validated():
    assert daily_idea(date(2026,10,16))['family']=='variance_ratio'
    with pytest.raises(TypeError):
        DAILY_IDEA_OVERRIDES['2026-10-29']=None
    for fast,slow in [(49,126),(50,125),(80,200)]:
        with pytest.raises(ValueError):
            signal(Strategy('bad','drawdown_recovery',fast,slow),path(90))
