"""Synthetic mechanics and leakage checks, not performance evidence."""
from datetime import date
import json
from pathlib import Path
import numpy as np
import pytest
from midas.core import Strategy,signal,backtest
from midas.learning import walk_forward_optimize
from midas.research import daily_idea,all_candidates
from midas.provenance import metadata
S=Strategy('FIP continuity','fip_continuity',20,126)
def prices():
 return 100*np.exp(np.r_[0,np.cumsum(np.random.default_rng(21).normal(.001,.01,900))])
def test_scalar_oracle():
 p=prices();out=signal(S,p)
 for t in range(len(p)):
  if t<126:assert out[t]==0;continue
  w=list(p[t-126:t+1]);up=sum(b>a for a,b in zip(w,w[1:]));down=sum(b<a for a,b in zip(w,w[1:]))
  assert out[t]==int(w[-1]>w[0] and (up-down)/126>.20)
 assert 0<out.sum()<len(out)
def test_same_total_return_different_participation():
 continuous=np.linspace(100,110,127)
 jump=np.r_[np.linspace(100,90,126),110]
 assert continuous[-1]/continuous[0]==jump[-1]/jump[0]
 assert signal(S,continuous)[-1]==1 and signal(S,jump)[-1]==0
@pytest.mark.parametrize('ups,downs,expected',[(21,0,1),(20,0,0),(19,0,0),(30,10,0),(31,10,1)])
def test_strict_boundary_and_zero_denominator(ups,downs,expected):
 steps=np.r_[np.ones(ups),-np.ones(downs),np.zeros(100-ups-downs)]
 p=100+np.r_[0,np.cumsum(steps)]
 assert signal(Strategy('x','fip_continuity',20,100),p)[-1]==expected
def test_frequent_gains_can_still_lose():
 p=100+np.r_[0,np.cumsum(np.r_[np.ones(125)*.01,-5])]
 assert signal(S,p)[-1]==0
def test_zero_flat_warmup_and_exit():
 assert not signal(S,np.full(200,100)).any()
 p=np.r_[np.arange(100,227),50]
 a=signal(S,p);assert not a[:126].any() and a[126]==1 and a[127]==0
 assert not signal(S,[100,101]).any()
def test_prefix_mutation_replay_scale():
 p=prices();a=signal(S,p);b=p.copy();b[400:]*=np.linspace(1,3,len(b)-400)
 np.testing.assert_array_equal(a[:400],signal(S,b)[:400])
 np.testing.assert_array_equal(a[:400],signal(S,p[:400]))
 np.testing.assert_array_equal(a[326:],signal(S,p[200:])[126:])
 np.testing.assert_array_equal(a,signal(S,p*17))
def test_next_return_and_costs():
 p=prices();h=signal(S,p)[:-1]
 np.testing.assert_allclose(backtest(S,p),h*(p[1:]/p[:-1]-1)-.0008*abs(np.diff(np.r_[0,h])))
@pytest.mark.parametrize('fast,slow',[(0,126),(100,126),(20.5,126),(20,126.5),(True,126),(5,19)])
def test_invalid_parameters(fast,slow):
 with pytest.raises(ValueError):Strategy('x','fip_continuity',fast,slow).validate()
@pytest.mark.parametrize('p',[[1,np.nan,2],[1,np.inf,2],[1,0,2],[[1,2],[3,4]]])
def test_invalid_prices(p):
 with pytest.raises(ValueError):signal(S,p)
def test_training_only():
 p=prices();b=p.copy();i=int(.55*len(p));b[i:]*=np.linspace(1,5,len(p)-i)
 assert walk_forward_optimize([S],p)==walk_forward_optimize([S],b)
def test_registry_provenance_and_lineage():
 assert daily_idea(date(2026,11,21))['candidates'][0].family=='bipower_gap'
 assert sum(s.family==S.family for s in all_candidates())==0
 saved=json.loads((Path(__file__).parents[1]/'midas/provenance_records.json').read_text())['variants']['fip_continuity:20:126']
 assert saved==metadata(dict(key='fip_continuity:20:126',family=S.family,fast=20,slow=126))
 for f,s in [(17,116),(23,136)]:
  m=metadata(dict(key=f'SPY:{S.family}:{f}:{s}',family=S.family,fast=f,slow=s),{'parent':'fip_continuity:20:126','created_on':'2026-11-22'})
  assert f'{f}*{s}' in m['entry_exit'] and m['parent']=='fip_continuity:20:126'
