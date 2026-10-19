"""Synthetic timestamps/prices only in isolated mechanics tests, not results."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import numpy as np
import pytest
from midas import core, learning, pipeline, research
from midas.storage import Storage


def strategy(holding=3):
    return core.Strategy('Month open','month_open',holding,7)


def dates_from(days):
    return [datetime.fromisoformat(d).replace(tzinfo=ZoneInfo('America/New_York')).isoformat() for d in days]


def fixture(n=760):
    # Weekday-only synthetic calendar, not an exchange holiday calendar.
    days=[]
    current=date(2022,1,3)
    while len(days)<n:
        if current.weekday()<5:days.append(current.isoformat())
        current+=timedelta(days=1)
    timestamps=dates_from(days)
    prices=100*np.exp(np.cumsum(np.random.default_rng(191).normal(.0003,.008,n)))
    return prices,timestamps


def bars(p,dates):
    return [{'t':d,'c':float(v)} for d,v in zip(dates,p)]


@pytest.mark.parametrize('hold',[1,3,5])
def test_first_observed_month_rollover_and_exact_horizon(hold):
    dates=dates_from(['2026-01-29','2026-01-30','2026-02-02','2026-02-03',
                     '2026-02-04','2026-02-05','2026-02-06','2026-02-09'])
    result=core.signal(strategy(hold),np.arange(100.,108.),timestamps=dates)
    assert np.flatnonzero(result).tolist()==list(range(2,2+hold))
    # A truncated history beginning in a new month does not invent an event.
    assert not core.signal(strategy(hold),np.arange(100.,106.),timestamps=dates[2:]).any()


def test_year_rollover_and_new_york_date_not_utc_date():
    stamps=['2026-01-01T01:00:00Z','2026-01-02T01:00:00Z','2026-01-03T01:00:00Z']
    # New York dates are Dec 31, Jan 1, Jan 2. UTC dates alone miss the event.
    assert core.signal(strategy(1),[100,101,102],timestamps=stamps).tolist()==[0,1,0]


@pytest.mark.parametrize('hold',[1,3,5])
def test_independent_event_intervals_and_bounded_initialization(hold):
    p,stamps=fixture()
    calendar=[datetime.fromisoformat(v).date() for v in stamps]
    expected=np.zeros(len(p))
    for i in range(1,len(p)):
        earlier,later=calendar[i-1],calendar[i]
        if (later.year*12+later.month)-(earlier.year*12+earlier.month)==1:
            if (later-earlier).days<=7 and later.day<=7:
                expected[i:min(i+hold,len(p))]=1
    actual=core.signal(strategy(hold),p,timestamps=stamps)
    assert np.array_equal(actual,expected)
    for start in [19,50,220,401]:
        trimmed=core.signal(strategy(hold),p[start:],timestamps=stamps[start:])
        assert np.array_equal(actual[start+6:],trimmed[6:])


def test_late_month_feed_or_skipped_month_does_not_trigger():
    for values in [['2026-01-30','2026-02-12'],['2026-01-30','2026-03-02']]:
        assert not core.signal(strategy(),[100,101],timestamps=dates_from(values)).any()


def test_gap_inside_holding_forces_cash_at_next_observed_close():
    stamps=dates_from(['2026-01-30','2026-02-02','2026-02-12'])
    assert core.signal(strategy(5),[100,101,102],timestamps=stamps).tolist()==[0,1,0]


@pytest.mark.parametrize('dates',[
    None,[],['2026-01-30','2026-02-02'],['bad','bad'],
    ['2026-01-30T05:00:00Z','2026-01-30T06:00:00Z'],
    ['2026-02-02T05:00:00Z','2026-01-30T05:00:00Z']])
def test_missing_naive_invalid_or_intraday_timestamps_rejected(dates):
    with pytest.raises(ValueError):core.signal(strategy(),[100,101],timestamps=dates)


@pytest.mark.parametrize('hold,gap',[(0,7),(7,7),(1,8),(1.5,7),(True,7)])
def test_invalid_horizons_rejected(hold,gap):
    with pytest.raises(ValueError):core.month_open_signal([100,101],dates_from(['2026-01-30','2026-02-02']),hold,gap)


@pytest.mark.parametrize('hold',[1,3,5])
def test_prefix_causality_price_independence_and_no_same_bar_return(hold):
    p,stamps=fixture()
    s=strategy(hold)
    positions=core.signal(s,p,timestamps=stamps)
    assert np.array_equal(positions,core.signal(s,p*100,timestamps=stamps))
    assert np.array_equal(positions,core.signal(s,np.full(len(p),100.),timestamps=stamps))
    for cutoff in [50,220,401]:
        assert np.array_equal(positions[:cutoff],core.signal(s,p[:cutoff],timestamps=stamps[:cutoff]))
        changed=p.copy();changed[cutoff:]*=10
        shifted=stamps[:cutoff]+[(datetime.fromisoformat(v)+timedelta(days=365)).isoformat() for v in stamps[cutoff:]]
        assert np.array_equal(positions[:cutoff],core.signal(s,changed,timestamps=shifted)[:cutoff])
    gross=core.backtest(s,p,0,timestamps=stamps)
    assert np.allclose(gross,positions[:-1]*(p[1:]/p[:-1]-1))
    entries=np.flatnonzero(np.diff(positions)==1)+1
    assert np.all(gross[entries-1]==0)
    net=core.backtest(s,p,8,timestamps=stamps)
    turnover=np.abs(np.diff(np.r_[0.,positions[:-1]])).sum()
    assert (gross-net).sum()==pytest.approx(turnover*.0008)


def test_first_55_percent_of_prices_and_timestamps_only(monkeypatch):
    p,stamps=fixture()
    candidates=research.daily_idea(date(2026,10,19))['candidates']
    cutoff=int(len(p)*core.TRAIN_SHARE)
    calls=[]
    original=learning.backtest
    def tracked(s,values,**kwargs):
        calls.append((len(values),list(kwargs['timestamps'])))
        return original(s,values,**kwargs)
    monkeypatch.setattr(learning,'backtest',tracked)
    before=learning.walk_forward_optimize(candidates,p,timestamps=stamps)
    changed=p.copy();changed[cutoff:]=p[cutoff-1]*np.exp(np.linspace(0,-1,len(p)-cutoff))
    shifted=stamps[:cutoff]+[(datetime.fromisoformat(d)+timedelta(days=365)).isoformat() for d in stamps[cutoff:]]
    after=learning.walk_forward_optimize(candidates,changed,timestamps=shifted)
    assert before==after
    assert calls==[(cutoff,stamps[:cutoff])]*6
    assert before['selection_informative']
    assert core.training_result(strategy(),p,timestamps=stamps)==core.split_backtest(strategy(),p,timestamps=stamps)['train']
    with pytest.raises(ValueError):learning.walk_forward_optimize(candidates,p)


def test_pipeline_timestamp_integration_and_all_trial_holdout_reporting():
    p,stamps=fixture()
    idea=research.daily_idea(date(2026,10,19))
    result=pipeline.evaluate('SPY',bars(p,stamps),idea,'daily',20)
    assert result['holdout_entries']>=5
    assert result['robustness']['simulations']==20
    assert result['out_of_sample']['observations']==len(p)-int(len(p)*.55)
    assert all(t['holdout_reporting_only'] for t in result['optimization']['trials'])
    standalone=research.evaluate_daily_idea(p,date(2026,10,19),20,timestamps=stamps)
    assert standalone['family']=='month_open'


def test_hourly_filter_does_not_treat_intraday_bars_as_daily_sessions():
    p,stamps=fixture()
    calendar=research.daily_idea(date(2026,10,19))['candidates']
    with pytest.raises(ValueError,match='daily-only'):
        pipeline.evaluate('SPY',bars(p,stamps),{'candidates':calendar},'hourly',5)
    idea={'candidates':calendar+[core.Strategy('control','trend',10,60)]}
    result=pipeline.evaluate('SPY',bars(p,stamps),idea,'hourly',5)
    assert result['family']=='trend'
    assert len(result['optimization']['trials'])==1


def test_registry_preserves_old_entry_and_calendar_family_is_bounded():
    assert research.DAILY_IDEA_OVERRIDES['2026-10-16']==(
        'variance_ratio','Positive drift with statistically detectable return persistence',
        ((2,126),(4,126),(8,126)))
    assert research.DAILY_IDEA_OVERRIDES['2026-10-19'][2]==((1,7),(3,7),(5,7))
    with pytest.raises(TypeError):research.DAILY_IDEA_OVERRIDES['2026-10-19']=None
    pool=research.diversified_idea(date(2026,10,19))['candidates']
    assert len(pool)<=12
    assert len([s for s in pool if s.family=='month_open'])==3


def test_shadow_receives_real_dates_and_catchup_does_not_backfill(tmp_path,monkeypatch):
    monkeypatch.delenv('MIDAS_ENV',raising=False)
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'month-open.db'))
    store=Storage()
    p,stamps=fixture()
    data=bars(p,stamps)
    assert store.observe_shadow('SPY',data[:500],[strategy()])=={'recorded':1,'resolved':0}
    assert store.observe_shadow('SPY',data[:500],[strategy()])=={'recorded':0,'resolved':0}
    assert store.observe_shadow('SPY',data[:501],[strategy()],record_signals=False)=={'recorded':0,'resolved':1}
    leaders=store.shadow_leaders(min_observations=60)
    assert leaders[0]['observations']==1
    assert leaders[0]['eligible_shadow'] is False
