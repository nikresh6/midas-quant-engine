"""Regression tests use synthetic bars ONLY inside isolated test fixtures."""
import os
import sqlite3
from datetime import datetime, timezone, timedelta
import numpy as np
import pytest
from midas.core import Strategy
from midas.research import all_candidates, daily_idea
from midas.pipeline import evaluate, schedule
from midas.storage import Storage
from midas.paper import paper_cycle

def make_bars(n=650):
    rng = np.random.default_rng(118)
    prices = 100 * np.exp(np.cumsum(rng.normal(.0005,.008,n)))
    start = datetime(2024,1,1,5,tzinfo=timezone.utc)
    dates=[]
    while len(dates)<n:
        if start.weekday()<5:dates.append(start)
        start+=timedelta(days=1)
    return [{'t':d.isoformat(),'c':float(v)} for d,v in zip(dates,prices)]


def observe(store,bars,candidates,**kwargs):
    now=datetime.fromisoformat(bars[-1]['t'])+timedelta(hours=17)
    return store.observe_shadow('SPY',bars,candidates,observed_at=now,**kwargs)

def setup_store(tmp_path,monkeypatch):
    monkeypatch.delenv('MIDAS_ENV',raising=False)
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'midas.db'))
    return Storage()

def test_cron_schedule_keeps_intraday_research_and_runs_daily_after_close():
    # October is daylight-saving time: 16:45 Eastern == 15:45 Central.
    morning = datetime(2026, 10, 16, 15, 30, tzinfo=timezone.utc)
    assert schedule(morning)['hourly']
    assert not schedule(morning)['daily']
    just_before_close_buffer = datetime(2026, 10, 16, 20, 44, tzinfo=timezone.utc)
    assert not schedule(just_before_close_buffer)['daily']
    end_of_day = datetime(2026, 10, 16, 20, 45, tzinfo=timezone.utc)
    assert schedule(end_of_day)['daily']
    assert not schedule(end_of_day)['hourly']
    assert not schedule(datetime(2026, 10, 17, 20, 45, tzinfo=timezone.utc))['daily']
    # The threshold is New York market time, so winter shifts automatically.
    winter_before = datetime(2027, 1, 15, 21, 44, tzinfo=timezone.utc)
    winter_after = datetime(2027, 1, 15, 21, 45, tzinfo=timezone.utc)
    assert not schedule(winter_before)['daily']
    assert schedule(winter_after)['daily']

def test_train_only_strategy_selection_preserves_oos():
    idea=daily_idea(datetime(2026,10,16).date())
    result=evaluate('SPY',make_bars(),idea,'daily',50)
    assert result['symbol']=='SPY'
    assert len(result['folds'])==3
    assert result['robustness']['simulations'] in (0,50)
    if result['robustness']['simulations']==0:
        assert result['robustness']['status']=='INSUFFICIENT_HOLDOUT_TRADES'
    assert result['bars']==650
    provenance=result['validation_provenance']
    assert provenance['independent_program_level_holdout'] is False
    assert provenance['price_adjustment_independently_verified'] is False
    assert provenance['independent_forward_sessions_required']==60
    assert result['origin']=='code strategy registry'
    assert len(result['gates'])==8
    assert result['gates']['robust_training'] == result['optimization']['selection_robust']

def test_forward_observation_is_not_backfilled(tmp_path,monkeypatch):
    store=setup_store(tmp_path,monkeypatch)
    bars=make_bars(500)
    candidates=[Strategy('Trend','trend',20,80)]
    first=observe(store,bars,candidates)
    assert first['recorded']==1
    assert first['resolved']==0
    again=observe(store,bars,candidates)
    assert again['recorded']==0
    assert again['resolved']==0
    expanded=bars+make_bars(501)[-1:]
    later=observe(store,expanded,candidates)
    assert later['resolved']==0
    assert later['recorded']==1
    leaderboard = store.shadow_leaders(min_observations=60)
    assert len(leaderboard)==1
    assert leaderboard[0]['observations']==0
    assert leaderboard[0]['eligible_shadow'] is False

def test_job_lease_and_audited_result(tmp_path,monkeypatch):
    db=setup_store(tmp_path,monkeypatch)
    assert db.claim_job('research:daily:20261016')
    assert not db.claim_job('research:daily:20261016')
    db.complete_job('research:daily:20261016','completed',{'scored':5})
    assert not db.claim_job('research:daily:20261016')
    entry=db.recent_jobs()[0]
    assert entry['status']=='completed'
    assert entry['result']['scored']==5

def test_paper_order_never_executes_by_default(monkeypatch):
    monkeypatch.delenv('MIDAS_PAPER_ORDERS_ENABLED',raising=False)
    monkeypatch.delenv('MIDAS_AUTO_PAPER_ENABLED',raising=False)
    assert paper_cycle()['status']=='disabled'

def test_all_candidate_pool_is_unique():
    values=all_candidates()
    assert len(values)>=12
    assert len({(x.family,x.fast,x.slow) for x in values})==len(values)


def test_enabled_paper_stays_fail_closed_without_independent_sleeve_ledger(monkeypatch):
    # Setting both historical flags is not proof of independently reconciled fills.
    monkeypatch.setenv('MIDAS_PAPER_ORDERS_ENABLED','true')
    monkeypatch.setenv('MIDAS_AUTO_PAPER_ENABLED','true')
    from midas import paper
    class UnexpectedBroker:
        def __init__(self):
            raise AssertionError('Broker should never submit while sleeve accounting is unverified')
    monkeypatch.setattr(paper,'Alpaca',UnexpectedBroker)
    result = paper.paper_cycle(datetime(2026,10,27,17,tzinfo=timezone.utc))
    assert result['status']=='blocked'
    assert 'reconciliation' in result['reason']


def test_hourly_research_evaluates_every_registered_variant_for_all_five_etfs(monkeypatch):
    """Hourly research must never silently fall back to a rotating subset."""
    from midas import pipeline

    registry = {(s.family, s.fast, s.slow) for s in all_candidates()}
    symbols_seen = []
    saved = []

    class FakeAlpaca:
        def hourly_bars(self, symbols, days):
            assert tuple(symbols) == pipeline.SYMBOLS
            return {symbol: [{"t": "2026-11-02T15:00:00+00:00", "c": 100.0}]
                    for symbol in symbols}

    class FakeStore:
        def get_state(self, key):
            return None
        def set_state(self,*args):
            pass
        def add_research(self, result):
            saved.append(result)
        def add_experiment(self, period, result):
            assert period == "hourly"
        def event(self, event, payload):
            assert event == "research_cycle"

    def fake_evaluate(symbol, bars, idea, timeframe, simulations):
        assert timeframe == "hourly"
        assert simulations == 200
        inspected = {(s.family, s.fast, s.slow) for s in idea["candidates"]}
        assert inspected == registry
        assert len(inspected) == len(idea["candidates"])
        symbols_seen.append(symbol)
        return {
            "symbol": symbol,
            "strategy_key": f"{symbol}:full-registry-audit",
            "selection_informative": True,
            "gates": {"min_holdout_trades": False},
            "passed_research_gates": False,
            "robustness": {"sharpe_p05": None, "simulations": 0},
        }

    monkeypatch.setattr(pipeline, "Alpaca", FakeAlpaca)
    monkeypatch.setattr(pipeline, "Storage", FakeStore)
    monkeypatch.setattr(pipeline, "evaluate", fake_evaluate)

    result = pipeline.run_research(
        "hourly", datetime(2026, 11, 2, 16, 30, tzinfo=timezone.utc)
    )
    assert set(symbols_seen) == set(pipeline.SYMBOLS)
    assert len(saved) == len(pipeline.SYMBOLS)
    assert result["variants_evaluated"] == len(registry) * len(pipeline.SYMBOLS)
    assert result["scored"] == len(pipeline.SYMBOLS)
