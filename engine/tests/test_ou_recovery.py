"""Synthetic causality/mechanism tests, not ETF performance evidence."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy, signal, backtest, ou_estimate
from midas.research import daily_idea, all_candidates
from midas.provenance import metadata
from midas.learning import walk_forward_optimize
S=Strategy('OU recovery','ou_recovery',21,126)
def path():
    rng=np.random.default_rng(42);x=np.zeros(700)
    for i in range(1,len(x)):x[i]=.85*x[i-1]+rng.normal(0,.015)
    return 100*np.exp(x)
def oracle(p):
    out=np.zeros(len(p))
    for t in range(126,len(p)):
        y=np.log(p[t-126:t]);design=np.column_stack([np.ones(125),y[:-1]])
        a,b=np.linalg.lstsq(design,y[1:],rcond=None)[0]
        if not 0<b<1:continue
        err=y[1:]-design@np.array([a,b]);v=np.mean(err**2)
        if v<=1e-16:continue
        mu=a/(1-b);sd=np.sqrt(v/(1-b*b));half=-np.log(2)/np.log(b)
        out[t]=1<=half<=21 and (np.log(p[t])-mu)/sd < -1 and (1-b)*(mu-np.log(p[t]))>.0016
    return out

def test_independent_regression_reference():
    p=path();actual=signal(S,p)
    np.testing.assert_array_equal(actual,oracle(p))
    assert 0<actual.sum()<len(actual)
    assert not actual[:126].any()

def test_fit_is_lagged_current_price_only_changes_deviation():
    p=path()[:127];fit=ou_estimate(p[:-1]);assert fit is not None
    mu,sd,half,phi=fit
    p[-1]=p[0]*np.exp(mu-4*sd)
    assert signal(S,p)[-1]==1
    p[-1]=p[0]*np.exp(mu+sd)
    assert signal(S,p)[-1]==0

def test_prefix_future_mutation_replay_scale():
    p=path();a=signal(S,p);b=p.copy();b[400:]*=2
    np.testing.assert_array_equal(a[:400],signal(S,b)[:400])
    np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
    np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
    np.testing.assert_array_equal(a,signal(S,p*17))

def test_flat_and_deterministic_trend_fail_closed():
    assert ou_estimate(np.ones(126)*100) is None
    assert ou_estimate(100*np.exp(np.arange(126)*.001)) is None
    assert not signal(S,np.ones(200)*100).any()

def test_next_return_cost_accounting():
    p=path();h=oracle(p)[:-1]
    np.testing.assert_allclose(backtest(S,p),h*np.diff(p)/p[:-1]-.0008*abs(np.diff(np.r_[0,h])),atol=1e-15)

@pytest.mark.parametrize('fast,slow',[(21,19),(2.5,126),(21,126.5),(True,126)])
def test_bad_parameters(fast,slow):
    with pytest.raises(ValueError):Strategy('x','ou_recovery',fast,slow).validate()

@pytest.mark.parametrize('p',[[100,0,101],[100,float('nan'),101],[[100,101],[102,103]]])
def test_invalid_prices(p):
    with pytest.raises(ValueError):signal(S,p)

def test_training_ignores_future():
    p=path();b=p.copy();b[int(len(p)*.55):]*=np.linspace(1,3,len(p)-int(len(p)*.55))
    assert walk_forward_optimize([S],p)==walk_forward_optimize([S],b)

def test_registration_and_adaptive_provenance():
    assert daily_idea(date(2026,11,9))['candidates'][0].family=='ou_recovery'
    assert any(x.family=='ou_recovery' for x in all_candidates())
    for f,s in [(21,126),(18,116),(24,136)]:
        row=dict(key=f'SPY:ou_recovery:{f}:{s}',family='ou_recovery',fast=f,slow=s)
        lineage=dict(created_on='2026-11-10',parent='SPY:ou_recovery:21:126')
        m=metadata(row,lineage)
        assert m['variant_id']==f'ou_recovery:{f}:{s}'
        assert f'1 and {f} bars' in m['entry_exit'] and f'{s} completed' in m['entry_exit']
        assert m['parent']==lineage['parent']
        assert m['source_url']=='https://arxiv.org/abs/1504.04682'
