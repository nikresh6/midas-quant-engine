"""Synthetic fixtures establish mechanics, never investment performance."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy, signal, backtest
from midas.learning import walk_forward_optimize
from midas.research import daily_idea, DAILY_IDEA_OVERRIDES

def strategy(h=21):
    return Strategy('acceleration','acceleration',h,2*h+1)

def blocks(old,new,h=21):
    return np.r_[np.geomspace(100,100*(1+old),h+1),
                 np.geomspace(100*(1+old),100*(1+old)*(1+new),h+1)[1:]]

@pytest.mark.parametrize('old,new,expected',[(.1,.2,1),(.2,.1,0),(-.1,.1,1),(-.2,-.1,0),(.1,.1,0),(0,0,0)])
def test_adjacent_block_arithmetic(old,new,expected):
    p=blocks(old,new)
    out=signal(strategy(),p)
    assert not out[:-1].any()
    assert out[-1]==expected

@pytest.mark.parametrize('h',[21,42,63])
def test_causality_scale_and_finite_replay(h):
    p=100*np.exp(np.cumsum(np.random.default_rng(30).normal(0,.02,500)))
    s=strategy(h);out=signal(s,p)
    for end in (200,350,500):
        assert signal(s,p[:end])[-1]==out[end-1]
        assert signal(s,p[end-s.slow:end])[-1]==out[end-1]
    np.testing.assert_array_equal(out,signal(s,p*10))
    assert set(out)<= {0.,1.}

def test_same_total_return_different_acceleration():
    # Same endpoint return, reversed path. Ordinary total momentum cannot distinguish.
    a,b=blocks(.02,.1),blocks(.1,.02)
    assert a[-1]==pytest.approx(b[-1])
    assert signal(strategy(),a)[-1]==1
    assert signal(strategy(),b)[-1]==0

def test_shift_and_entry_cost():
    p=np.r_[blocks(-.1,.1),108.9,np.full(100,108.9)]
    r=backtest(strategy(),p)
    assert r[41]==0
    assert r[42]==pytest.approx(.1-.0008)

def test_training_selection_ignores_holdout():
    p=100*np.exp(.0001*np.arange(900)+.08*np.sin(np.arange(900)/20))
    pool=daily_idea(date(2026,10,30))['candidates']
    a=walk_forward_optimize(pool,p)
    q=p.copy();q[495:]*=np.linspace(.1,4,405)
    b=walk_forward_optimize(pool,q)
    assert a['selected']==b['selected']
    assert a['score']==b['score']

def test_registry_and_parameter_validation():
    assert daily_idea(date(2026,10,16))['family']=='variance_ratio'
    with pytest.raises(TypeError):
        DAILY_IDEA_OVERRIDES['2026-10-30']=None
    for h,slow in [(20,41),(21,42),(42,86),(63,126)]:
        with pytest.raises(ValueError):
            signal(Strategy('bad','acceleration',h,slow),np.full(400,100.))
