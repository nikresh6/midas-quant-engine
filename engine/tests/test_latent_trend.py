"""Synthetic mechanics and leakage tests, not evidence of trading profitability."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy,signal,backtest,latent_trend_estimate
from midas.learning import walk_forward_optimize
from midas.research import daily_idea,all_candidates
from midas.provenance import metadata
S=Strategy('Latent trend','latent_trend',21,126)
def prices():
    rng=np.random.default_rng(15)
    r=np.concatenate([rng.normal(m,.008,80) for m in [.006,-.004,.009,-.002]*3])
    return 100*np.exp(np.r_[0,np.cumsum(r)])
def oracle(y,fast):
    # Direct sequential state calculation with actual noise, no cached weights.
    r=max(np.var(np.diff(y),ddof=1),1e-12)
    a,b=float(y[0]),0.;p00,p01,p11=r,0.,r
    for observed in y[1:]:
        a+=b
        v00=p00+2*p01+p11;v01=p01+p11;v11=p11+r/fast**3
        k0=v00/(v00+r);k1=v01/(v00+r);innovation=observed-a
        a+=k0*innovation;b+=k1*innovation
        p00=v00-v00*k0;p01=v01-v00*k1;p11=v11-v01*k1
    return b,np.sqrt(p11)
def test_independent_scalar_filter_oracle():
    p=prices()
    for end in [127,250,500,800]:
        y=np.log(p[end-127:end]);np.testing.assert_allclose(latent_trend_estimate(y,21),oracle(y,21),atol=2e-14)
def test_translation_noise_scaling_and_flat():
    y=np.log(prices()[:127]);a=latent_trend_estimate(y,21)
    np.testing.assert_allclose(a,latent_trend_estimate(y+10,21),atol=1e-14)
    np.testing.assert_allclose(np.array(a)*2,latent_trend_estimate(y*2,21),atol=1e-14)
    assert not signal(S,np.ones(400)*100).any()
def test_positive_and_negative_straight_lines():
    assert signal(S,np.exp(np.arange(300)*.005))[-1]==1
    assert signal(S,np.exp(-np.arange(300)*.005))[-1]==0

def test_complete_signal_oracle():
    p=prices();expected=np.zeros(len(p))
    for t in range(126,len(p)):
        b,se=oracle(np.log(p[t-126:t+1]),21);expected[t]=b>.0016+1.645*se
    np.testing.assert_array_equal(signal(S,p),expected)
    assert 0<expected.sum()<len(expected)
def test_prefix_future_mutation_replay_scale():
    p=prices();a=signal(S,p);b=p.copy();b[400:]*=np.linspace(1,3,len(b)-400)
    np.testing.assert_array_equal(a[:400],signal(S,b)[:400])
    np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
    np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
    np.testing.assert_array_equal(a,signal(S,p*17))
    assert not a[:126].any()
def test_next_return_costs():
    p=prices();h=signal(S,p)[:-1]
    np.testing.assert_allclose(backtest(S,p),h*np.diff(p)/p[:-1]-.0008*abs(np.diff(np.r_[0,h])),atol=1e-14)
@pytest.mark.parametrize('fast,slow',[(1,126),(70,126),(21.5,126),(21,126.5),(True,126)])
def test_invalid_params(fast,slow):
    with pytest.raises(ValueError):Strategy('x','latent_trend',fast,slow).validate()
@pytest.mark.parametrize('y',[[float('nan')]*127,[float('inf')]*127,[[1]*127],[],[1]*20])
def test_invalid_data(y):
    with pytest.raises(ValueError):latent_trend_estimate(y,21)
def test_training_unchanged_by_future_holdout():
    p=prices();b=p.copy();i=int(.55*len(p));b[i:]*=np.linspace(1,3,len(p)-i)
    assert walk_forward_optimize([S],p)==walk_forward_optimize([S],b)
def test_registry_and_adaptive_lineage():
    assert daily_idea(date(2026,11,15))['candidates'][0].family=='latent_trend'
    assert sum(s.family=='latent_trend' for s in all_candidates())==1
    for f,s in [(21,126),(18,116),(24,136)]:
        m=metadata(dict(key=f'SPY:latent_trend:{f}:{s}',family='latent_trend',fast=f,slow=s),{'parent':'SPY:latent_trend:21:126','created_on':'2026-11-16'})
        assert m['variant_id']==f'latent_trend:{f}:{s}' and f'R/{f}^3' in m['entry_exit']
        assert m['parent']=='SPY:latent_trend:21:126' and m['source_type']=='original hypothesis'
