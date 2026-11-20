"""Synthetic mechanics and causality checks, not profitability evidence."""
from datetime import date
import math
import numpy as np
import pytest
from midas.core import Strategy,signal,backtest,volatility_instability
from midas.learning import walk_forward_optimize
from midas.research import daily_idea,all_candidates
from midas.provenance import metadata
S=Strategy('Volatility stability','vol_stability',21,126)
def prices():
    rng=np.random.default_rng(20)
    scale=np.r_[np.full(300,.01),np.linspace(.002,.06,300),np.full(300,.02)]
    return 100*np.cumprod(np.r_[1,1+.0005+rng.normal(size=900)*scale])
def oracle(r,k):
    v=[]
    for j in range(len(r)-k+1):
        w=r[j:j+k];m=sum(w)/k
        v.append(math.sqrt(sum((x-m)**2 for x in w)/(k-1)))
    m=sum(v)/len(v)
    return math.sqrt(sum((x-m)**2 for x in v)/len(v))/m
@pytest.mark.parametrize('k',[2,7,21])
def test_independent_scalar_oracle(k):
    r=np.random.default_rng(k).normal(0,.01,126)
    assert volatility_instability(r,k)==pytest.approx(oracle(r,k),abs=1e-14)
def test_scale_location_reflection_and_order():
    r=np.r_[np.tile([-.002,.002],31),np.tile([-.04,.04],32)]
    v=volatility_instability(r,21)
    for x in [7*r,-r,r+.1]:assert volatility_instability(x,21)==pytest.approx(v)
    shuffled=np.random.default_rng(2).permutation(r)
    assert np.var(r)==pytest.approx(np.var(shuffled))
    assert abs(v-volatility_instability(shuffled,21))>.1
    # Same overall risk can have very different temporal stability.
def test_constant_and_stable_oscillation():
    assert volatility_instability(np.ones(126)*.001,21) is None
    assert volatility_instability(np.tile([-.01,.01],63),21)==pytest.approx(0,abs=1e-14)
    assert not signal(S,np.ones(300)*100).any()
def test_strict_threshold_and_window(monkeypatch):
    import midas.core as core
    seen=[]
    def estimator(r,k):seen.append((r.copy(),k));return .25
    monkeypatch.setattr(core,'volatility_instability',estimator)
    p=prices();assert not signal(S,p).any()
    np.testing.assert_allclose(seen[0][0],p[1:127]/p[:126]-1);assert seen[0][1]==21
    np.testing.assert_allclose(seen[-1][0],p[-126:]/p[-127:-1]-1)
    monkeypatch.setattr(core,'volatility_instability',lambda r,k:np.nextafter(.25,0))
    assert signal(S,p)[126:].all()
def test_prefix_future_mutation_replay_scale():
    p=prices();a=signal(S,p);b=p.copy();b[400:]*=np.linspace(1,3,len(b)-400)
    assert 0<a.sum()<len(a)
    np.testing.assert_array_equal(a[:400],signal(S,b)[:400])
    np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
    np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
    np.testing.assert_array_equal(a,signal(S,p*17));assert not a[:126].any()
def test_next_return_and_costs():
    p=prices();h=signal(S,p)[:-1]
    np.testing.assert_allclose(backtest(S,p),h*np.diff(p)/p[:-1]-.0008*abs(np.diff(np.r_[0,h])),atol=1e-14)
@pytest.mark.parametrize('fast,slow',[(1,126),(107,126),(21.5,126),(21,126.5),(True,126)])
def test_invalid_parameters(fast,slow):
    with pytest.raises(ValueError):Strategy('x','vol_stability',fast,slow).validate()
@pytest.mark.parametrize('x',[[np.nan]*126,[np.inf]*126,[[1,2,3]],[],[.01]*40])
def test_invalid_data(x):
    with pytest.raises(ValueError):volatility_instability(x,21)
def test_training_unchanged_by_holdout():
    p=prices();b=p.copy();i=int(.55*len(p));b[i:]*=np.linspace(1,3,len(p)-i)
    assert walk_forward_optimize([S],p)==walk_forward_optimize([S],b)
def test_registry_and_lineage():
    assert daily_idea(date(2026,11,20))['candidates'][0].family=='vol_stability'
    assert sum(s.family=='vol_stability' for s in all_candidates())==1
    for f,s in [(21,126),(18,116),(24,136)]:
        m=metadata(dict(key=f'SPY:vol_stability:{f}:{s}',family='vol_stability',fast=f,slow=s),{'parent':'SPY:vol_stability:21:126','created_on':'2026-11-21'})
        assert m['variant_id']==f'vol_stability:{f}:{s}' and f'{f}-return' in m['entry_exit']
        assert m['parent']=='SPY:vol_stability:21:126' and m['source_type']=='original hypothesis'

@pytest.mark.parametrize('identity',['vol_stability:21:126','max_cooling:18:126'])
def test_durable_provenance_records_match_runtime(identity):
    import json
    from pathlib import Path
    data=json.loads((Path(__file__).parents[1]/'midas'/'provenance_records.json').read_text())
    saved=data['variants'][identity];family,fast,slow=identity.split(':')
    row=dict(key=identity,family=family,fast=int(fast),slow=int(slow))
    assert saved==metadata(row,saved['lineage'])
    assert saved['variant_id']==identity
