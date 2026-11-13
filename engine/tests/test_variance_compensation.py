"""Synthetic causality and regression checks, not evidence of ETF alpha."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy,signal,backtest,variance_return_forecast
from midas.research import daily_idea,all_candidates
from midas.learning import walk_forward_optimize
from midas.provenance import metadata
S=Strategy('Variance compensation','variance_compensation',21,126)
def prices():
    rng=np.random.default_rng(88)
    r=np.concatenate([rng.normal(m,sd,75) for m,sd in [(-.002,.003),(.009,.025)]*5])
    return 100*np.cumprod(1+np.r_[0,r])
def oracle(r,w):
    x=np.array([np.var(r[j-w:j],ddof=1) for j in range(w,len(r))])
    y=np.array(r[w:]);a,b=np.linalg.lstsq(np.column_stack([np.ones(len(x)),x]),y,rcond=None)[0]
    current=np.var(r[-w:],ddof=1)
    return b*x.std(),a+b*current,x.min()<=current<=x.max()
def test_independent_unstandardized_matrix_oracle():
    r=prices()[1:]/prices()[:-1]-1
    for end in [126,200,400,600]:
        actual=variance_return_forecast(r[end-126:end],21);expected=oracle(r[end-126:end],21)
        np.testing.assert_allclose(actual[:2],expected[:2],atol=1e-12)
        assert actual[2]==expected[2]
def test_flat_predictor_and_extrapolation():
    assert variance_return_forecast(np.zeros(126),21) is None
    r=np.random.default_rng(12).normal(0,.001,126);r[-1]=.5
    assert variance_return_forecast(r,21)[2] is False
    assert not signal(S,np.ones(300)*100).any()
def test_window_feature_excludes_its_outcome():
    r=np.random.default_rng(14).normal(.001,.01,126);r[-1]=.09
    actual=variance_return_forecast(r,21);expected=oracle(r,21)
    np.testing.assert_allclose(actual[:2],expected[:2],atol=1e-12)
    # Deliberately contaminated same-bar regression must differ.
    x=np.array([np.var(r[j-20:j+1],ddof=1) for j in range(21,len(r))])
    wrong=np.cov(x,r[21:],ddof=0)[0,1]/x.std()
    assert abs(actual[0]-wrong)>1e-5

def test_prefix_future_mutation_replay_scale_and_activity():
    p=prices();a=signal(S,p);assert 0<a.sum()<len(a);assert not a[:126].any()
    b=p.copy();b[400:]*=3
    np.testing.assert_array_equal(a[:400],signal(S,b)[:400])
    np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
    np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
    np.testing.assert_array_equal(a,signal(S,p*17))
def test_next_return_costs():
    p=prices();h=signal(S,p)[:-1]
    np.testing.assert_allclose(backtest(S,p),h*np.diff(p)/p[:-1]-.0008*abs(np.diff(np.r_[0,h])),atol=1e-14)
@pytest.mark.parametrize('fast,slow',[(1,126),(110,126),(21.5,126),(21,126.5),(True,126)])
def test_invalid_parameters(fast,slow):
    with pytest.raises(ValueError):Strategy('x','variance_compensation',fast,slow).validate()
@pytest.mark.parametrize('r',[[float('nan')]*126,[-1]*126,[[.1]*126],[]])
def test_invalid_returns(r):
    with pytest.raises(ValueError):variance_return_forecast(r,21)
def test_training_ignores_future_holdout():
    p=prices();b=p.copy();i=int(.55*len(p));b[i:]*=np.linspace(1,3,len(p)-i)
    assert walk_forward_optimize([S],p)==walk_forward_optimize([S],b)
def test_registry_and_lineage():
    assert daily_idea(date(2026,11,13))['candidates'][0].family=='variance_compensation'
    assert sum(x.family=='variance_compensation' for x in all_candidates())==1
    for f,s in [(21,126),(18,116),(24,136)]:
        m=metadata(dict(key=f'SPY:variance_compensation:{f}:{s}',family='variance_compensation',fast=f,slow=s),{'parent':'SPY:variance_compensation:21:126','created_on':'2026-11-14'})
        assert m['variant_id']==f'variance_compensation:{f}:{s}' and f'{f} preceding returns' in m['entry_exit']
        assert m['parent']=='SPY:variance_compensation:21:126'
        assert m['source_url']=='https://www.nber.org/papers/w10913'
