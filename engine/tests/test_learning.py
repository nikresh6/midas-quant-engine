"""Learning-loop regressions. Generated prices exist ONLY in unit tests."""
from datetime import date, datetime, timezone
import numpy as np
import pytest
from midas import pipeline
from midas.learning import walk_forward_optimize
from midas.core import Strategy, TRAIN_SHARE
from midas.research import latest_dated_idea, daily_idea
from midas.storage import Storage


def prices(n=710):
    r=np.random.default_rng(73).normal(.00035,.009,n)
    return 100*np.exp(np.cumsum(r))


def test_walk_forward_uses_training_prefix_and_separate_folds():
    p=prices()
    candidates=[Strategy("Trend fast","trend",10,60),
                Strategy("Trend slow","trend",20,80)]
    before=walk_forward_optimize(candidates,p)
    cutoff=int(len(p)*TRAIN_SHARE)
    assert before["training_prices"]==cutoff
    a,b,c=before["validation_return_boundaries"]
    assert 0<a<b<c==cutoff-1
    assert all(t["train"]["observations"]==cutoff-1 for t in before["trials"])
    assert all(sum(f["observations"] for f in t["validation_folds"])==c-a
               for t in before["trials"])

    # Protected final 45% must have ZERO impact on parameter selection.
    modified=p.copy()
    modified[cutoff:]=p[cutoff-1]*np.exp(np.linspace(0,-1.2,len(p)-cutoff))
    after=walk_forward_optimize(candidates,modified)
    assert [t["score"] for t in before["trials"]]==[t["score"] for t in after["trials"]]
    assert before["selected"]==after["selected"]


def test_noon_exactly_after_12_central_and_not_weekends():
    before=datetime(2026,10,16,16,59,tzinfo=timezone.utc)  # 11:59 CDT
    noon=datetime(2026,10,16,17,0,tzinfo=timezone.utc) # 12:00 CDT
    assert pipeline.schedule(before)["midday"] is False
    assert pipeline.schedule(noon)["midday"] is True
    assert pipeline.schedule(noon)["daily"] is False
    assert pipeline.schedule(datetime(2026,10,17,17,tzinfo=timezone.utc))["midday"] is False
    assert pipeline.schedule(datetime(2027,1,15,18,tzinfo=timezone.utc))["midday"] is True


def test_noon_uses_latest_registered_new_strategy_even_after_date():
    expected=[(2,126),(4,126),(8,126)]
    assert latest_dated_idea(date(2026,10,16))["family"]=="variance_ratio"
    monday=latest_dated_idea(date(2026,10,19))
    assert monday["family"]=="variance_ratio"
    assert [(c.fast,c.slow) for c in monday["candidates"]]==expected
    assert len(daily_idea(date(2026,10,19))["candidates"])==3


def test_midday_research_scores_five_symbols_and_saves_experiments(monkeypatch):
    scored, recorded = [], []
    class Broker:
        def daily_bars(self,symbols,days):
            assert days==900
            return {s:[] for s in symbols}
    class Store:
        def get_state(self,*args): return None
        def add_research(self,r): recorded.append(("research",r["symbol"]))
        def add_experiment(self,p,r): recorded.append((p,r["symbol"]))
        def event(self,*args): pass
    def evaluated(symbol,bars,idea,timeframe,simulations):
        assert idea["family"]=="variance_ratio"
        assert timeframe=="midday" and simulations==200
        scored.append(symbol)
        return {"symbol":symbol,"strategy_key":symbol+":variance_ratio:8:126",
                "selection_informative":False, "gates":{"min_holdout_trades":False},
                "passed_research_gates":False,"robustness":{"sharpe_p05":None,"simulations":0}}
    monkeypatch.setattr(pipeline,"Alpaca",Broker)
    monkeypatch.setattr(pipeline,"Storage",Store)
    monkeypatch.setattr(pipeline,"evaluate",evaluated)
    monkeypatch.setattr(pipeline,"daily_history",lambda broker,store,symbols,now: {s:[] for s in symbols})
    result=pipeline.run_research("midday",datetime(2026,10,19,17,tzinfo=timezone.utc))
    assert result["scored"]==5
    assert set(scored)==set(pipeline.SYMBOLS)
    assert sorted(s for period,s in recorded if period=="midday")==sorted(pipeline.SYMBOLS)


def test_experiments_are_idempotent_and_persist_all_parameters(tmp_path,monkeypatch):
    monkeypatch.delenv("MIDAS_ENV",raising=False)
    monkeypatch.delenv("TIDB_HOST",raising=False)
    monkeypatch.setenv("MIDAS_SQLITE_PATH",str(tmp_path/"experiment.db"))
    store=Storage()
    p=prices()
    opt=walk_forward_optimize([Strategy("Trend 10/60","trend",10,60),
                              Strategy("Trend 20/80","trend",20,80)],p)
    raw={k:v for k,v in opt.items() if k!="selected"}
    result={"strategy_key":"SPY:trend:10:60","symbol":"SPY",
            "asof":"2026-10-16T16:00:00Z","optimization":raw}
    assert store.add_experiment("midday",result) is True
    assert store.add_experiment("midday",result) is False
    rows=store.recent_experiments()
    assert len(rows)==1
    assert len(rows[0]["trials"])==2
    assert rows[0]["holdout_used_for_selection"] is False
    assert rows[0]["validation_return_boundaries"][2]==int(len(p)*TRAIN_SHARE)-1


def test_cron_tick_deduplicates_noon_job(monkeypatch):
    claimed=set()
    calls=[]
    class Store:
        def claim_job(self,key):
            if key in claimed:return False
            claimed.add(key)
            return True
        def stress_status(self): return {"counts":{}}
        def complete_job(self,key,status,result): pass
        def set_state(self,key,value): pass
    def research(period,now,**kwargs):
        calls.append(period)
        return {"period":period,"scored":5}
    monkeypatch.setattr(pipeline,"Storage",Store)
    monkeypatch.setattr(pipeline,"run_research",research)
    monkeypatch.setattr(pipeline,"paper_cycle",lambda now:{"status":"disabled"})
    noon=datetime(2026,10,16,17,0,tzinfo=timezone.utc)
    monkeypatch.setattr('midas.research_calendar.market_calendar',lambda *args:[{'date':'2026-10-15','open':'09:30','close':'16:00'},{'date':'2026-10-16','open':'09:30','close':'16:00'}])
    monkeypatch.setattr(pipeline,'Alpaca',lambda:object())
    first=pipeline.tick(noon)
    second=pipeline.tick(noon)
    assert any(j["job"]=="research:midday:20261016" and j["status"]=="completed"
               for j in first["jobs"])
    assert calls.count("midday")==1
    assert any(j["job"]=="research:midday:20261016" and j["status"]=="already_running_or_complete"
               for j in second["jobs"])

