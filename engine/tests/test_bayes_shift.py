"""Synthetic model and causal checks, not evidence of trading alpha."""
from datetime import date
from math import erf, sqrt
import numpy as np
import pytest
from midas.core import Strategy, signal, backtest, bayes_shift_posterior
from midas.research import daily_idea, all_candidates
from midas.learning import walk_forward_optimize
from midas.provenance import metadata
S=Strategy('Bayesian shift','bayes_shift',21,126)
def prices():
    rng=np.random.default_rng(42)
    r=np.concatenate([rng.normal(m,.005,80) for m in [-.006,.008,0,-.007,.009,0,.008,-.006]])
    return 100*np.exp(np.r_[0,np.cumsum(r)])
def density(r,m):
    n=len(r);cov=.0001*(np.eye(n)+np.ones((n,n))/m)
    return -.5*(n*np.log(2*np.pi)+np.linalg.slogdet(cov)[1]+r@np.linalg.solve(cov,r))
def oracle(r,m):
    n=len(r);splits=list(range(m,n-m+1));tails=[r]+[r[k:] for k in splits]
    logs=[density(r,m)]+[density(r[:k],m)+density(r[k:],m)-np.log(len(splits)) for k in splits]
    weights=np.exp(logs-np.max(logs));weights/=weights.sum()
    probs=[.5*(1+erf((x.sum()/(len(x)+m)-.0016)/sqrt(.0002/(len(x)+m)))) for x in tails]
    return weights[1:].sum(),weights@probs

def test_integrated_gaussian_covariance_oracle():
    r=np.r_[np.full(6,-.009),np.full(6,.012)]
    np.testing.assert_allclose(bayes_shift_posterior(r,3),oracle(r,3),atol=1e-12)
    a,b=bayes_shift_posterior(np.r_[np.full(63,-.006),np.full(63,.009)],21)
    assert a>.5 and b>.8

def test_flat_and_negative_regimes_do_not_buy():
    assert not signal(S,np.ones(300)*100).any()
    assert not signal(S,100*np.exp(-.004*np.arange(300))).any()

def test_prefix_mutation_replay_scale_and_activity():
    p=prices();a=signal(S,p);assert 0<a.sum()<len(a);assert not a[:126].any()
    b=p.copy();b[400:]*=2
    np.testing.assert_array_equal(a[:400],signal(S,b)[:400])
    np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
    np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
    np.testing.assert_array_equal(a,signal(S,p*17))

def test_next_bar_accounting():
    p=prices();h=signal(S,p)[:-1]
    np.testing.assert_allclose(backtest(S,p),h*np.diff(p)/p[:-1]-.0008*abs(np.diff(np.r_[0,h])),atol=1e-15)

@pytest.mark.parametrize('fast,slow',[(1,126),(21,40),(2.5,126),(21,126.5),(True,126)])
def test_bad_parameters(fast,slow):
    with pytest.raises(ValueError):Strategy('x','bayes_shift',fast,slow).validate()

@pytest.mark.parametrize('p',[[100,0,101],[100,float('nan'),101],[[100,101],[102,103]]])
def test_invalid_prices(p):
    with pytest.raises(ValueError):signal(S,p)

def test_training_invariant_to_holdout_mutation():
    p=prices();b=p.copy();i=int(len(p)*.55);b[i:]*=np.linspace(1,3,len(p)-i)
    assert walk_forward_optimize([S],p)==walk_forward_optimize([S],b)

def test_registration_and_lineage_provenance():
    assert daily_idea(date(2026,11,10))['candidates'][0].family=='bayes_shift'
    assert any(s.family=='bayes_shift' for s in all_candidates())
    for f,s in [(21,126),(18,116),(24,136)]:
        row=dict(key=f'SPY:bayes_shift:{f}:{s}',family='bayes_shift',fast=f,slow=s)
        lineage=dict(created_on='2026-11-11',parent='SPY:bayes_shift:21:126')
        m=metadata(row,lineage)
        assert m['variant_id']==f'bayes_shift:{f}:{s}'
        assert f'at least {f}' in m['entry_exit'] and f'last {s}' in m['entry_exit']
        assert m['parent']==lineage['parent']
        assert m['source_url']=='https://arxiv.org/abs/0710.3742'
