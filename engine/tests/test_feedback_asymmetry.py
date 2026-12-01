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
S=Strategy('Feedback asymmetry','feedback_asymmetry',15,126)
def oracle(p,k,n):
 out=np.zeros(len(p))
 def corr(x,y):
  mx=sum(x)/len(x);my=sum(y)/len(y)
  xx=sum((v-mx)**2 for v in x);yy=sum((v-my)**2 for v in y)
  if xx<1e-28 or yy<1e-28:return None
  return sum((v-mx)*(w-my) for v,w in zip(x,y))/(xx*yy)**.5
 for t in range(n,len(p)):
  r=[p[j]/p[j-1]-1 for j in range(t-n+1,t+1)]
  f=corr(r[:-1],[v*v for v in r[1:]]);b=corr(r[1:],[v*v for v in r[:-1]])
  out[t]=f is not None and b is not None and f-b>k/100
 return out
@pytest.mark.parametrize('k,n',[(15,126),(1,30),(7,63)])
def test_oracle(k,n):
 p=np.exp(np.cumsum(np.random.default_rng(30).normal(0,.02,500)))
 np.testing.assert_array_equal(signal(Strategy('x','feedback_asymmetry',k,n),p),oracle(p,k,n))
def test_feedback_time_direction_and_sign():
 from midas.core import feedback_correlations
 r=np.random.default_rng(8).normal(0,.02,126)
 f,b=feedback_correlations(r)
 assert feedback_correlations(r[::-1])==pytest.approx((b,f))
 assert feedback_correlations(-r)==pytest.approx((-f,-b))
 assert feedback_correlations(r*2)==pytest.approx((f,b))
 assert feedback_correlations(np.zeros(126)) is None
 assert feedback_correlations(np.ones(126)*.01) is None
 assert not signal(S,np.ones(200)).any()
def test_strict_threshold(monkeypatch):
 import midas.core as c
 monkeypatch.setattr(c,'feedback_correlations',lambda r:(.15,0))
 p=np.arange(1,128,dtype=float)
 assert signal(S,p)[-1]==0
 monkeypatch.setattr(c,'feedback_correlations',lambda r:(np.nextafter(.15,1),0))
 assert signal(S,p)[-1]==1
 assert not signal(S,p)[:126].any()
 monkeypatch.setattr(c,'feedback_correlations',lambda r:None)
 assert signal(S,p)[-1]==0
@pytest.mark.parametrize('r',[[0]*29,[0]*29+[np.nan],[0]*29+[-1],[[0]*30]])
def test_invalid_feedback(r):
 from midas.core import feedback_correlations
 with pytest.raises(ValueError):feedback_correlations(r)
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
@pytest.mark.parametrize('k,n',[(0,126),(15,29),(10.0,126),(15,126.0),(True,126),(10,261),(126,126)])
def test_bad_parameters(k,n):
 with pytest.raises(ValueError):Strategy('x','feedback_asymmetry',k,n).validate()
@pytest.mark.parametrize('p',[[0,1],[1,np.nan],[1,np.inf],[[1,2],[3,4]]])
def test_bad_prices(p):
 with pytest.raises(ValueError):signal(S,p)
def test_registry_and_lineage():
 assert daily_idea(date(2026,12,1))['candidates'][0].family=='feedback_asymmetry'
 assert sum(x.family=='feedback_asymmetry' for x in all_candidates())==1
 d=json.loads((Path(__file__).parents[1]/'midas/provenance_records.json').read_text())
 assert d['variants']['feedback_asymmetry:15:126']==metadata(dict(key='feedback_asymmetry:15:126',family='feedback_asymmetry',fast=15,slow=126))
 m=metadata(dict(key='SPY:feedback_asymmetry:7:63',family='feedback_asymmetry',fast=7,slow=63),dict(parent='feedback_asymmetry:15:126',created_on='2026-11-30'))
 assert '64 closes' in m['entry_exit'] and 'exceeds 0.07' in m['entry_exit'] and m['parent']=='feedback_asymmetry:15:126'
