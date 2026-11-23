"""Synthetic implementation checks, never forward market evidence."""
from datetime import date
from pathlib import Path
import json
import numpy as np
import pytest
from midas.core import Strategy,signal,backtest
from midas.research import daily_idea,all_candidates
from midas.provenance import metadata
from midas.learning import walk_forward_optimize
S=Strategy('Passage speed','passage_speed',2,126)
def price(r):return 100*np.exp(np.r_[0,np.cumsum(r)])
def oracle(p,slow=126,fast=2):
 a=np.zeros(len(p));lp=np.log(p)
 for t in range(slow,len(p)):
  ups=[];downs=[]
  for start in range(t-slow,t-10+1):
   up=down=11
   for lag in range(1,11):
    change=lp[start+lag]-lp[start]
    if up==11 and change>=fast/100:up=lag
    if down==11 and change<=-fast/100:down=lag
   ups.append(up);downs.append(down)
  a[t]=sum(ups)<sum(downs)
 return a
@pytest.mark.parametrize('fast,slow',[(2,126),(1,40),(3,90)])
def test_independent_scalar_and_censoring(fast,slow):
 p=price(np.random.default_rng(32).normal(.0003,.012,420));s=Strategy('x','passage_speed',fast,slow)
 np.testing.assert_array_equal(signal(s,p),oracle(p,slow,fast))
def test_flat_trends_warmup():
 assert not signal(S,np.ones(220)*100).any()
 a=signal(S,price(np.full(220,.005)));assert not a[:126].any() and a[126:].all()
 assert not signal(S,price(np.full(220,-.005))).any()
 assert len(signal(S,[]))==0
def test_mature_paths_only_and_future_replay():
 p=price(np.random.default_rng(2).normal(.001,.012,900));a=signal(S,p);q=p.copy();q[400:]*=np.linspace(1,3,len(q)-400)
 assert 0<a.sum()<len(a)
 np.testing.assert_array_equal(a[:400],signal(S,q)[:400])
 np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
 np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
 np.testing.assert_array_equal(a,signal(S,p*7))
 np.testing.assert_array_equal(a,oracle(p))
def test_path_order_changes_without_endpoint_change():
 r=np.random.default_rng(2).normal(0,.02,126);q=r[::-1]
 assert np.isclose(r.sum(),q.sum())
 assert signal(S,price(r))[-1]==0 and signal(S,price(q))[-1]==1
 np.testing.assert_array_equal(signal(S,price(r)),oracle(price(r)))
 np.testing.assert_array_equal(signal(S,price(q)),oracle(price(q)))
def test_training_only_and_cost_shift():
 p=price(np.random.default_rng(2).normal(.001,.012,900));q=p.copy();i=int(.55*len(p));q[i:]*=np.linspace(1,4,len(p)-i)
 assert walk_forward_optimize([S],p)==walk_forward_optimize([S],q)
 h=signal(S,p)[:-1]
 np.testing.assert_allclose(backtest(S,p),h*(p[1:]/p[:-1]-1)-.0008*abs(np.diff(np.r_[0,h])))
@pytest.mark.parametrize('fast,slow',[(0,126),(100,126),(2.5,126),(2,126.5),(True,126),(2,29)])
def test_invalid_parameters(fast,slow):
 with pytest.raises(ValueError):Strategy('x','passage_speed',fast,slow).validate()
@pytest.mark.parametrize('p',[[0,1],[1,np.nan],[1,np.inf],[[1,2],[3,4]]])
def test_invalid_prices(p):
 with pytest.raises(ValueError):signal(S,p)
def test_registry_provenance():
 assert daily_idea(date(2026,11,23))['candidates'][0].family=='passage_speed'
 assert sum(s.family=='passage_speed' for s in all_candidates())==1
 d=json.loads((Path(__file__).parents[1]/'midas/provenance_records.json').read_text())
 assert d['variants']['passage_speed:2:126']==metadata(dict(key='passage_speed:2:126',family='passage_speed',fast=2,slow=126))
 m=metadata(dict(key='SPY:passage_speed:3:120',family='passage_speed',fast=3,slow=120),dict(parent='passage_speed:2:126',created_on='2026-11-24'))
 assert '+3/100' in m['entry_exit'] and m['parent']=='passage_speed:2:126'
