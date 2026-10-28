"""Synthetic fixtures test causal voting, never performance claims."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy, signal, backtest
from midas.learning import walk_forward_optimize
from midas.research import daily_idea, latest_dated_idea, DAILY_IDEA_OVERRIDES

def candidate(v=3):return Strategy('Horizon consensus','horizon_consensus',v,253)

@pytest.mark.parametrize('v',[2,3,4])
def test_votes_against_independent_reference(v):
    p=100*np.exp(np.cumsum(np.random.default_rng(28).normal(.0003,.01,1000)))
    expected=np.zeros(len(p))
    for t in range(252,len(p)):
        returns=[p[t]/p[t-k]-1 for k in [21,63,126,252]]
        expected[t]=len([r for r in returns if r>0])>=v
    np.testing.assert_array_equal(signal(candidate(v),p),expected)
    np.testing.assert_array_equal(signal(candidate(v),p*100),expected)

@pytest.mark.parametrize('drift,value',[(0,0),(.001,1),(-.001,0)])
def test_warmup_direction_and_ties(drift,value):
    p=100*np.exp(np.arange(600)*drift)
    s=signal(candidate(),p)
    assert not s[:252].any()
    assert np.all(s[252:]==value)

def test_exact_vote_thresholds():
    p=np.full(400,100.)
    for n in range(5):
        q=p.copy()
        for lag in (21,63,126,252)[:n]:q[-1-lag]=90.
        for v in (2,3,4):assert signal(candidate(v),q)[-1]==float(n>=v)

def test_future_training_and_truncated_replay():
    p=100*np.exp(np.cumsum(np.random.default_rng(7).normal(.0005,.01,1100)))
    s=signal(candidate(),p);cut=int(len(p)*.55)
    q=p.copy();q[cut:]*=np.exp(np.linspace(0,2,len(p)-cut))
    np.testing.assert_array_equal(s[:cut],signal(candidate(),q)[:cut])
    np.testing.assert_array_equal(s[-68:],signal(candidate(),p[-320:])[252:])
    pool=[candidate(n) for n in (2,3,4)]
    assert walk_forward_optimize(pool,p)==walk_forward_optimize(pool,q)

def test_nested_thresholds_next_bar_and_costs():
    p=100*np.exp(np.cumsum(np.random.default_rng(9).normal(.0003,.01,900)))
    assert np.all(signal(candidate(4),p)<=signal(candidate(3),p))
    assert np.all(signal(candidate(3),p)<=signal(candidate(2),p))
    held=signal(candidate(),p)[:-1]
    np.testing.assert_allclose(backtest(candidate(),p),held*(p[1:]/p[:-1]-1)-abs(np.diff(np.r_[0.,held]))*.0008)
    assert np.prod(1+backtest(candidate(),p,32))<=np.prod(1+backtest(candidate(),p,8))

@pytest.mark.parametrize('v,slow',[(1,253),(5,253),(3,252)])
def test_invalid(v,slow):
    with pytest.raises(ValueError):Strategy('bad','horizon_consensus',v,slow).validate()

def test_immutable_date():
    assert daily_idea(date(2026,10,28))['family']=='horizon_consensus'
    assert latest_dated_idea(date(2026,10,27))['family']=='variance_ratio'
    with pytest.raises(TypeError):DAILY_IDEA_OVERRIDES['2026-10-28']=None
