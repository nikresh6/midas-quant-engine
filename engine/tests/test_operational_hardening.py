"""Synthetic-only regression checks for operational reporting."""
import pytest
import numpy as np
from midas.ledger import reconcile
from midas.research_runtime import research_classification
from midas.benchmark import compare_holdout

def test_unattributed_activity_still_blocks_with_type():
    with pytest.raises(ValueError, match='type: FEE'):
        reconcile([],[],[{'id':'synthetic','activity_type':'FEE'}],[])

def test_classification_requires_forward_exposure_and_aligned_evidence():
    q={'effective_observations':100,'trades':20,'historical':{'sharpe':1},
       'benchmark':{'etf':{'annualized_excess_return':.1},'spy':{'annualized_excess_return':.1}}}
    row={'research_quality':q,'forward':{'observations':60,'active_sessions':0,'excess_total_return':.1,'sharpe':1}}
    assert research_classification(row)=='Developing'
    row['forward']['active_sessions']=20
    assert research_classification(row)=='Promising'
    q['status']='Retired'
    assert research_classification(row)=='Archived'

def test_benchmark_risk_metrics_match_window():
    p=100*np.exp(np.cumsum(.001+.003*np.sin(np.arange(100))))
    r=compare_holdout(np.zeros(99),p,p,50)
    e=r['etf']
    assert e['sharpe_difference']==pytest.approx(e['strategy_sharpe']-e['benchmark_sharpe'])
    assert e['sessions']==49
