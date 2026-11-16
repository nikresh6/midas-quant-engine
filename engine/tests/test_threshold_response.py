"""Synthetic mechanics, not evidence of profitability."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy,signal,backtest,threshold_response_forecast
from midas.learning import walk_forward_optimize
from midas.research import daily_idea,all_candidates
from midas.provenance import metadata
S=Strategy('Threshold response','threshold_response',21,126)
def prices():
    rng=np.random.default_rng(16)
    return 100*np.cumprod(np.r_[1, rng.normal(.001,.02,800)+1])
def oracle(r,minimum):
    rows=np.array([(a,b) for a,b in zip(r[:-1],r[1:]) if (a<0)==(r[-1]<0)])
    if len(rows)<minimum:return 0.
    x,y=rows.T
    if r[-1]<min(x) or r[-1]>max(x) or np.sum((x-x.mean())**2)<=1e-24:return 0.
    beta=np.linalg.lstsq(np.column_stack([np.ones(len(x)),x]),y,rcond=None)[0]
    return float(np.array([1,r[-1]])@beta)
def test_complete_signal_independent_lstsq_oracle():
    p=prices();r=np.diff(p)/p[:-1];expected=np.zeros(len(p))
    for t in range(126,len(p)):
        value=oracle(r[t-126:t],21)
        assert threshold_response_forecast(r[t-126:t],21)==pytest.approx(value,abs=1e-14)
        expected[t]=value>.0016
    np.testing.assert_array_equal(signal(S,p),expected)
    assert 0<expected.sum()<len(expected)
def test_regime_conditioning_differs_from_pooled_fit():
    r=np.tile([-.03,.015,-.02,.02,-.01,.025],22)[:126]
    r[-1]=-.02
    selected=threshold_response_forecast(r,21)
    b=np.linalg.lstsq(np.column_stack([np.ones(125),r[:-1]]),r[1:],rcond=None)[0]
    assert selected>.0016
    assert abs(selected-np.array([1,r[-1]])@b)>1e-4
    assert selected==pytest.approx(oracle(r,21))
def test_latest_is_observed_response_not_unobserved_successor():
    r=np.random.default_rng(2).normal(0,.02,126);r[-1]=.001
    assert threshold_response_forecast(r,21)==pytest.approx(oracle(r,21))
    # A fabricated successor would change the fit, but cannot enter this API.
    assert threshold_response_forecast(r,21)!=pytest.approx(threshold_response_forecast(np.r_[r,.015],21))
def test_neutral_degenerate_insufficient_and_extrapolation():
    assert threshold_response_forecast(np.ones(126)*.01,21)==0
    r=np.linspace(.001,.02,126);r[-1]=-.001
    assert threshold_response_forecast(r,21)==0
    r[-1]=.2
    assert threshold_response_forecast(r,21)==0
    assert not signal(S,np.ones(300)*100).any()
def test_zero_belongs_to_nonnegative_regime():
    r=np.tile([-.02,0,.01,.02],32);r[-1]=0
    assert threshold_response_forecast(r,21)==pytest.approx(oracle(r,21))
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
@pytest.mark.parametrize('fast,slow',[(4,126),(70,126),(21.5,126),(21,126.5),(True,126)])
def test_invalid_params(fast,slow):
    with pytest.raises(ValueError):Strategy('x','threshold_response',fast,slow).validate()
@pytest.mark.parametrize('r',[[float('nan')]*126,[float('inf')]*126,[[.01]*126],[],[.01]*20,[-1]*126])
def test_invalid_data(r):
    with pytest.raises(ValueError):threshold_response_forecast(r,21)
def test_training_unchanged_by_future_holdout():
    p=prices();b=p.copy();i=int(.55*len(p));b[i:]*=np.linspace(1,3,len(p)-i)
    assert walk_forward_optimize([S],p)==walk_forward_optimize([S],b)
def test_registry_and_adaptive_lineage():
    assert daily_idea(date(2026,11,16))['candidates'][0].family=='threshold_response'
    assert sum(s.family=='threshold_response' for s in all_candidates())==1
    for f,s in [(21,126),(18,116),(24,136)]:
        m=metadata(dict(key=f'SPY:threshold_response:{f}:{s}',family='threshold_response',fast=f,slow=s),{'parent':'SPY:threshold_response:21:126','created_on':'2026-11-17'})
        assert m['variant_id']==f'threshold_response:{f}:{s}' and f'at least {f}' in m['entry_exit']
        assert m['parent']=='SPY:threshold_response:21:126' and m['source_type']=='original hypothesis'
