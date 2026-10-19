"""Synthetic fixtures test mechanics only, never establish an investing edge."""
from datetime import date, datetime, timedelta, timezone
from math import log
import numpy as np
import pytest
from midas import core, learning, pipeline, research
from midas.storage import Storage


def strategy(fast=10):
    return core.Strategy('Variance timing','variance_timing',fast,126)


def prices(n=710):
    t=np.arange(n-1)
    amplitude=np.where((t//25)%2==0,.025,.004)
    return 100*np.exp(np.r_[0.,np.cumsum(.0003+amplitude*(-1.)**t)])


def bars(p):
    start=datetime(2022,1,1,tzinfo=timezone.utc)
    return [{'t':(start+timedelta(days=i)).isoformat(),'c':float(v)} for i,v in enumerate(p)]


def oracle(p,fast,slow):
    """Independent scalar state transition using explicit close coordinates."""
    out=[0.]*len(p)
    for close in range(slow,len(p)):
        recent=sum((log(p[i])-log(p[i-1]))**2 for i in range(close-fast+1,close+1))/fast
        old=sum((log(p[i])-log(p[i-1]))**2
                for i in range(close-slow+1,close-fast+1))/(slow-fast)
        if recent<=1e-24 or old<=1e-24:
            out[close]=0.
        elif out[close-1]==0.:
            out[close]=float(recent/old<=.75)
        else:
            out[close]=float(recent/old<1.25)
    return np.array(out)


@pytest.mark.parametrize('fast',[10,20,40])
def test_independent_nonoverlapping_window_oracle(fast):
    p=prices()
    actual=core.signal(strategy(fast),p)
    assert np.array_equal(actual,oracle(p,fast,126))
    assert not actual[:126].any()
    assert set(actual)=={0.,1.}


def test_hysteresis_keeps_existing_state_in_neutral_band():
    changes=np.r_[np.full(6,.01),.005,.005,.009,.008,.02]
    p=100*np.exp(np.r_[0.,np.cumsum(changes)])
    actual=core.variance_timing_signal(p,2,8)
    assert actual[8:].tolist()==[1.,1.,1.,0.]
    # Ratios between .75 and 1.25 do not open a position from cash.
    flat_start=100*np.exp(np.r_[0.,np.cumsum(np.r_[np.full(6,.01),np.full(4,.009)])])
    assert not core.variance_timing_signal(flat_start,2,8).any()


def test_exact_thresholds_and_disjoint_window_lengths(monkeypatch):
    seen=[]
    values=iter([.75,1.,1.,1.,1.25,1.,1.,1.,.75,1.])
    def average(a):
        seen.append(len(a))
        return next(values)
    monkeypatch.setattr(core.np,'mean',average)
    result=core.variance_timing_signal(np.arange(100.,113.),2,8)
    assert result[8:].tolist()==[1.,1.,0.,0.,1.]
    assert seen==[2,6]*5


@pytest.mark.parametrize('fast',[10,20,40])
def test_prefix_causality_price_scale_and_sign_invariance(fast):
    p=prices()
    s=strategy(fast)
    actual=core.signal(s,p)
    assert np.array_equal(actual,core.signal(s,p*.01))
    # Squared returns, not price direction, drive this family.
    assert np.array_equal(actual,core.signal(s,10000/p))
    for cutoff in (126,127,200,310,501):
        assert np.array_equal(actual[:cutoff],core.signal(s,p[:cutoff]))
        changed=p.copy();changed[cutoff:]*=100
        assert np.array_equal(actual[:cutoff],core.signal(s,changed)[:cutoff])


def test_current_move_only_affects_next_bar_and_costs_count_both_sides():
    p=prices()
    positions=core.signal(strategy(),p)
    gross=core.backtest(strategy(),p,0)
    net=core.backtest(strategy(),p,8)
    assert np.allclose(gross,positions[:-1]*(p[1:]/p[:-1]-1))
    entries=np.flatnonzero(np.diff(positions)==1)+1
    assert len(entries)>2
    assert np.all(gross[entries-1]==0)
    turnover=np.abs(np.diff(np.r_[0.,positions[:-1]])).sum()
    assert (gross-net).sum()==pytest.approx(turnover*.0008)


def test_zero_windows_stay_cash_or_close_existing_position():
    assert not core.signal(strategy(),np.full(400,100.)).any()
    # High variance, then low variance entry, then an unidentifiable flat window.
    changes=np.r_[np.tile([-.01,.01],63),np.tile([-.002,.002],15),np.zeros(60)]
    p=100*np.exp(np.r_[0.,np.cumsum(changes)])
    positions=core.signal(strategy(),p)
    assert positions.any()
    assert positions[-1]==0
    # A zero reference followed by nonzero variance is not safe to divide by.
    p2=100*np.exp(np.r_[0.,np.cumsum(np.r_[np.zeros(116),np.full(10,.001)])])
    assert core.signal(strategy(),p2)[-1]==0


@pytest.mark.parametrize('p',[[100,np.nan],[100,0],[100,-2],[100,np.inf],[[1,2],[3,4]]])
def test_invalid_prices_fail_closed(p):
    with pytest.raises(ValueError):core.signal(strategy(),p)


@pytest.mark.parametrize('fast,slow',[(1,126),(70,126),(2.5,126),(10,126.5),(True,126),(10,300)])
def test_invalid_horizons_rejected(fast,slow):
    with pytest.raises(ValueError):core.variance_timing_signal(prices(),fast,slow)


def test_dated_entry_is_immutable_and_asof_lookup_does_not_rewrite_past():
    assert research.DAILY_IDEA_OVERRIDES['2026-10-16']==(
        'variance_ratio','Positive drift with statistically detectable return persistence',
        ((2,126),(4,126),(8,126)))
    assert research.DAILY_IDEA_OVERRIDES['2026-10-18'][2]==((10,126),(20,126),(40,126))
    with pytest.raises(TypeError):research.DAILY_IDEA_OVERRIDES['2026-10-18']=None
    assert research.latest_dated_idea(date(2026,10,16))['family']=='variance_ratio'
    assert research.latest_dated_idea(date(2026,10,18))['family']=='variance_timing'
    pool=research.diversified_idea(date(2026,10,18))['candidates']
    assert len(pool)<=12
    assert len([s for s in pool if s.family=='variance_timing'])==3
    assert len([s for s in research.all_candidates() if s.family=='variance_timing'])==3


def test_holdout_prices_cannot_change_any_training_trial(monkeypatch):
    p=prices()
    candidates=research.daily_idea(date(2026,10,18))['candidates']
    original_backtest=learning.backtest
    calls=[]
    def tracked(s,values):
        calls.append(len(values))
        return original_backtest(s,values)
    monkeypatch.setattr(learning,'backtest',tracked)
    before=learning.walk_forward_optimize(candidates,p)
    cutoff=int(len(p)*core.TRAIN_SHARE)
    changed=p.copy();changed[cutoff:]=p[cutoff-1]*np.exp(np.linspace(0,-.8,len(p)-cutoff))
    after=learning.walk_forward_optimize(candidates,changed)
    assert before==after
    assert calls==[cutoff]*6
    assert before['selection_informative']


def test_pipeline_keeps_sparse_trade_and_oos_boundaries():
    idea=research.daily_idea(date(2026,10,18))
    p=prices()
    result=pipeline.evaluate('SPY',bars(p),idea,'daily',20)
    assert result['out_of_sample']['observations']==len(p)-int(len(p)*.55)
    assert len(result['folds'])==3
    assert result['holdout_entries']>=5
    assert result['robustness']['simulations']==20
    flat=pipeline.evaluate('SPY',bars(np.full(710,100.)),idea,'daily',20)
    assert flat['passed_research_gates'] is False
    assert flat['robustness']['simulations']==0
    assert flat['robustness']['status']=='INSUFFICIENT_HOLDOUT_TRADES'


def test_new_family_starts_without_backfilled_forward_evidence(tmp_path,monkeypatch):
    monkeypatch.delenv('MIDAS_ENV',raising=False)
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'timing-forward.db'))
    store=Storage()
    b=bars(prices())
    assert store.observe_shadow('SPY',b[:500],[strategy()])=={'recorded':1,'resolved':0}
    assert store.observe_shadow('SPY',b[:500],[strategy()])=={'recorded':0,'resolved':0}
    assert store.observe_shadow('SPY',b[:501],[strategy()])=={'recorded':1,'resolved':1}
    leaders=store.shadow_leaders(min_observations=60)
    assert leaders[0]['observations']==1
    assert leaders[0]['eligible_shadow'] is False
