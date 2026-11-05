from datetime import date
import numpy as np
from midas.core import signal, backtest
from midas.research import daily_idea
from midas.provenance import metadata

S, = daily_idea(date(2026,11,5))['candidates']

def test_independent_scalar_reference_and_causality():
    p = 100*np.exp(np.r_[0,np.cumsum(np.random.default_rng(715).normal(0,.01,600))])
    r = np.r_[np.nan,p[1:]/p[:-1]-1]
    def order(j):
        a = r[j-2:j+1]
        return tuple(sorted(range(3),key=a.__getitem__)) if len(set(a))==3 else None
    expected = np.zeros(len(p))
    for t in range(129,len(p)):
        history = range(t-126,t)
        labels = [r[j+1]>0 for j in history if order(j)==order(t)]
        expected[t] = bool(order(t) and len(labels)>=12 and
            (sum(labels)+1)/(len(labels)+2)>max(.55,sum(r[j+1]>0 for j in history)/126+.10))
    assert 0 < sum(expected) < len(p)
    np.testing.assert_array_equal(signal(S,p),expected)
    for k in [129,130,245,410]:
        np.testing.assert_array_equal(signal(S,p[:k]),expected[:k])
    np.testing.assert_allclose(backtest(S,p,0),expected[:-1]*r[1:])
    assert not signal(S,np.ones(400)).any()

def test_variant_specific_source_and_lineage():
    row=dict(family=S.family,fast=S.fast,slow=S.slow,key='SPY:ordinal_lift:12:126')
    m=metadata(row)
    assert m['variant_id']=='ordinal_lift:12:126' and m['date_accessed']=='2026-11-05'
    assert metadata(dict(row,fast=15),dict(created_on='2026-11-06',parent=row['key']))['parent']==row['key']
