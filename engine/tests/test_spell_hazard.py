"""Mechanism and leakage checks on synthetic fixtures, not alpha evidence."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy,signal,backtest,spell_evidence
from midas.research import daily_idea,all_candidates
from midas.learning import walk_forward_optimize
from midas.provenance import metadata
S=Strategy('Spell hazard','spell_hazard',8,126)
def oracle(r,match=True):
    def age(j):
        k=j
        while k>=0 and r[k]<0:k-=1
        return -1 if k<0 else j-k
    d=age(len(r)-1)
    if d<=0:return d,0,0.,0.
    outcomes=[r[j+1] for j in range(len(r)-1) if (age(j)==d if match else age(j)>0)]
    n=len(outcomes)
    return (d,n,(sum(x>=0 for x in outcomes)+1)/(n+2),sum(outcomes)/n) if n else (d,0,0.,0.)
def prices():
    r=np.tile([.025,-.01,.03,-.02,.02,-.01],100)
    return 100*np.cumprod(1+np.r_[0,r])
def test_backward_scan_oracle():
    r=np.random.default_rng(71).choice([-.03,-.01,0,.02,.04],126)
    r[-2:]=[-.01,-.02]
    for match in [True,False]:np.testing.assert_allclose(spell_evidence(r,match),oracle(r,match),atol=1e-15)
def test_censoring_and_exact_age():
    r=[-.02,-.01,.03,-.01,-.02,.04,-.01,-.02]
    assert spell_evidence(r)==pytest.approx((2,1,2/3,.04))
    assert spell_evidence([-.02]*30)==(-1,0,0.,0.)
    assert spell_evidence([.01,-.02,-.03])==(2,0,0.,0.)
    # Final negative observation is not an ending event or a future label.
    assert spell_evidence([0,-.01,.03,-.01])==pytest.approx((1,1,2/3,.03))
def test_zero_ends_spell_but_is_not_profit():
    assert spell_evidence([0,-.01,0,-.01])==pytest.approx((1,1,2/3,0))
    assert not signal(S,100*np.cumprod(1+np.tile([0,-.01],200))).any()
def test_prefix_mutation_replay_scaling_and_activity():
    p=prices();a=signal(S,p);assert 0<a.sum()<len(a);assert not a[:126].any()
    b=p.copy();b[400:]*=3
    np.testing.assert_array_equal(a[:400],signal(S,b)[:400])
    np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
    np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
    np.testing.assert_array_equal(a,signal(S,p*13))
def test_signal_matches_oracle_and_minimum_count():
    p=prices();a=signal(S,p)
    for t in [126,150,220,500]:
        x=p[t-125:t+1]/p[t-126:t]-1;d,n,h,m=oracle(x)
        assert a[t]==(d>0 and n>=8 and h>.6 and m>.0016)
    assert not signal(Strategy('x','spell_hazard',125,126),p).any()
def test_next_bar_accounting():
    p=prices();h=signal(S,p)[:-1]
    np.testing.assert_allclose(backtest(S,p),h*np.diff(p)/p[:-1]-.0008*abs(np.diff(np.r_[0,h])),atol=1e-14)
@pytest.mark.parametrize('fast,slow',[(1,126),(8.5,126),(8,126.5),(True,126)])
def test_invalid_parameters(fast,slow):
    with pytest.raises(ValueError):Strategy('x','spell_hazard',fast,slow).validate()
@pytest.mark.parametrize('r',[[0,float('nan'),.1],[-1,.1,.2],[[.1,.2,.3]],[]])
def test_invalid_returns(r):
    with pytest.raises(ValueError):spell_evidence(r)
def test_training_invariant_to_future_holdout():
    p=prices();b=p.copy();i=int(.55*len(p));b[i:]*=np.linspace(1,3,len(p)-i)
    assert walk_forward_optimize([S],p)==walk_forward_optimize([S],b)
def test_registry_and_lineage():
    assert daily_idea(date(2026,11,12))['candidates'][0].family=='spell_hazard'
    assert sum(x.family=='spell_hazard' for x in all_candidates())==1
    for f,s in [(8,126),(5,116),(11,136)]:
        m=metadata(dict(key=f'SPY:spell_hazard:{f}:{s}',family='spell_hazard',fast=f,slow=s),{'parent':'SPY:spell_hazard:8:126','created_on':'2026-11-13'})
        assert m['variant_id']==f'spell_hazard:{f}:{s}' and f'at least {f}' in m['entry_exit']
        assert m['parent']=='SPY:spell_hazard:8:126'
        assert m['source_url']=='https://arxiv.org/abs/1610.00259'
