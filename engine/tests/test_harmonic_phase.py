"""Synthetic mechanism checks, not financial-performance evidence."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy, harmonic_projection, signal, backtest
from midas.research import daily_idea, all_candidates
from midas.learning import walk_forward_optimize
from midas.provenance import metadata

S=Strategy('Fixed harmonic phase','harmonic_phase',20,120)

def test_exact_sinusoid_with_trend_matches_analytic_forecast():
    x=np.arange(120); y=.0003*x+.02*np.sin(2*np.pi*x/20+.7)
    fit,gain=harmonic_projection(100*np.exp(y),20)
    expected=.0003+.02*(np.sin(2*np.pi*120/20+.7)-np.sin(2*np.pi*119/20+.7))
    assert fit==pytest.approx(1)
    assert gain==pytest.approx(expected,abs=1e-12)

def test_independent_least_squares_reference_and_both_states():
    x=np.arange(500);p=100*np.exp(.0002*x+.025*np.sin(2*np.pi*x/20))
    actual=signal(S,p)
    assert 0<actual.sum()<len(actual)
    for t in [119,126,151,288,499]:
        y=np.log(p[t-119:t+1]);z=np.arange(120)
        baseline=np.column_stack([np.ones(120),z])
        design=np.column_stack([baseline,np.sin(2*np.pi*z/20),np.cos(2*np.pi*z/20)])
        beta=np.linalg.lstsq(design,y,rcond=None)[0]
        b=np.linalg.lstsq(baseline,y,rcond=None)[0]
        fit=1-np.sum((y-design@beta)**2)/np.sum((y-baseline@b)**2)
        gain=beta[1]+beta[2]*(np.sin(12*np.pi)-np.sin(2*np.pi*119/20))+beta[3]*(np.cos(12*np.pi)-np.cos(2*np.pi*119/20))
        assert actual[t]==float(fit>=.35 and gain>.0016)
    assert not actual[:119].any()
    for cut in [120,241,470]:
        np.testing.assert_array_equal(signal(S,p[:cut]),actual[:cut])
        altered=p.copy();altered[cut:]*=2
        np.testing.assert_array_equal(signal(S,altered)[:cut],actual[:cut])
    np.testing.assert_array_equal(signal(S,p[100:])[119:],actual[219:])
    np.testing.assert_array_equal(signal(S,p*10),actual)
    np.testing.assert_allclose(backtest(S,p,8),actual[:-1]*(p[1:]/p[:-1]-1)-.0008*abs(np.diff(np.r_[0,actual[:-1]])))

def test_flat_and_pure_exponential_trend_have_no_cycle_evidence():
    for p in [np.ones(400)*100,100*np.exp(.002*np.arange(400))]:
        assert not signal(S,p).any()

@pytest.mark.parametrize('fast,slow',[(2,120),(20,59),(20.5,120),(True,120),(20,120.5)])
def test_invalid_parameter_shape(fast,slow):
    with pytest.raises(ValueError):
        signal(Strategy('bad','harmonic_phase',fast,slow),np.ones(400))

@pytest.mark.parametrize('p',[[1]*59,[1]*119+[np.nan],[1]*119+[0],[[1]*120]])
def test_invalid_projection_inputs(p):
    with pytest.raises(ValueError):harmonic_projection(p,20)

def test_holdout_cannot_change_training_selection():
    p=100*np.exp(np.cumsum(np.random.default_rng(7).normal(.001,.01,900)))
    a=walk_forward_optimize([S],p)
    p[495:]*=np.linspace(1,4,405)
    assert a==walk_forward_optimize([S],p)

def test_immutable_date_registration_and_provenance():
    assert daily_idea(date(2026,11,7))['family']=='harmonic_phase'
    assert daily_idea(date(2026,11,6))['family']=='extrema_recency'
    assert sum(s.family==S.family for s in all_candidates())==1
    row=dict(key='SPY:harmonic_phase:20:120',family=S.family,fast=20,slow=120)
    m=metadata(row)
    assert m['variant_id']=='harmonic_phase:20:120'
    assert m['source_type']=='original hypothesis'
    assert m['date_accessed']=='2026-11-07'
