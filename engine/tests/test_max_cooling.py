"""Synthetic mechanism checks, not investment-return evidence."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy, signal, backtest
from midas.research import daily_idea, all_candidates
from midas.provenance import metadata
from midas.learning import walk_forward_optimize
S=Strategy('MAX cooling','max_cooling',21,126)
def prices(r):return 100*np.cumprod(np.r_[1.,1+np.asarray(r)])
def oracle(p,fast,slow):
    out=np.zeros(len(p))
    for t in range(slow,len(p)):
        r=[p[j]/p[j-1]-1 for j in range(t-slow+1,t+1)]
        refs=[max(r[j:j+fast]) for j in range(slow-2*fast+1)]
        out[t]=0<max(r[-fast:])<np.median(refs)
    return out

def test_independent_reference_and_states():
    p=prices(np.random.default_rng(18).normal(.0003,.012,650));got=signal(S,p)
    np.testing.assert_array_equal(got,oracle(p,21,126))
    assert 0<got.sum()<len(got)
    assert not got[:126].any()

def test_reference_excludes_recent_block():
    s=Strategy('x','max_cooling',2,6)
    assert signal(s,prices([.08,.07,.06,.05,.02,.01]))[-1]==1
    assert signal(s,prices([.08,.07,.06,.05,.2,.01]))[-1]==0
    assert signal(s,prices([.08,.07,.06,.05,-.02,-.01]))[-1]==0
    assert signal(s,np.ones(10)*100).sum()==0

def test_future_prefix_replay_scale():
    p=prices(np.random.default_rng(8).normal(.0003,.014,700));got=signal(S,p)
    other=p.copy();other[400:]*=2
    np.testing.assert_array_equal(got[:400],signal(S,other)[:400])
    np.testing.assert_array_equal(got[:400],signal(S,p[:400]))
    np.testing.assert_array_equal(got[326:],signal(S,p[200:])[126:])
    np.testing.assert_array_equal(got,signal(S,p*17))

def test_next_return_costs():
    p=prices(np.random.default_rng(5).normal(0,.01,400));h=oracle(p,21,126)[:-1]
    np.testing.assert_allclose(backtest(S,p),h*np.diff(p)/p[:-1]-.0008*abs(np.diff(np.r_[0,h])),atol=1e-15)

@pytest.mark.parametrize('fast,slow',[(1,126),(21,40),(2.5,126),(21,126.5),(True,126)])
def test_bad_parameters(fast,slow):
    with pytest.raises(ValueError):Strategy('x','max_cooling',fast,slow).validate()

@pytest.mark.parametrize('p',[[100,0,101],[100,float('nan'),101],[[100,101],[102,103]]])
def test_invalid_prices(p):
    with pytest.raises(ValueError):signal(S,p)

def test_training_ignores_holdout():
    p=prices(np.random.default_rng(2).normal(.0005,.01,700));changed=p.copy()
    changed[int(len(p)*.55):]*=np.linspace(1,3,len(p)-int(len(p)*.55))
    assert walk_forward_optimize([S],p)==walk_forward_optimize([S],changed)

def test_registration_provenance():
    assert daily_idea(date(2026,11,8))['candidates'][0].family=='max_cooling'
    assert any(x.family=='max_cooling' for x in all_candidates())
    for f,s in [(21,126),(18,116),(24,136)]:
        m=metadata(dict(key=f'SPY:max_cooling:{f}:{s}',family='max_cooling',fast=f,slow=s))
        assert m['variant_id']==f'max_cooling:{f}:{s}'
        assert str(s-f) in m['entry_exit']
        assert m['source_type']=='preprint'
        assert all(m[k] for k in ['source_url','author','date_accessed','hypothesis','parameters','expected_failure_conditions'])
