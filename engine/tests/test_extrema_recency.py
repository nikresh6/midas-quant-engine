"""Synthetic mechanics, not evidence of profitable trading."""
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy, extrema_ages, signal, backtest
from midas.research import daily_idea, all_candidates
from midas.provenance import metadata
from midas.learning import walk_forward_optimize

S = Strategy('Closing extrema recency','extrema_recency',5,25)

def test_recent_ties_and_flat_window():
    assert extrema_ages([2,4,1,4,3,1,2]) == (3,1)
    assert extrema_ages([3,3,3]) == (0,0)
    assert not signal(S,[100]*100).any()

@pytest.mark.parametrize('p', [[1,2],[0,1,2],[1,np.nan,2],[1,np.inf,2],[[1,2,3]]])
def test_invalid_helper_inputs(p):
    with pytest.raises(ValueError):
        extrema_ages(p)

def test_exact_age_thresholds_and_not_a_breakout():
    s=Strategy('small','extrema_recency',2,4)
    assert signal(s,[1,2,5,3,4])[-1] == 1  # high 2 old, low 4 old, gap exactly 2
    assert signal(s,[2,1,5,3,4])[-1] == 0  # same fresh high but gap only 1
    assert signal(s,[1,5,2,3,4])[-1] == 0  # high too old
    assert not signal(s,[1,2,5,3,4])[:4].any()

def test_scalar_oracle_prefix_future_mutation_and_bounded_replay():
    p=100*np.exp(np.cumsum(np.random.default_rng(116).normal(.001,.02,600)))
    expected=[]
    for t in range(len(p)):
        if t<25:
            expected.append(0); continue
        w=list(p[t-25:t+1])
        hi=max(i for i,v in enumerate(w) if v==max(w))
        lo=max(i for i,v in enumerate(w) if v==min(w))
        expected.append(int(25-hi<=5 and hi-lo>=12.5))
    actual=signal(S,p)
    np.testing.assert_array_equal(actual,expected)
    assert 0<actual.sum()<len(actual)
    for cut in [26,100,500]:
        np.testing.assert_array_equal(signal(S,p[:cut]),actual[:cut])
        changed=p.copy(); changed[cut:]*=3
        np.testing.assert_array_equal(signal(S,changed)[:cut],actual[:cut])
    for start in [100,250]:
        np.testing.assert_array_equal(signal(S,p[start:])[25:],actual[start+25:])
    np.testing.assert_array_equal(signal(S,p**2),actual)

def test_costs_shift_once_and_round_trip():
    p=100*np.exp(np.cumsum(np.random.default_rng(9).normal(0,.01,500)))
    h=signal(S,p)[:-1]
    expected=h*(p[1:]/p[:-1]-1)-abs(np.diff(np.r_[0,h]))*.0008
    np.testing.assert_allclose(backtest(S,p),expected)

def test_holdout_cannot_change_training_selection():
    p=100*np.exp(np.cumsum(np.random.default_rng(18).normal(.0004,.01,1000)))
    first=walk_forward_optimize([S],p)
    changed=p.copy();changed[550:]*=np.linspace(1,3,450)
    second=walk_forward_optimize([S],changed)
    assert first==second

def test_registration_and_provenance_are_specific():
    assert daily_idea(date(2026,11,6))['candidates'][0].family==S.family
    assert daily_idea(date(2026,11,5))['family']=='ordinal_lift'
    assert sum(s.family==S.family for s in all_candidates())==1
    row=dict(key='SPY:extrema_recency:5:25',family=S.family,fast=5,slow=25)
    p=metadata(row)
    assert p['variant_id']=='extrema_recency:5:25'
    assert p['source_type']=='original hypothesis'
    assert p['source_access'].endswith('not accessed')
    child=metadata(dict(row,fast=8),dict(created_on='2026-11-07',parent=row['key']))
    assert child['variant_id']=='extrema_recency:8:25' and child['parent']==row['key']

@pytest.mark.parametrize('fast,slow', [(1.5,25),(True,25),(5,25.5)])
def test_noninteger_parameters_rejected(fast,slow):
    with pytest.raises(ValueError):
        signal(Strategy('bad','extrema_recency',fast,slow),[100]*100)
