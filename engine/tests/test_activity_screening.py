"""Regression tests for bounded diversified research and sparse outcomes."""
from datetime import date,datetime,timezone
import numpy as np
from midas import pipeline
from midas.core import Strategy
from midas.learning import walk_forward_optimize,entry_indices
from midas.research import diversified_idea, latest_dated_idea, all_candidates


def test_diversified_search_includes_controls_and_reviewed_hypothesis():
    idea=diversified_idea(date(2026,10,16))
    assert len(idea["candidates"])<=12
    families=set(x.family for x in idea["candidates"])
    assert {"variance_ratio","trend","reversion"}.issubset(families)
    assert len({(x.family,x.fast,x.slow) for x in idea["candidates"]})==len(idea["candidates"])
    latest=latest_dated_idea(date(2026,10,19))
    assert {x.fast for x in latest["candidates"]}=={2,4,8}
    assert set((x.family,x.fast,x.slow) for x in latest["candidates"]).issubset(
        set((x.family,x.fast,x.slow) for x in diversified_idea(date(2026,10,19))["candidates"]))
    assert len(all_candidates())>=18


def test_trade_counter_does_not_count_one_long_position_as_many_trades():
    held=np.r_[np.zeros(6),np.ones(100),np.zeros(4),np.ones(12)]
    assert entry_indices(held).tolist()==[6,110]


def test_diversified_selection_is_still_untouched_by_holdout():
    p=100*np.exp(.00035*np.arange(710)+.065*np.sin(np.arange(710)/7))
    idea=diversified_idea(date(2026,10,16))
    a=walk_forward_optimize(idea["candidates"],p)
    p2=p.copy()
    boundary=int(len(p)*.55)
    p2[boundary:]=p[boundary-1]*np.exp(np.linspace(0,-.5,len(p)-boundary))
    b=walk_forward_optimize(idea["candidates"],p2)
    assert a["selected"]==b["selected"]
    assert a["score"]==b["score"]
    assert a["trials"]==b["trials"]


def test_daily_finalist_does_not_waste_10k_sims_when_none_has_trade_evidence(monkeypatch):
    trials=[]
    class Broker:
        def daily_bars(self,symbols,days): return {s:[] for s in symbols}
    class Store:
        def observe_shadow(self,*args,**kwargs): return {"recorded":0,"resolved":0}
        def add_research(self,*args): pass
        def add_experiment(self,*args): pass
        def shadow_leaders(self,min_observations,limit): return []
        def set_state(self,*args): pass
        def get_state(self,*args): return None
        def event(self,*args): pass
    def evaluated(symbol,bars,idea,period,sims):
        trials.append((symbol,period,sims,idea["family"]))
        return {"symbol":symbol,"strategy_key":symbol+":variance_ratio:2:126",
                "selection_informative":False,"gates":{"min_holdout_trades":False},
                "passed_research_gates":False,
                "robustness":{"status":"INSUFFICIENT_HOLDOUT_TRADES",
                              "sharpe_p05":None,"simulations":0}}
    monkeypatch.setattr(pipeline,"Storage",Store)
    monkeypatch.setattr(pipeline,"Alpaca",Broker)
    monkeypatch.setattr(pipeline,"evaluate",evaluated)
    monkeypatch.setattr(pipeline,"daily_history",lambda broker,store,symbols,now: {s:[] for s in symbols})
    result=pipeline.run_research("daily",datetime(2026,10,16,21,tzinfo=timezone.utc))
    assert len(trials)==5
    assert all(x[2]==200 and x[3]=="full_registry" for x in trials)
    assert result["final_stress_simulations"]==0
    assert result["research_qualified"]==0

