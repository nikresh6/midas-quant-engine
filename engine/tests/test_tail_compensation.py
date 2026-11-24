"""Synthetic tests establish causality and arithmetic, not market evidence."""
from datetime import date
from pathlib import Path
import json
import numpy as np
import pytest
from midas.core import Strategy,signal,backtest
from midas.research import daily_idea,all_candidates
from midas.provenance import metadata
from midas.learning import walk_forward_optimize
S=Strategy('Tail compensation','tail_compensation',10,126)
def price(r):return 100*np.exp(np.r_[0,np.cumsum(r)])
def oracle(p,k,n):
 out=np.zeros(len(p))
 for t in range(n,len(p)):
  r=[np.log(p[j])-np.log(p[j-1]) for j in range(t-n+1,t+1)]
  losses=sorted([-x for x in r if x<0],reverse=True)
  if len(losses)>k:out[t]=sum(np.log(x/losses[k]) for x in losses[:k])/k>1/3
 return out
@pytest.mark.parametrize('k,n',[(10,126),(5,40),(15,90)])
def test_scalar_oracle(k,n):
 p=price(np.random.default_rng(24).normal(.0004,.015,400))
 np.testing.assert_array_equal(signal(Strategy('x','tail_compensation',k,n),p),oracle(p,k,n))
def test_heavy_thin_and_sparse():
 heavy=-np.r_[np.geomspace(.1,.001,11),np.full(115,.0001)]
 thin=-np.linspace(.01,.011,126)
 assert signal(S,price(heavy))[-1]==1
 assert signal(S,price(thin))[-1]==0
 assert not signal(S,price(np.full(150,.001))).any()
 assert not signal(S,np.full(200,100.)).any()
 assert not signal(S,price(np.r_[np.full(10,-.02),np.full(116,.001)])).any()
 assert not signal(S,price(heavy))[:126].any()
def test_order_and_gain_independence():
 loss=-np.geomspace(.08,.001,30);r=np.r_[loss,np.full(96,.002)]
 q=np.r_[loss,np.full(96,.02)]
 assert signal(S,price(r))[-1]==signal(S,price(q))[-1]==1
 assert signal(S,price(r[::-1]))[-1]==1
 assert signal(S,price(r*.4))[-1]==1
 assert np.sum(r)!=np.sum(q)
def test_strict_boundary(monkeypatch):
 import midas.core as c
 p=price(np.linspace(-.02,-.001,150))
 monkeypatch.setattr(c.np,'mean',lambda *a,**k:1/3)
 assert not signal(S,p).any()
 monkeypatch.setattr(c.np,'mean',lambda *a,**k:np.nextafter(1/3,1))
 assert signal(S,p)[126:].all()
def test_prefix_future_replay():
 p=price(np.random.default_rng(4).normal(.001,.013,900));a=signal(S,p);q=p.copy();q[400:]*=np.linspace(1,3,len(q)-400)
 assert 0<a.sum()<len(a)
 np.testing.assert_array_equal(a[:400],signal(S,q)[:400])
 np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
 np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
 np.testing.assert_array_equal(a,signal(S,p*7))
def test_training_only_and_next_bar_cost():
 p=price(np.random.default_rng(4).normal(.001,.013,900));q=p.copy();i=int(.55*len(p));q[i:]*=np.linspace(1,4,len(p)-i)
 assert walk_forward_optimize([S],p)==walk_forward_optimize([S],q)
 h=signal(S,p)[:-1]
 np.testing.assert_allclose(backtest(S,p),h*(p[1:]/p[:-1]-1)-.0008*abs(np.diff(np.r_[0,h])))
@pytest.mark.parametrize('fast,slow',[(4,126),(10,29),(10.5,126),(10,126.5),(True,126),(10,261)])
def test_invalid_parameters(fast,slow):
 with pytest.raises(ValueError):Strategy('x','tail_compensation',fast,slow).validate()
@pytest.mark.parametrize('p',[[0,1],[1,np.nan],[1,np.inf],[[1,2],[3,4]]])
def test_invalid_prices(p):
 with pytest.raises(ValueError):signal(S,p)
def test_registry_provenance():
 assert daily_idea(date(2026,11,24))['candidates'][0].family=='tail_compensation'
 assert sum(s.family=='tail_compensation' for s in all_candidates())==1
 d=json.loads((Path(__file__).parents[1]/'midas/provenance_records.json').read_text())
 assert d['variants']['tail_compensation:10:126']==metadata(dict(key='tail_compensation:10:126',family='tail_compensation',fast=10,slow=126))
 m=metadata(dict(key='SPY:tail_compensation:8:120',family='tail_compensation',fast=8,slow=120),dict(parent='tail_compensation:10:126',created_on='2026-11-25'))
 assert 'largest 8 losses' in m['entry_exit'] and m['parent']=='tail_compensation:10:126'
