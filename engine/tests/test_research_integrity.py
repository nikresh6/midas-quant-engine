"""Regression tests for no-signal research and stale IEX symbol recovery."""
from datetime import date, datetime as RealDateTime, timedelta, timezone
from zoneinfo import ZoneInfo
import numpy as np
from midas import alpaca, pipeline
from midas.core import Strategy
from midas.learning import walk_forward_optimize
from midas.research import daily_idea


def test_all_cash_strategy_is_diagnostic_not_optimized():
    prices=np.full(710,100.0)
    idea=daily_idea(date(2026,10,16))
    selection=walk_forward_optimize(idea["candidates"],prices)
    assert selection["selection_informative"] is False
    assert selection["selection_status"]=="NO_ACTIVE_VALIDATION_SIGNALS"
    assert all(t["active_validation_bars"]==0 for t in selection["trials"])
    assert all(t["informative"] is False for t in selection["trials"])
    bars=[{"t":(RealDateTime(2023,1,1,tzinfo=timezone.utc)+timedelta(days=i)).isoformat(),
           "c":float(price)} for i,price in enumerate(prices)]
    result=pipeline.evaluate("SPY",bars,idea,"midday",20)
    assert result["activity_status"]=="NO_TRADE"
    assert result["holdout_active_bars"]==0
    assert result["selection_informative"] is False
    assert result["gates"]["active_validation"] is False
    assert result["passed_research_gates"] is False


def test_stale_symbol_retried_individually_then_discarded_if_still_stale(monkeypatch):
    # Freeze UTC time so a fully closed, valid market-hour bar is deterministic.
    reference=RealDateTime(2026,10,16,18,40,tzinfo=timezone.utc)
    class FrozenDateTime(RealDateTime):
        @classmethod
        def now(cls,tz=None):
            return reference if tz is timezone.utc else reference.astimezone(tz) if tz else reference.replace(tzinfo=None)
    monkeypatch.setattr(alpaca,"datetime",FrozenDateTime)
    recent="2026-10-16T16:00:00Z"  # 12:00 Eastern, completed 13:00
    old="2026-08-06T16:00:00Z"
    calls=[]
    class FakeBroker(alpaca.Alpaca):
        def __init__(self): pass
        def get(self,path,data=False,params=None):
            symbols=params["symbols"]
            calls.append(symbols)
            if symbols=="SPY,QQQ":
                return {"bars":{"SPY":[{"t":old,"c":100}],
                                "QQQ":[{"t":recent,"c":200}]}}
            if symbols=="SPY":
                return {"bars":{"SPY":[{"t":recent,"c":110}]}}
            return {"bars":{}}
    b=FakeBroker()
    bars=b.hourly_bars(["SPY","QQQ"],210)
    assert calls==["SPY,QQQ","SPY"]
    assert bars["SPY"][-1]["t"]==recent
    assert bars["QQQ"][-1]["t"]==recent

    def always_stale(path,data=False,params=None):
        return {"bars":{"SPY":[{"t":old,"c":100}],
                        "QQQ":[{"t":recent,"c":200}]}}
    monkeypatch.setattr(b,"get",always_stale)
    bars=b.hourly_bars(["SPY","QQQ"],210)
    assert bars["SPY"]==[]
    assert bars["QQQ"][-1]["t"]==recent


def test_single_entry_over_hundreds_of_bars_is_not_enough():
    p=100*np.exp(np.cumsum(np.r_[0.,np.full(709,.001)]))
    s=Strategy("trend","trend",10,60)
    result=walk_forward_optimize([s],p)
    assert result["selection_informative"] is False
    assert result["selection_status"]=="INSUFFICIENT_VALIDATION_TRADES"
    assert result["trials"][0]["training_entries"]==1


def test_multiple_entry_events_across_both_train_folds_are_informative():
    p=100*np.exp(.00035*np.arange(710)+.065*np.sin(np.arange(710)/7))
    s=Strategy("trend","trend",10,60)
    result=walk_forward_optimize([s],p)
    assert result["selection_informative"] is True
    assert result["trials"][0]["training_entries"]>=3
    assert min(result["trials"][0]["validation_entries_by_fold"])>=1


def test_sparse_holdout_suppresses_bootstrap_rather_than_fake_risk_quantile():
    prices=np.full(710,100.0)
    idea=daily_idea(date(2026,10,16))
    bars=[{"t":(RealDateTime(2023,1,1,tzinfo=timezone.utc)+timedelta(days=i)).isoformat(),
           "c":float(price)} for i,price in enumerate(prices)]
    result=pipeline.evaluate("SPY",bars,idea,"midday",200)
    assert result["robustness"]["status"]=="INSUFFICIENT_HOLDOUT_TRADES"
    assert result["robustness"]["simulations"]==0
    assert result["robustness"]["sharpe_p05"] is None
    assert result["gates"]["min_holdout_trades"] is False
    assert result["passed_research_gates"] is False
