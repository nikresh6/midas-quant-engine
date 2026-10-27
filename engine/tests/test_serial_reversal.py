"""Synthetic fixtures verify mechanics, never reported investment returns."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy,signal,backtest
from midas.learning import walk_forward_optimize
from midas.research import daily_idea,latest_dated_idea,DAILY_IDEA_OVERRIDES

def candidate(q=20):return Strategy('Serial reversal','serial_reversal',q,126)

@pytest.mark.parametrize('q',[10,20,30])
def test_independent_correlation_and_scale_invariance(q):
    p=100*np.exp(np.cumsum(np.random.default_rng(27).normal(0,.01,900)))
    expected=np.zeros(len(p))
    for t in range(125,len(p)):
        r=np.log(p[t-124:t+1]/p[t-125:t])
        expected[t]=r[-1]<0 and np.corrcoef(r[:-1],r[1:])[0,1]<-q/100
    np.testing.assert_array_equal(signal(candidate(q),p),expected)
    np.testing.assert_array_equal(signal(candidate(q),p*1000),expected)

def test_alternating_returns_buy_only_down_days():
    p=100*np.exp(np.cumsum(np.tile([.01,-.01],200)))
    s=signal(candidate(),p)
    assert not s[:125].any()
    np.testing.assert_array_equal(s[125:],(np.diff(np.log(p))[124:]<0).astype(float))
    assert s.sum()>100

@pytest.mark.parametrize('drift',[0,.001,-.001])
def test_degenerate_variation_stays_cash(drift):
    p=100*np.exp(np.arange(400)*drift)
    assert not signal(candidate(),p).any()

def test_truncated_replay_and_future_invariance():
    p=100*np.exp(np.cumsum(np.random.default_rng(4).normal(0,.01,900)))
    s=signal(candidate(),p)
    np.testing.assert_array_equal(signal(candidate(),p[-320:])[125:],s[-195:])
    cut=int(len(p)*.55);q=p.copy();q[cut:]*=np.exp(np.linspace(0,3,len(p)-cut))
    np.testing.assert_array_equal(s[:cut],signal(candidate(),q)[:cut])
    pool=[candidate(n) for n in (10,20,30)]
    assert walk_forward_optimize(pool,p)==walk_forward_optimize(pool,q)

def test_threshold_nesting_and_next_bar_costs():
    p=100*np.exp(np.cumsum(np.random.default_rng(9).normal(0,.01,700)))
    assert np.all(signal(candidate(30),p)<=signal(candidate(20),p))
    assert np.all(signal(candidate(20),p)<=signal(candidate(10),p))
    held=signal(candidate(10),p)[:-1]
    expected=held*(p[1:]/p[:-1]-1)-abs(np.diff(np.r_[0.,held]))*.0008
    np.testing.assert_allclose(backtest(candidate(10),p),expected)

@pytest.mark.parametrize('q,slow',[(0,126),(100,126),(10,40)])
def test_invalid_configuration(q,slow):
    with pytest.raises(ValueError):Strategy('bad','serial_reversal',q,slow).validate()

def test_immutable_registry_does_not_import_unmerged_dates():
    assert daily_idea(date(2026,10,27))['family']=='serial_reversal'
    assert latest_dated_idea(date(2026,10,26))['family']=='variance_ratio'
    with pytest.raises(TypeError):DAILY_IDEA_OVERRIDES['2026-10-27']=None
