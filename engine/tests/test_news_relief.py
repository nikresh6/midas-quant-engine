"""Synthetic signal mechanics and leakage checks, not alpha evidence."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy,signal,backtest,news_impact_forecast
from midas.learning import walk_forward_optimize
from midas.research import daily_idea,all_candidates
from midas.provenance import metadata
S=Strategy('News relief','news_relief',21,126)
def prices():
    rng=np.random.default_rng(17);r=[.001]
    for _ in range(900):
        last=r[-1];sigma=np.sqrt(.00002+(.8 if last<0 else .05)*last*last)
        r.append(.001+rng.normal()*sigma)
    return 100*np.cumprod(np.r_[1,1+np.array(r)])
def oracle(r,minimum):
    x=r[:-1];y=r[1:]**2;neg=x<0
    if neg.sum()<minimum or (~neg).sum()<minimum:return None
    scale=np.mean(x*x)
    if scale<=1e-24:return None
    A=np.array([[1,v*v if v<0 else 0,v*v if v>=0 else 0] for v in x])
    if np.linalg.matrix_rank(A)!=3:return None
    side=x[neg if r[-1]<0 else ~neg]
    if abs(r[-1])>max(abs(side)):return None
    b=np.linalg.solve(A.T@A,A.T@y)
    pred=b[0]+b[1 if r[-1]<0 else 2]*r[-1]**2
    return pred,y.mean(),(b[0]/scale,b[1],b[2])
def test_independent_normal_equations_and_complete_signal():
    p=prices();r=p[1:]/p[:-1]-1;expected=np.zeros(len(p));valid=0
    for t in range(126,len(p)):
        w=r[t-126:t];o=oracle(w,21);actual=news_impact_forecast(w,21)
        if o is None:assert actual is None;continue
        valid+=1;np.testing.assert_allclose(actual[:2],o[:2],atol=1e-14)
        np.testing.assert_allclose(actual[2],o[2],atol=1e-10)
        f,b,c=o;expected[t]=w.mean()>0 and c[0]>=0 and c[1]>c[2]>=0 and 0<f<.8*b
    assert valid>100 and 0<expected.sum()<len(expected)
    np.testing.assert_array_equal(signal(S,p),expected)
def test_sign_reversal_swaps_risk_coefficients():
    r=np.diff(prices()[:127])/prices()[:126];a=news_impact_forecast(r,21);b=news_impact_forecast(-r,21)
    assert a is not None and b is not None
    np.testing.assert_allclose(a[:2],b[:2],atol=1e-14)
    np.testing.assert_allclose(a[2],np.array(b[2])[[0,2,1]],atol=1e-12)
def test_completed_pair_order_matters():
    r=np.diff(prices()[:127])/prices()[:126]
    a=news_impact_forecast(r,21);b=news_impact_forecast(r[::-1],21)
    assert a is not None and b is not None
    assert abs(a[0]-b[0])>1e-8
    assert a[0]==pytest.approx(oracle(r,21)[0])
def test_sparse_constant_and_extrapolation():
    assert news_impact_forecast(np.ones(126)*.01,21) is None
    assert news_impact_forecast(np.tile([-.01,.01],63),21) is None
    r=np.diff(prices()[:127])/prices()[:126];r[-1]=.2
    assert news_impact_forecast(r,21) is None
    assert not signal(S,np.ones(300)*100).any()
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
@pytest.mark.parametrize('fast,slow',[(4,126),(63,126),(21.5,126),(21,126.5),(True,126)])
def test_invalid_params(fast,slow):
    with pytest.raises(ValueError):Strategy('x','news_relief',fast,slow).validate()
@pytest.mark.parametrize('r',[[float('nan')]*126,[float('inf')]*126,[[.01]*126],[],[.01]*20,[-1]*126])
def test_invalid_data(r):
    with pytest.raises(ValueError):news_impact_forecast(r,21)
def test_training_unchanged_by_future_holdout():
    p=prices();b=p.copy();i=int(.55*len(p));b[i:]*=np.linspace(1,3,len(p)-i)
    assert walk_forward_optimize([S],p)==walk_forward_optimize([S],b)
def test_registry_and_lineage():
    assert daily_idea(date(2026,11,17))['candidates'][0].family=='news_relief'
    assert sum(s.family=='news_relief' for s in all_candidates())==1
    for f,s in [(21,126),(18,116),(24,136)]:
        m=metadata(dict(key=f'SPY:news_relief:{f}:{s}',family='news_relief',fast=f,slow=s),{'parent':'SPY:news_relief:21:126','created_on':'2026-11-18'})
        assert m['variant_id']==f'news_relief:{f}:{s}' and f'at least {f}' in m['entry_exit']
        assert m['parent']=='SPY:news_relief:21:126' and m['source_type']=='original hypothesis'
