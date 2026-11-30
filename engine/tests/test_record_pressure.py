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
S=Strategy('Record pressure','record_pressure',10,126)
def oracle(p,k,n):
 out=np.zeros(len(p))
 for t in range(n,len(p)):
  w=list(p[t-n:t+1]);up=down=0
  for j in range(1,len(w)):
   up+=w[j]>max(w[:j]);down+=w[j]<min(w[:j])
  out[t]=up-down>=k
 return out
@pytest.mark.parametrize('k,n',[(10,126),(1,20),(7,63)])
def test_oracle(k,n):
 p=np.exp(np.cumsum(np.random.default_rng(30).normal(0,.02,500)))
 np.testing.assert_array_equal(signal(Strategy('x','record_pressure',k,n),p),oracle(p,k,n))
def test_threshold_ties_and_cash():
 for count,expected in [(9,0),(10,1),(11,1)]:
  p=np.r_[np.arange(100,101+count),np.full(126-count,100+count)]
  assert len(p)==127 and signal(S,p)[-1]==expected
  assert not signal(S,p)[:126].any()
 assert not signal(S,np.ones(200)).any()
 assert not signal(S,np.arange(300,100,-1)).any()
def test_not_bar_sign_count_or_latest_record():
 a=np.r_[100,np.arange(101,111),np.tile([109,110],58)]
 b=np.r_[100,np.linspace(109.1,110,10),np.tile([109,110],58)]
 # Same signs, endpoint and record counts despite different move sizes.
 np.testing.assert_array_equal(np.sign(np.diff(a)),np.sign(np.diff(b)))
 assert signal(S,a)[-1]==signal(S,b)[-1]==1
 c=a.copy();c[1]=110
 assert signal(S,c)[-1]==0
 assert a[-1]==max(a[:-1]) # No fresh record on final bar.
def test_same_bar_signs_different_record_frontiers():
 a=np.r_[100,np.column_stack((np.arange(101,111),np.full(10,100))).ravel(),np.full(106,100)]
 b=np.r_[100,np.column_stack((np.arange(110,100,-1),np.full(10,100))).ravel(),np.full(106,100)]
 np.testing.assert_array_equal(np.sign(np.diff(a)),np.sign(np.diff(b)))
 assert a[-1]==b[-1] and signal(S,a)[-1]==1 and signal(S,b)[-1]==0
def test_prefix_mutation_restart_scale():
 p=np.exp(np.cumsum(np.random.default_rng(3).normal(.001,.02,900)));a=signal(S,p)
 assert 0<a.sum()<len(a)
 q=p.copy();q[400:]*=np.linspace(1,4,500)
 np.testing.assert_array_equal(a[:400],signal(S,q)[:400])
 np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
 np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
 np.testing.assert_array_equal(a,signal(S,p*7))
def test_training_only_and_execution_shift():
 p=np.exp(np.cumsum(np.random.default_rng(3).normal(.001,.02,900)));q=p.copy();i=int(.55*len(p));q[i:]*=np.linspace(1,4,len(p)-i)
 assert walk_forward_optimize([S],p)==walk_forward_optimize([S],q)
 h=signal(S,p)[:-1]
 np.testing.assert_allclose(backtest(S,p),h*(p[1:]/p[:-1]-1)-.0008*abs(np.diff(np.r_[0,h])))
@pytest.mark.parametrize('k,n',[(0,126),(10,19),(10.0,126),(10,126.0),(True,126),(10,261),(126,126)])
def test_bad_parameters(k,n):
 with pytest.raises(ValueError):Strategy('x','record_pressure',k,n).validate()
@pytest.mark.parametrize('p',[[0,1],[1,np.nan],[1,np.inf],[[1,2],[3,4]]])
def test_bad_prices(p):
 with pytest.raises(ValueError):signal(S,p)
def test_registry_and_lineage():
 assert daily_idea(date(2026,11,30))['candidates'][0].family=='record_pressure'
 assert sum(x.family=='record_pressure' for x in all_candidates())==1
 d=json.loads((Path(__file__).parents[1]/'midas/provenance_records.json').read_text())
 assert d['variants']['record_pressure:10:126']==metadata(dict(key='record_pressure:10:126',family='record_pressure',fast=10,slow=126))
 m=metadata(dict(key='SPY:record_pressure:7:63',family='record_pressure',fast=7,slow=63),dict(parent='record_pressure:10:126',created_on='2026-11-30'))
 assert '64 closes' in m['entry_exit'] and 'at least 7' in m['entry_exit'] and m['parent']=='record_pressure:10:126'
