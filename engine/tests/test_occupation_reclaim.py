"""Synthetic arithmetic and causality checks, not market observations."""
from datetime import date
from pathlib import Path
import json
import numpy as np
import pytest
from midas.core import Strategy,signal,backtest
from midas.research import daily_idea,all_candidates
from midas.provenance import metadata
from midas.learning import walk_forward_optimize
S=Strategy('Occupation reclaim','occupation_reclaim',80,126)
def oracle(p,k,n):
 out=np.zeros(len(p))
 for t in range(n,len(p)):
  anchor=p[t-n];count=sum(p[j]<anchor for j in range(t-n+1,t))
  out[t]=p[t]>anchor and 100*count>=k*(n-1)
 return out
@pytest.mark.parametrize('k,n',[(80,126),(1,30),(7,63)])
def test_oracle(k,n):
 p=np.exp(np.cumsum(np.random.default_rng(30).normal(0,.02,500)))
 np.testing.assert_array_equal(signal(Strategy('x','occupation_reclaim',k,n),p),oracle(p,k,n))
@pytest.mark.parametrize('count,expected',[(99,0),(100,1),(101,1)])
def test_inclusive_occupation_threshold(count,expected):
 p=np.r_[100,np.full(count,99),np.full(125-count,100),101]
 assert len(p)==127 and signal(S,p)[-1]==expected
 assert not signal(S,p)[:126].any()
 p[-1]=100;assert signal(S,p)[-1]==0
 p[-1]=99;assert signal(S,p)[-1]==0
def test_occupation_not_extrema_or_endpoint():
 a=np.r_[100,np.full(100,99),np.full(25,100),101];b=a.copy();b[2:52]=100
 assert a[0]==b[0] and a[-1]==b[-1] and a.min()==b.min() and a.max()==b.max()
 assert np.flatnonzero(a==a.min())[-1]==np.flatnonzero(b==b.min())[-1]
 assert signal(S,a)[-1]==1 and signal(S,b)[-1]==0
 # Constant ties are not counted as underwater, and no fresh crossing is required.
 c=np.r_[100,np.full(100,99),np.full(25,101),101]
 assert signal(S,c)[-1]==1
 assert not signal(S,np.ones(200)).any()
def test_prefix_mutation_restart_scale():
 p=np.tile(np.r_[100.,np.full(100,99),np.full(25,100),101],7);a=signal(S,p)
 assert 0<a[:400].sum()<400
 q=p.copy();q[400:]*=np.linspace(1,4,len(q)-400)
 np.testing.assert_array_equal(a[:400],signal(S,q)[:400])
 np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
 np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
 np.testing.assert_array_equal(a,signal(S,p*7))
def test_training_only_and_execution_shift():
 p=np.tile(np.r_[100.,np.full(100,99),np.full(25,100),101],7);q=p.copy();i=int(.55*len(p));q[i:]*=np.linspace(1,4,len(p)-i)
 assert walk_forward_optimize([S],p)==walk_forward_optimize([S],q)
 h=signal(S,p)[:-1]
 np.testing.assert_allclose(backtest(S,p),h*(p[1:]/p[:-1]-1)-.0008*abs(np.diff(np.r_[0,h])))
@pytest.mark.parametrize('k,n',[(0,126),(80,29),(10.0,126),(80,126.0),(True,126),(10,261),(126,126)])
def test_bad_parameters(k,n):
 with pytest.raises(ValueError):Strategy('x','occupation_reclaim',k,n).validate()
@pytest.mark.parametrize('p',[[0,1],[1,np.nan],[1,np.inf],[[1,2],[3,4]]])
def test_bad_prices(p):
 with pytest.raises(ValueError):signal(S,p)
def test_registry_and_lineage():
 assert daily_idea(date(2026,12,2))['candidates'][0].family=='occupation_reclaim'
 assert sum(x.family=='occupation_reclaim' for x in all_candidates())==1
 d=json.loads((Path(__file__).parents[1]/'midas/provenance_records.json').read_text())
 assert d['variants']['occupation_reclaim:80:126']==metadata(dict(key='occupation_reclaim:80:126',family='occupation_reclaim',fast=80,slow=126))
 m=metadata(dict(key='SPY:occupation_reclaim:7:63',family='occupation_reclaim',fast=7,slow=63),dict(parent='occupation_reclaim:80:126',created_on='2026-11-30'))
 assert '64 closes' in m['entry_exit'] and 'at least 7%' in m['entry_exit'] and m['parent']=='occupation_reclaim:80:126'
