"""Synthetic causality checks, not market evidence."""
import numpy as np
import pytest
from midas.core import Strategy,signal,bipower_gap,backtest
from midas.learning import walk_forward_optimize
from midas.research import daily_idea,all_candidates
from midas.provenance import metadata
from datetime import date
import json
from pathlib import Path
S=Strategy('Bipower gap','bipower_gap',20,126)
def prices():
 r=np.random.default_rng(21).normal(.001,.01,900);r[:450:57]+=.12
 return 100*np.exp(np.r_[0,np.cumsum(r)])
@pytest.mark.parametrize('n',[3,21,126])
def test_scalar_formula(n):
 r=np.random.default_rng(n).normal(size=n)
 rv=sum(float(x)**2 for x in r);bv=np.pi/2*n/(n-1)*sum(abs(float(a)*float(b)) for a,b in zip(r,r[1:]))
 assert bipower_gap(r)==pytest.approx(max(0,1-bv/rv))
def test_scale_sign_order_and_shock():
 r=np.r_[.1,np.zeros(124),.1];cluster=r.copy();cluster[1]=.1;cluster[-1]=0
 assert bipower_gap(r)==1 and bipower_gap(cluster)<.3
 for x in [r*17,-r]:assert bipower_gap(x)==bipower_gap(r)
 assert bipower_gap(np.zeros(126)) is None
 assert bipower_gap(np.ones(126)*.01)==0
def test_threshold_warmup_and_direction(monkeypatch):
 import midas.core as c
 p=np.arange(100,300)
 monkeypatch.setattr(c,'bipower_gap',lambda r:.2);assert not signal(S,p).any()
 monkeypatch.setattr(c,'bipower_gap',lambda r:np.nextafter(.2,0));a=signal(S,p)
 assert not a[:126].any() and a[126:].all()
 assert not signal(S,p[::-1]).any()
def test_prefix_future_replay():
 p=prices();a=signal(S,p);b=p.copy();b[400:]*=np.linspace(1,3,len(b)-400)
 assert 0<a.sum()<len(a)
 np.testing.assert_array_equal(a[:400],signal(S,b)[:400])
 np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
 np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
 np.testing.assert_array_equal(a,signal(S,p*7))
def test_returns_and_costs():
 p=prices();h=signal(S,p)[:-1]
 np.testing.assert_allclose(backtest(S,p),h*(p[1:]/p[:-1]-1)-.0008*abs(np.diff(np.r_[0,h])))
def test_training_independent():
 p=prices();b=p.copy();i=int(.55*len(p));b[i:]*=np.linspace(1,4,len(p)-i)
 assert walk_forward_optimize([S],p)==walk_forward_optimize([S],b)
@pytest.mark.parametrize('p',[[1,np.nan,2],[1,np.inf,2],[],[[1,2],[3,4]],[1,2]])
def test_invalid_estimator(p):
 with pytest.raises(ValueError):bipower_gap(p)
@pytest.mark.parametrize('fast,slow',[(0,126),(100,126),(20.5,126),(20,126.5),(True,126),(5,19)])
def test_invalid_parameters(fast,slow):
 with pytest.raises(ValueError):Strategy('x','bipower_gap',fast,slow).validate()
def test_registry_record():
 assert daily_idea(date(2026,11,21))['candidates'][0].family=='bipower_gap'
 assert sum(s.family=='bipower_gap' for s in all_candidates())==1
 d=json.loads((Path(__file__).parents[1]/'midas/provenance_records.json').read_text())
 assert d['variants']['bipower_gap:20:126']==metadata(dict(key='bipower_gap:20:126',family='bipower_gap',fast=20,slow=126))
 assert d['variants']['fip_continuity:20:126']['research_status']=='WITHDRAWN_DUPLICATE'
