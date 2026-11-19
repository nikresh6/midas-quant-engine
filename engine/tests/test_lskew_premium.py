"""Synthetic mechanics and no-lookahead checks, not alpha evidence."""
from datetime import date
from itertools import combinations
import numpy as np
import pytest
from midas.core import Strategy,signal,backtest,sample_lskew
from midas.learning import walk_forward_optimize
from midas.research import daily_idea,all_candidates
from midas.provenance import metadata
S=Strategy('L-skew premium','lskew_premium',10,126)
def prices():
    rng=np.random.default_rng(19)
    r=np.r_[rng.normal(.001,.01,300),.002-rng.exponential(.008,300),rng.exponential(.008,300)-.002]
    return 100*np.cumprod(np.r_[1,1+r])
def oracle(x):
    pairs=[(max(p)-min(p))/2 for p in combinations(x,2)]
    triples=[(s[2]-2*s[1]+s[0])/3 for s in map(sorted,combinations(x,3))]
    return np.mean(triples)/np.mean(pairs)
@pytest.mark.parametrize('n',[3,4,8,12])
def test_independent_order_statistic_oracle(n):
    x=np.random.default_rng(n).normal(size=n)
    assert sample_lskew(x)==pytest.approx(oracle(x),abs=1e-12)
def test_shift_scale_permutation_and_reflection():
    x=np.array([-8,-2,-1,0,1,2,3.])
    v=sample_lskew(x)
    assert v<-.1
    for z in [x[::-1],x+1000,7*x]:assert sample_lskew(z)==pytest.approx(v)
    assert sample_lskew(-x)==pytest.approx(-v)
    assert sample_lskew(np.arange(11))==pytest.approx(0,abs=1e-14)
def test_constant_and_bounded():
    assert sample_lskew(np.ones(126)) is None
    assert not signal(S,np.ones(300)*100).any()
    for j in range(10):assert -1<=sample_lskew(np.random.default_rng(j).normal(size=126))<=1
def test_signal_window_and_strict_threshold(monkeypatch):
    import midas.core as core
    seen=[]
    def vote(r):seen.append(r.copy());return -.1
    monkeypatch.setattr(core,'sample_lskew',vote)
    p=prices();assert not signal(S,p).any()
    np.testing.assert_allclose(seen[0],p[1:127]/p[:126]-1)
    np.testing.assert_allclose(seen[-1],p[-126:]/p[-127:-1]-1)
    monkeypatch.setattr(core,'sample_lskew',lambda r:np.nextafter(-.1,-1))
    assert signal(S,p)[126:].all()
def test_prefix_mutation_replay_and_price_scale():
    p=prices();a=signal(S,p);b=p.copy();b[400:]*=np.linspace(1,3,len(b)-400)
    assert 0<a.sum()<len(a)
    np.testing.assert_array_equal(a[:400],signal(S,b)[:400])
    np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
    np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
    np.testing.assert_array_equal(a,signal(S,p*17));assert not a[:126].any()
def test_next_return_and_costs():
    p=prices();h=signal(S,p)[:-1]
    np.testing.assert_allclose(backtest(S,p),h*np.diff(p)/p[:-1]-.0008*abs(np.diff(np.r_[0,h])),atol=1e-14)
@pytest.mark.parametrize('fast,slow',[(0,126),(100,126),(10.5,126),(10,126.5),(True,126),(10,19)])
def test_invalid_parameters(fast,slow):
    with pytest.raises(ValueError):Strategy('x','lskew_premium',fast,slow).validate()
@pytest.mark.parametrize('x',[[np.nan]*4,[np.inf]*4,[[1,2,3]],[],[1,2]])
def test_invalid_data(x):
    with pytest.raises(ValueError):sample_lskew(x)
def test_training_unchanged_by_holdout():
    p=prices();b=p.copy();i=int(.55*len(p));b[i:]*=np.linspace(1,3,len(p)-i)
    assert walk_forward_optimize([S],p)==walk_forward_optimize([S],b)
def test_registry_and_lineage():
    assert daily_idea(date(2026,11,19))['candidates'][0].family=='lskew_premium'
    assert sum(s.family=='lskew_premium' for s in all_candidates())==1
    for f,s in [(10,126),(7,116),(13,136)]:
        m=metadata(dict(key=f'SPY:lskew_premium:{f}:{s}',family='lskew_premium',fast=f,slow=s),{'parent':'SPY:lskew_premium:10:126','created_on':'2026-11-20'})
        assert m['variant_id']==f'lskew_premium:{f}:{s}' and f'-{f}/100' in m['entry_exit']
        assert m['parent']=='SPY:lskew_premium:10:126' and m['source_type']=='original hypothesis'
