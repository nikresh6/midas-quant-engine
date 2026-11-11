"""Synthetic causal and mathematical tests, not evidence of alpha."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy, signal, backtest, prospect_value
from midas.research import daily_idea, all_candidates
from midas.learning import walk_forward_optimize
from midas.provenance import metadata
S=Strategy('Prospect discount','prospect_discount',5,125)
def prices():
    rng=np.random.default_rng(44)
    return 100*np.cumprod(1+np.r_[0,np.concatenate([rng.normal(m,.012,100) for m in [-.003,.004,0,-.005,.006,0]])])
def oracle(r):
    def w(p,g):return p**g/(p**g+(1-p)**g)**(1/g)
    n=len(r);total=0
    # Group tied outcomes, computing tail probabilities directly without rank arrays.
    for x in set(r):
        if x<0:
            weight=w(sum(y<=x for y in r)/n,.69)-w(sum(y<x for y in r)/n,.69)
            total+=weight*-2.25*abs(x)**.88
        else:
            weight=w(sum(y>=x for y in r)/n,.61)-w(sum(y>x for y in r)/n,.61)
            total+=weight*x**.88
    return total/(sum(abs(x)**.88 for x in r)/n)

def test_independent_cdf_oracle_ties_and_permutation():
    r=[-.07,-.02,-.02,0,.01,.01,.03,.09]
    assert prospect_value(r)==pytest.approx(oracle(r),abs=1e-12)
    assert prospect_value(r[::-1])==pytest.approx(oracle(r),abs=1e-12)
    assert prospect_value(np.array(r)*2)==pytest.approx(oracle(r),abs=1e-12)
    assert prospect_value(r)!=pytest.approx(prospect_value(r,False))

def test_known_distributions():
    assert prospect_value([0,0])==0
    assert prospect_value([.02]*20)==pytest.approx(1)
    assert prospect_value([-.02]*20)==pytest.approx(-2.25)
    assert not signal(S,np.ones(300)*100).any()
    assert signal(S,100*.99**np.arange(300))[125:].all()
    assert not signal(S,100*1.01**np.arange(300)).any()

def test_block_endpoint_oracle_and_remainder():
    p=prices();s=Strategy('x','prospect_discount',8,125)
    a=signal(s,p)
    for t in [125,200,400,600]:
        ends=[p[t-j*8] for j in range(16)][::-1]
        r=[ends[j+1]/ends[j]-1 for j in range(15)]
        assert a[t]==(oracle(r)<-1)

def test_prefix_future_mutation_scale_replay():
    p=prices();a=signal(S,p);assert 0<a.sum()<len(a);assert not a[:125].any()
    b=p.copy();b[400:]*=3
    np.testing.assert_array_equal(a[:400],signal(S,b)[:400])
    np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
    np.testing.assert_array_equal(a[325:],signal(S,p[200:])[125:])
    np.testing.assert_array_equal(a,signal(S,p*17))

def test_next_return_and_costs():
    p=prices();h=signal(S,p)[:-1]
    np.testing.assert_allclose(backtest(S,p),h*np.diff(p)/p[:-1]-.0008*abs(np.diff(np.r_[0,h])),atol=1e-14)

@pytest.mark.parametrize('f,s',[(20,125),(2.5,125),(5,125.5),(True,125)])
def test_invalid_parameters(f,s):
    with pytest.raises(ValueError):Strategy('x','prospect_discount',f,s).validate()

@pytest.mark.parametrize('r',[[0,float('nan')],[-1,.1],[[.1,.2]],[]])
def test_invalid_returns(r):
    with pytest.raises(ValueError):prospect_value(r)

def test_training_ignores_future_holdout():
    p=prices();b=p.copy();i=int(.55*len(p));b[i:]*=np.linspace(1,4,len(p)-i)
    assert walk_forward_optimize([S],p)==walk_forward_optimize([S],b)

def test_registration_and_adaptive_provenance():
    assert daily_idea(date(2026,11,11))['candidates'][0]==Strategy('prospect_discount · 5/125','prospect_discount',5,125)
    assert sum(x.family=='prospect_discount' for x in all_candidates())==1
    for f,s in [(5,125),(2,115),(8,135)]:
        m=metadata(dict(key=f'SPY:prospect_discount:{f}:{s}',family='prospect_discount',fast=f,slow=s),{'parent':'SPY:prospect_discount:5:125','created_on':'2026-11-12'})
        assert m['variant_id']==f'prospect_discount:{f}:{s}'
        assert f'{s//f} nonoverlapping {f}-bar' in m['entry_exit']
        assert m['parent']=='SPY:prospect_discount:5:125'
        assert m['source_type']=='peer-reviewed paper'
