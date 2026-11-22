"""Synthetic checks establish implementation behavior, not trading performance."""
import json
from pathlib import Path
from datetime import date
import numpy as np
import pytest
from midas.core import Strategy,signal,backtest
from midas.learning import walk_forward_optimize
from midas.research import daily_idea,all_candidates
from midas.provenance import metadata
S=Strategy('Median block','median_block',9,126)
def price(r):return 100*np.exp(np.r_[0,np.cumsum(r)])
def test_scalar_oracle_remainder_even():
 p=price(np.random.default_rng(22).normal(.001,.01,700))
 for k,n in [(9,126),(4,19),(7,99)]:
  s=Strategy('x','median_block',k,n);a=signal(s,p);m=n//k
  for t in range(n,len(p)):
   means=[(np.log(p[t-k*m+(j+1)*m])-np.log(p[t-k*m+j*m]))/m for j in range(k)]
   assert a[t]==(np.median(means)>0)
  assert not a[:n].any()
def test_not_endpoint_or_day_sign_count():
 r=np.tile(np.r_[np.full(13,-.001),.02],9)
 assert np.median(r)<0 and signal(S,price(r))[-1]==1
 r=np.full(126,.001);r[0]=-.5
 assert r.sum()<0 and signal(S,price(r))[-1]==1
 r=np.full(126,-.001);r[0]=.5
 assert r.sum()>0 and signal(S,price(r))[-1]==0
 assert not signal(S,np.ones(200)*100).any()
def test_prefix_scale_and_finite_replay():
 p=price(np.random.default_rng(9).normal(.001,.01,900));a=signal(S,p)
 q=p.copy();q[400:]*=np.linspace(1,3,len(q)-400)
 np.testing.assert_array_equal(a[:400],signal(S,q)[:400])
 np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
 np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
 np.testing.assert_array_equal(a,signal(S,p*8))
 assert 0<a.sum()<len(a)
def test_training_and_next_bar_costs():
 p=price(np.random.default_rng(7).normal(.001,.01,900));q=p.copy();i=int(.55*len(p));q[i:]*=np.linspace(1,4,len(q)-i)
 assert walk_forward_optimize([S],p)==walk_forward_optimize([S],q)
 h=signal(S,p)[:-1]
 np.testing.assert_allclose(backtest(S,p),h*(p[1:]/p[:-1]-1)-.0008*abs(np.diff(np.r_[0,h])))
@pytest.mark.parametrize('fast,slow',[(2,126),(9,17),(9.5,126),(9,126.5),(True,126),(9,261)])
def test_invalid_parameters(fast,slow):
 with pytest.raises(ValueError):Strategy('x','median_block',fast,slow).validate()
@pytest.mark.parametrize('p',[[1,np.nan],[1,np.inf],[1,0],[[1,2],[3,4]]])
def test_invalid_prices(p):
 with pytest.raises(ValueError):signal(S,p)
def test_registry_metadata():
 assert daily_idea(date(2026,11,22))['candidates'][0].family=='median_block'
 assert sum(x.family=='median_block' for x in all_candidates())==1
 d=json.loads((Path(__file__).parents[1]/'midas/provenance_records.json').read_text())
 assert d['variants']['median_block:9:126']==metadata(dict(key='median_block:9:126',family='median_block',fast=9,slow=126))
 m=metadata(dict(key='SPY:median_block:6:120',family='median_block',fast=6,slow=120),{'created_on':'2026-11-23','parent':'median_block:9:126'})
 assert m['parent']=='median_block:9:126' and '6*floor(120/6)' in m['entry_exit']
