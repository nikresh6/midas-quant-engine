"""Synthetic causality checks, not ETF alpha evidence."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy, signal, backtest, rank_superiority
from midas.research import daily_idea, all_candidates
from midas.learning import walk_forward_optimize
from midas.provenance import metadata
S=Strategy('Rank shift','rank_shift',21,126)
def prices():
    r=np.concatenate([np.random.default_rng(i).normal(m,.01,70) for i,m in enumerate([-.003,.006,-.004,.005]*3)])
    return 100*np.cumprod(1+np.r_[0,r])
def oracle(x,y):
    return sum(1 if a>b else .5 if a==b else 0 for a in x for b in y)/(len(x)*len(y))
def test_pair_oracle_ties_complement():
    for x,y in [([0,1,2],[1,1,3]),([0]*21,[0]*105),([2,3],[0,1]),([-1,-2],[0,1])]:
        assert rank_superiority(x,y)==pytest.approx(oracle(x,y))
        assert rank_superiority(x,y)+rank_superiority(y,x)==pytest.approx(1)
def test_same_means_opposite_rank_evidence():
    y=[0]*20;x=[-1,-1,-1,-1,4];z=[1,1,1,1,-4]
    assert np.mean(x)==np.mean(z)==np.mean(y)
    assert rank_superiority(x,y)==.2 and rank_superiority(z,y)==.8
    assert np.median(z)>0 and np.median(x)<0

def test_order_and_increasing_transform_invariance():
    x=np.array([-.2,0,.1,.3]);y=np.array([-.1,0,.2])
    assert rank_superiority(x,y)==rank_superiority(x[::-1],y[::-1])
    assert rank_superiority(x,y)==rank_superiority(np.exp(x),np.exp(y))
def test_signal_scalar_oracle_disjoint_windows():
    p=prices();a=signal(S,p);expected=np.zeros(len(p))
    for t in range(126,len(p)):
        r=[p[j]/p[j-1]-1 for j in range(t-125,t+1)]
        expected[t]=oracle(r[-21:],r[:-21])>.6 and np.median(r[-21:])>0
    np.testing.assert_array_equal(a,expected)
    assert 0<a.sum()<len(a)
def test_prefix_future_mutation_replay_scale():
    p=prices();a=signal(S,p);b=p.copy();b[400:]*=np.linspace(1,4,len(b)-400)
    np.testing.assert_array_equal(a[:400],signal(S,b)[:400])
    np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
    np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
    np.testing.assert_array_equal(a,signal(S,p*13))
    assert not a[:126].any()
def test_flat_negative_median_and_positive_shift():
    assert not signal(S,np.ones(400)*100).any()
    r=np.r_[np.full(105,-.02),np.full(21,-.001)]
    assert signal(S,100*np.cumprod(1+np.r_[0,r]))[-1]==0
    r[-21:]=.005
    assert signal(S,100*np.cumprod(1+np.r_[0,r]))[-1]==1
    assert rank_superiority([1,1,1,-1,-1],[0]*20)==.6

def test_next_bar_cost_accounting():
    p=prices();h=signal(S,p)[:-1]
    np.testing.assert_allclose(backtest(S,p),h*np.diff(p)/p[:-1]-.0008*abs(np.diff(np.r_[0,h])),atol=1e-14)
@pytest.mark.parametrize('fast,slow',[(4,126),(110,126),(21.5,126),(21,126.5),(True,126)])
def test_invalid_parameters(fast,slow):
    with pytest.raises(ValueError):Strategy('x','rank_shift',fast,slow).validate()
@pytest.mark.parametrize('x,y',[([], [1]),([1],[]),([float('nan')],[1]),([1],[float('inf')]),([[1]],[1])])
def test_invalid_samples(x,y):
    with pytest.raises(ValueError):rank_superiority(x,y)
def test_training_ignores_mutated_holdout():
    p=prices();b=p.copy();i=int(.55*len(p));b[i:]*=np.linspace(1,3,len(p)-i)
    assert walk_forward_optimize([S],p)==walk_forward_optimize([S],b)
def test_registry_and_parent_provenance():
    assert daily_idea(date(2026,11,14))['candidates'][0].family=='rank_shift'
    assert sum(s.family=='rank_shift' for s in all_candidates())==1
    for f,s in [(21,126),(18,116),(24,136)]:
        m=metadata(dict(key=f'SPY:rank_shift:{f}:{s}',family='rank_shift',fast=f,slow=s),{'parent':'SPY:rank_shift:21:126','created_on':'2026-11-15'})
        assert m['variant_id']==f'rank_shift:{f}:{s}'
        assert f'preceding {s-f} returns' in m['entry_exit']
        assert m['source_type']=='original hypothesis' and m['parent']=='SPY:rank_shift:21:126'
