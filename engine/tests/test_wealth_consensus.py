"""Synthetic mechanics and leakage checks, not evidence of profitable trading."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy,signal,backtest,wealth_allocation_vote
from midas.learning import walk_forward_optimize
from midas.research import daily_idea,all_candidates
from midas.provenance import metadata
S=Strategy('Wealth consensus','wealth_consensus',11,126)
def prices():
    rng=np.random.default_rng(18)
    return 100*np.cumprod(np.r_[1,1+rng.normal(.003,.02,900)])
def test_independent_product_oracle_and_signal():
    p=prices();expected=np.zeros(len(p))
    for t in range(126,len(p)):
        r=p[t-125:t+1]/p[t-126:t]-1
        wealth=[np.prod([1+(j/10)*x for x in r]) for j in range(11)]
        vote=sum(j/10*v for j,v in enumerate(wealth))/sum(wealth)
        assert wealth_allocation_vote(r,11)==pytest.approx(vote,abs=1e-14)
        expected[t]=vote>.55
    assert 0<expected.sum()<len(expected)
    np.testing.assert_array_equal(signal(S,p),expected)
def test_flat_and_directional_paths():
    assert wealth_allocation_vote(np.zeros(126),11)==pytest.approx(.5)
    assert wealth_allocation_vote(np.full(126,.01),11)>.55
    assert wealth_allocation_vote(np.full(126,-.01),11)<.5
    assert not signal(S,np.ones(300)*100).any()
def test_permutation_invariance_and_path_information():
    r=np.array([.5,-.2,.01,-.02])
    assert wealth_allocation_vote(r,11)==pytest.approx(wealth_allocation_vote(r[::-1],11))
    assert abs(wealth_allocation_vote([.5,-.2],11)-wealth_allocation_vote([.2,0],11))>1e-5
    assert np.prod(1+np.array([.5,-.2]))==pytest.approx(1.2)
def test_log_wealth_stability():
    for r in [np.full(10000,10.),np.full(10000,-.99)]:
        v=wealth_allocation_vote(r,11);assert np.isfinite(v) and 0<=v<=1
def test_strict_threshold(monkeypatch):
    import midas.core as core
    monkeypatch.setattr(core,'wealth_allocation_vote',lambda r,n:.55)
    assert not signal(S,prices()).any()
    monkeypatch.setattr(core,'wealth_allocation_vote',lambda r,n:np.nextafter(.55,1))
    assert signal(S,prices())[126:].all()
def test_prefix_future_mutation_replay_scale():
    p=prices();a=signal(S,p);b=p.copy();b[400:]*=np.linspace(1,3,len(b)-400)
    np.testing.assert_array_equal(a[:400],signal(S,b)[:400])
    np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
    np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
    np.testing.assert_array_equal(a,signal(S,p*17))
    assert not a[:126].any()
def test_next_return_and_costs():
    p=prices();h=signal(S,p)[:-1]
    np.testing.assert_allclose(backtest(S,p),h*np.diff(p)/p[:-1]-.0008*abs(np.diff(np.r_[0,h])),atol=1e-14)
@pytest.mark.parametrize('fast,slow',[(2,126),(126,126),(11.5,126),(11,126.5),(True,126)])
def test_invalid_params(fast,slow):
    with pytest.raises(ValueError):Strategy('x','wealth_consensus',fast,slow).validate()
@pytest.mark.parametrize('r',[[float('nan')]*126,[float('inf')]*126,[[.01]*126],[],[.01],[-1]*126])
def test_invalid_data(r):
    with pytest.raises(ValueError):wealth_allocation_vote(r,11)
def test_training_unchanged_by_holdout():
    p=prices();b=p.copy();i=int(.55*len(p));b[i:]*=np.linspace(1,3,len(p)-i)
    assert walk_forward_optimize([S],p)==walk_forward_optimize([S],b)
def test_registry_and_lineage():
    assert daily_idea(date(2026,11,18))['candidates'][0].family=='wealth_consensus'
    assert sum(s.family=='wealth_consensus' for s in all_candidates())==1
    for f,s in [(11,126),(8,116),(14,136)]:
        m=metadata(dict(key=f'SPY:wealth_consensus:{f}:{s}',family='wealth_consensus',fast=f,slow=s),{'parent':'SPY:wealth_consensus:11:126','created_on':'2026-11-19'})
        assert m['variant_id']==f'wealth_consensus:{f}:{s}' and f'Create {f}' in m['entry_exit']
        assert m['parent']=='SPY:wealth_consensus:11:126' and m['source_type']=='original hypothesis'
