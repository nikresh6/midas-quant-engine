"""Synthetic arithmetic and causality checks, not independent market evidence."""
from datetime import date
from pathlib import Path
import json, math
import numpy as np
import pytest
from midas.core import Strategy, signal, backtest, roll_bounce_proxy
from midas.research import daily_idea, all_candidates
from midas.provenance import metadata
from midas.learning import walk_forward_optimize
S=Strategy('Bounce relief','bounce_relief',21,126)
def price(r):return 100*np.exp(np.r_[0,np.cumsum(r)])
def proxy(r):
 if len(r)<21:return None
 x=list(r[:-1]);y=list(r[1:]);mx=sum(x)/len(x);my=sum(y)/len(y)
 c=sum((a-mx)*(b-my) for a,b in zip(x,y))/(len(x)-1)
 return None if c>=-1e-24 else 2*math.sqrt(-c)
def oracle(p,k,n):
 a=np.zeros(len(p))
 for t in range(n,len(p)):
  r=[math.log(p[j])-math.log(p[j-1]) for j in range(t-n+1,t+1)]
  recent,older=proxy(r[-k:]),proxy(r[:-k])
  a[t]=recent is not None and older is not None and recent<.75*older
 return a
@pytest.mark.parametrize('k,n',[(21,126),(30,90),(21,42)])
def test_scalar_oracle(k,n):
 p=price(np.random.default_rng(29).normal(.0005,.02,400))
 np.testing.assert_array_equal(signal(Strategy('x','bounce_relief',k,n),p),oracle(p,k,n))
def test_proxy_formula_and_unidentified():
 r=np.tile([-.01,.01],20)
 assert roll_bounce_proxy(r)==pytest.approx(proxy(r))
 assert roll_bounce_proxy(r+4)==pytest.approx(roll_bounce_proxy(r))
 assert roll_bounce_proxy(r*3)==pytest.approx(3*roll_bounce_proxy(r))
 assert roll_bounce_proxy(-r)==pytest.approx(roll_bounce_proxy(r))
 assert roll_bounce_proxy(np.linspace(-.01,.01,30)) is None
 assert roll_bounce_proxy(np.ones(30)) is None
 assert roll_bounce_proxy(np.zeros(20)) is None
 assert roll_bounce_proxy(r*1e-12) is None
def sample(scale=.3):
 return np.r_[np.resize([-.02,.02],105),np.resize([-.02,.02],21)*scale]
def test_contraction_expansion_no_drift_filter():
 r=sample();assert signal(S,price(r))[-1]==1
 assert signal(S,price(-r))[-1]==1
 assert signal(S,price(sample(2)))[-1]==0
 assert not signal(S,price(r))[:126].any()
 assert not signal(S,np.full(200,100.)).any()
def test_order_not_variance():
 a=sample();b=np.r_[a[:105],np.sort(a[105:])]
 assert np.var(a[105:])==pytest.approx(np.var(b[105:]))
 assert signal(S,price(a))[-1]==1
 assert signal(S,price(b))[-1]==0
 assert price(a)[-1]==pytest.approx(price(b)[-1])
def test_disjoint_segments_and_strict_threshold(monkeypatch):
 import midas.core as c
 calls=[]
 def fake(r):
  calls.append(r.copy());return .75 if len(r)==21 else 1.
 monkeypatch.setattr(c,'roll_bounce_proxy',fake)
 r=sample();p=price(r);assert signal(S,p)[-1]==0
 assert [len(x) for x in calls]==[21,105]
 np.testing.assert_allclose(calls[0],r[-21:]);np.testing.assert_allclose(calls[1],r[:-21])
 monkeypatch.setattr(c,'roll_bounce_proxy',lambda r:np.nextafter(.75,0) if len(r)==21 else 1.)
 assert signal(S,p)[-1]==1
@pytest.mark.parametrize('which',[21,105])
def test_missing_segment_fails_closed(monkeypatch,which):
 import midas.core as c
 monkeypatch.setattr(c,'roll_bounce_proxy',lambda r:None if len(r)==which else .1)
 assert signal(S,price(sample()))[-1]==0
def test_prefix_future_restart_scale():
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
@pytest.mark.parametrize('fast,slow',[(20,126),(21,41),(21.0,126),(21,126.0),(True,126),(21,261)])
def test_invalid_parameters(fast,slow):
 with pytest.raises(ValueError):Strategy('x','bounce_relief',fast,slow).validate()
@pytest.mark.parametrize('p',[[0,1],[1,np.nan],[1,np.inf],[[1,2],[3,4]]])
def test_invalid_prices(p):
 with pytest.raises(ValueError):signal(S,p)
@pytest.mark.parametrize('r',[[np.nan],[np.inf],[[1,2],[3,4]]])
def test_invalid_proxy(r):
 with pytest.raises(ValueError):roll_bounce_proxy(r)
def test_registry_provenance():
 assert daily_idea(date(2026,11,29))['candidates'][0].family=='bounce_relief'
 assert sum(s.family=='bounce_relief' for s in all_candidates())==1
 d=json.loads((Path(__file__).parents[1]/'midas/provenance_records.json').read_text())
 assert d['variants']['bounce_relief:21:126']==metadata(dict(key='bounce_relief:21:126',family='bounce_relief',fast=21,slow=126))
 m=metadata(dict(key='SPY:bounce_relief:24:120',family='bounce_relief',fast=24,slow=120),dict(parent='bounce_relief:21:126',created_on='2026-11-30'))
 assert '24 returns' in m['entry_exit'] and 'preceding 96' in m['entry_exit'] and m['parent']=='bounce_relief:21:126'
