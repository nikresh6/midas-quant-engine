"""Synthetic fixtures test causality and state transitions, not market returns."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy,signal,backtest
from midas.learning import walk_forward_optimize
from midas.research import daily_idea,latest_dated_idea,DAILY_IDEA_OVERRIDES

def candidate(h=3):return Strategy('CUSUM shift','cusum_shift',h,60)

def reference(p,h):
    out=np.zeros(len(p));up=down=state=0.
    for t in range(60,len(p)):
        r=[np.log(p[j]/p[j-1]) for j in range(t-59,t)]
        mean=sum(r)/len(r)
        sigma=(sum((x-mean)**2 for x in r)/(len(r)-1))**.5
        if sigma<=1e-12:up=down=state=0.
        else:
            z=max(-3.,min(3.,np.log(p[t]/p[t-1])/sigma))
            up=max(0.,up+z-.5);down=max(0.,down-z-.5)
            if up>h:state=1.;up=down=0.
            elif down>h:state=0.;up=down=0.
        out[t]=state
    return out

@pytest.mark.parametrize('h',[3,4,5])
def test_matches_scalar_reference_and_price_scaling(h):
    p=100*np.exp(np.cumsum(np.random.default_rng(26).normal(.0004,.012,700)))
    expected=reference(p,h)
    np.testing.assert_array_equal(signal(candidate(h),p),expected)
    np.testing.assert_array_equal(signal(candidate(h),p*100),expected)
    assert not expected[:60].any()
    assert set(expected).issubset({0.,1.})

def test_single_shock_cannot_enter_and_sustained_shift_can_exit():
    # Before t=60 the state is reset; clipped first contribution <=2.5 < h.
    shock=100*np.exp(np.cumsum(np.r_[np.tile([.01,-.01],30),.5]))
    assert signal(candidate(),shock)[-1]==0
    r=np.r_[np.tile([.01,-.01],30),.03,.03,.03,-.05,-.05,-.05]
    p=100*np.exp(np.cumsum(r));s=signal(candidate(),p)
    assert s[60]==0
    assert 1 in s[61:64]
    assert s[-1]==0

def test_degenerate_variance_resets_to_cash():
    prefix=100*np.exp(np.cumsum(np.r_[np.tile([.01,-.01],30),.03,.03,.03]))
    p=np.r_[prefix,np.full(100,prefix[-1])]
    s=signal(candidate(),p)
    assert s.max()==1
    assert np.all(s[-30:]==0)
    assert not signal(candidate(),np.full(200,100.)).any()

def test_prefix_and_training_choice_independent_of_future():
    p=100*np.exp(np.cumsum(np.random.default_rng(19).normal(.0005,.01,900)))
    cut=int(len(p)*.55);q=p.copy();q[cut:]*=np.exp(np.linspace(0,3,len(p)-cut))
    np.testing.assert_array_equal(signal(candidate(),p)[:cut],signal(candidate(),q)[:cut])
    np.testing.assert_array_equal(signal(candidate(),p[:cut]),signal(candidate(),p)[:cut])
    pool=[candidate(h) for h in (3,4,5)]
    assert walk_forward_optimize(pool,p)==walk_forward_optimize(pool,q)

def test_next_bar_accounting_and_cost_drag():
    p=100*np.exp(np.cumsum(np.random.default_rng(7).normal(.0005,.01,600)))
    held=signal(candidate(),p)[:-1]
    expected=held*(p[1:]/p[:-1]-1)-abs(np.diff(np.r_[0.,held]))*.0008
    np.testing.assert_allclose(backtest(candidate(),p),expected)
    assert np.prod(1+backtest(candidate(),p,32))<np.prod(1+backtest(candidate(),p,8))

@pytest.mark.parametrize('h,slow',[(2,60),(6,60),(3,30)])
def test_invalid_configuration(h,slow):
    with pytest.raises(ValueError):Strategy('bad','cusum_shift',h,slow).validate()

def test_immutable_date_and_old_registry():
    assert daily_idea(date(2026,10,26))['family']=='cusum_shift'
    assert latest_dated_idea(date(2026,10,25))['family']=='variance_ratio'
    with pytest.raises(TypeError):DAILY_IDEA_OVERRIDES['2026-10-26']=None
