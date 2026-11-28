"""Synthetic causality/arithmetic checks, not market performance evidence."""
from collections import Counter
from datetime import date
from pathlib import Path
import json, math
import numpy as np
import pytest
from midas.core import Strategy, signal, backtest, permutation_entropy4
from midas.research import daily_idea, all_candidates
from midas.provenance import metadata
from midas.learning import walk_forward_optimize
S=Strategy('Permutation order','permutation_order',90,126)
def price(r):return 100*np.exp(np.r_[0,np.cumsum(r)])
def entropy_oracle(r):
 c=Counter()
 for i in range(len(r)-3):
  w=list(r[i:i+4]); ordered=sorted(w)
  if min(ordered[j+1]-ordered[j] for j in range(3))<=1e-12:continue
  c[tuple(sorted(range(4),key=lambda j:w[j]))]+=1
 n=sum(c.values())
 return None if n<96 else -sum(v/n*math.log(v/n) for v in c.values())/math.log(24)
def oracle(p,fast,slow):
 out=np.zeros(len(p))
 for t in range(slow,len(p)):
  r=[math.log(p[j])-math.log(p[j-1]) for j in range(t-slow+1,t+1)]
  h=entropy_oracle(r)
  out[t]=h is not None and h<fast/100 and p[t]>p[t-slow]
 return out
@pytest.mark.parametrize('fast,slow',[(90,126),(95,180),(80,100)])
def test_scalar_oracle(fast,slow):
 r=np.r_[np.random.default_rng(28).normal(.0005,.01,200),np.tile([.001,.003,-.002,.004],70)]
 p=price(r);a=Strategy('x','permutation_order',fast,slow)
 np.testing.assert_array_equal(signal(a,p),oracle(p,fast,slow))
def test_entropy_order_and_noise():
 assert permutation_entropy4(np.linspace(-.02,.02,126))==0
 r=np.random.default_rng(8).normal(size=500)
 assert permutation_entropy4(r)>.95
 assert permutation_entropy4(r)==pytest.approx(entropy_oracle(r))
 assert permutation_entropy4(r[::-1])==pytest.approx(permutation_entropy4(r))
 assert permutation_entropy4(np.exp(r))==pytest.approx(permutation_entropy4(r))
def test_ties_and_minimum():
 assert permutation_entropy4(np.arange(98)) is None
 assert permutation_entropy4(np.arange(99))==0
 assert permutation_entropy4(np.zeros(126)) is None
 assert permutation_entropy4(np.arange(126)*1e-13) is None
 assert permutation_entropy4(np.r_[np.arange(99),98])==0
 assert permutation_entropy4(np.r_[np.arange(98),97]) is None
def test_ordered_positive_negative_flat():
 p=price(np.tile([.001,.003,-.002,.004],50))
 assert signal(S,p)[126:].all()
 assert not signal(S,p)[:126].any()
 assert not signal(S,price(np.tile([-.001,-.003,.002,-.004],50))).any()
 assert not signal(S,np.ones(200)*100).any()
def test_strict_threshold_and_endpoint(monkeypatch):
 import midas.core as c
 p=price(np.linspace(.001,.01,160))
 monkeypatch.setattr(c,'permutation_entropy4',lambda r:.90)
 assert not signal(S,p).any()
 monkeypatch.setattr(c,'permutation_entropy4',lambda r:np.nextafter(.90,0))
 assert signal(S,p)[126:].all()
 q=np.ones(127)*100;q[1:-1]=101
 assert not signal(S,q)[-1]
def test_prefix_future_restart_scale():
 r=np.r_[np.random.default_rng(8).normal(0,.01,300),np.tile([.001,.003,-.002,.004],100)]
 p=price(r);a=signal(S,p);q=p.copy();q[410:]*=np.linspace(1,2,len(q)-410)
 assert 0<a.sum()<len(a)
 np.testing.assert_array_equal(a[:410],signal(S,q)[:410])
 np.testing.assert_array_equal(a[:410],signal(S,p[:410]))
 np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
 np.testing.assert_array_equal(a,signal(S,p*7))
def test_training_only_and_execution():
 p=price(np.tile([.001,.003,-.002,.004],225));q=p.copy();i=int(.55*len(p));q[i:]*=np.linspace(1,3,len(p)-i)
 assert walk_forward_optimize([S],p)==walk_forward_optimize([S],q)
 h=signal(S,p)[:-1]
 np.testing.assert_allclose(backtest(S,p),h*(p[1:]/p[:-1]-1)-.0008*abs(np.diff(np.r_[0,h])))
@pytest.mark.parametrize('fast,slow',[(0,126),(100,126),(90,98),(90.0,126),(90,126.0),(True,126),(90,261)])
def test_invalid_parameters(fast,slow):
 with pytest.raises(ValueError):Strategy('x','permutation_order',fast,slow).validate()
@pytest.mark.parametrize('p',[[0,1],[1,np.nan],[1,np.inf],[[1,2],[3,4]]])
def test_invalid_prices(p):
 with pytest.raises(ValueError):signal(S,p)
def test_registry_metadata():
 assert daily_idea(date(2026,11,28))['candidates']==[Strategy('permutation_order · 90/126','permutation_order',90,126)]
 assert sum(s.family=='permutation_order' for s in all_candidates())==1
 d=json.loads((Path(__file__).parents[1]/'midas/provenance_records.json').read_text())
 assert d['variants']['permutation_order:90:126']==metadata(dict(key='permutation_order:90:126',family='permutation_order',fast=90,slow=126))
 m=metadata(dict(key='SPY:permutation_order:87:120',family='permutation_order',fast=87,slow=120),dict(parent='permutation_order:90:126',created_on='2026-11-29'))
 assert '87/100' in m['entry_exit'] and '120 log returns' in m['entry_exit'] and m['parent']=='permutation_order:90:126'
def test_order_matters_with_same_returns_and_endpoint():
 r=np.sort(np.random.default_rng(28).normal(.001,.003,126))
 shuffled=np.random.default_rng(8).permutation(r)
 assert permutation_entropy4(r)==0 and permutation_entropy4(shuffled)>.90
 assert signal(S,price(r))[-1]==1 and signal(S,price(shuffled))[-1]==0
 assert price(r)[-1]==pytest.approx(price(shuffled)[-1])
@pytest.mark.parametrize('r',[[np.nan],[np.inf],[[1,2],[3,4]]])
def test_invalid_entropy_input(r):
 with pytest.raises(ValueError):permutation_entropy4(r)
