"""Synthetic mechanics checks, not evidence of historical profitability."""
from datetime import date, datetime, timedelta, timezone
import numpy as np
import pytest
from midas import core, learning, pipeline, research
from midas.storage import Storage


def strategy(hold=3):
    return core.Strategy('Shock', 'shock_reversal', hold, 60)


def from_returns(changes):
    return 100*np.exp(np.r_[0.,np.cumsum(changes)])


def fixture(shocks=None, n=710):
    # Nondegenerate stationary baseline, with deliberately isolated events.
    changes=np.tile([-.003,-.001,.001,.003],int(np.ceil(n/4)))[:n-1]
    for i,value in (shocks or {}).items():
        changes[i-1]=value  # Event is observed at close i.
    return from_returns(changes)


def bars(p):
    start=datetime(2022,1,1,tzinfo=timezone.utc)
    return [{'t':(start+timedelta(days=i)).isoformat(),'c':float(v)} for i,v in enumerate(p)]


def reference(p,hold,window):
    """Independent list-based oracle, scheduling exits in close coordinates."""
    changes=[float(np.log(p[i])-np.log(p[i-1])) for i in range(1,len(p))]
    out=[0.]*len(p)
    next_allowed=window+1
    for t in range(window+1,len(p)):
        if t<next_allowed:
            continue
        prior=sorted(changes[t-window-1:t-1])
        median=(prior[window//2-1]+prior[window//2])/2
        absolute=sorted(abs(x-median) for x in prior)
        mad=(absolute[window//2-1]+absolute[window//2])/2
        threshold=median-2.5*1.482602218505602*mad
        if mad>1e-12 and changes[t-1]<min(0.,threshold):
            for close in range(t,min(t+hold,len(p))):
                out[close]=1.
            next_allowed=t+hold+1  # Flat exit close cannot reopen.
    return np.array(out)


@pytest.mark.parametrize('hold',[1,3,5])
def test_holding_period_and_forced_flat_exit(hold):
    p=fixture({100:-.06})
    positions=core.signal(strategy(hold),p)
    assert np.flatnonzero(positions).tolist()==list(range(100,100+hold))
    assert not positions[:61].any()


@pytest.mark.parametrize('hold',[1,3,5])
def test_independent_event_oracle(hold):
    p=fixture({61:-.08,62:-.09,64:-.08,150:-.06,160:.08,300:-.08,301:-.10})
    assert np.array_equal(core.signal(strategy(hold),p),reference(p,hold,60))


def test_baseline_excludes_current_shock_and_same_bar_loss_is_not_earned():
    p=fixture({61:-.25})
    positions=core.signal(strategy(),p)
    assert positions[61]==1  # The current outlier cannot inflate its own MAD.
    net=core.backtest(strategy(),p,cost_bps=0)
    assert net[60]==0
    assert net[61]==pytest.approx(p[62]/p[61]-1)
    assert np.allclose(net,positions[:-1]*(p[1:]/p[:-1]-1))


def test_overlapping_events_do_not_extend_holding_or_reenter_at_exit():
    p=fixture({100:-.06,101:-.07,103:-.08,104:-.09})
    positions=core.signal(strategy(),p)
    assert positions[100:108].tolist()==[1,1,1,0,1,1,1,0]


@pytest.mark.parametrize('hold',[1,3,5])
def test_prefix_causality_and_price_scale_invariance(hold):
    p=fixture({61:-.06,140:-.08,300:-.04})
    s=strategy(hold)
    full=core.signal(s,p)
    assert np.array_equal(full,core.signal(s,p*.01))
    for cutoff in [60,61,62,142,301,450]:
        assert np.array_equal(full[:cutoff],core.signal(s,p[:cutoff]))
        changed=p.copy();changed[cutoff:]*=2
        assert np.array_equal(full[:cutoff],core.signal(s,changed)[:cutoff])
    assert set(full)<={0.,1.}


def test_no_positive_shock_trade_and_no_trade_without_reference_variation():
    assert not core.signal(strategy(),fixture({100:.10})).any()
    for p in [np.full(400,100.),from_returns(np.r_[np.zeros(99),-.10,np.zeros(299)])]:
        assert not core.signal(strategy(),p).any()


@pytest.mark.parametrize('p',[[100,np.nan],[100,0],[100,-1],[100,np.inf],[[100,101],[102,103]]])
def test_invalid_prices_rejected(p):
    with pytest.raises(ValueError):
        core.signal(strategy(),p)


@pytest.mark.parametrize('hold,window',[(0,60),(60,60),(1,20),(1.5,60),(1,60.5),(True,60)])
def test_invalid_horizons_rejected(hold,window):
    with pytest.raises(ValueError):
        core.shock_reversal_signal(fixture(),hold,window)


def test_registry_is_append_only_and_latest_idea_reaches_bounded_pool():
    previous=('variance_ratio','Positive drift with statistically detectable return persistence',
              ((2,126),(4,126),(8,126)))
    assert research.DAILY_IDEA_OVERRIDES['2026-10-16']==previous
    assert research.DAILY_IDEA_OVERRIDES['2026-10-17'][2]==((1,60),(3,60),(5,60))
    with pytest.raises(TypeError):
        research.DAILY_IDEA_OVERRIDES['2026-10-17']=previous
    assert research.latest_dated_idea(date(2026,10,16))['family']=='variance_ratio'
    assert research.latest_dated_idea(date(2026,10,17))['family']=='shock_reversal'
    pool=research.diversified_idea(date(2026,10,17))['candidates']
    assert len(pool)<=12
    assert {(s.fast,s.slow) for s in pool if s.family=='shock_reversal'}=={(1,60),(3,60),(5,60)}
    assert len([s for s in research.all_candidates() if s.family=='shock_reversal'])==3


def test_holdout_cannot_change_training_selection_or_any_trial():
    p=fixture({i:-.04 for i in range(80,710,23)})
    candidates=research.daily_idea(date(2026,10,17))['candidates']
    before=learning.walk_forward_optimize(candidates,p)
    cutoff=int(len(p)*core.TRAIN_SHARE)
    changed=p.copy();changed[cutoff:]=p[cutoff-1]*np.exp(np.linspace(0,-1.2,len(p)-cutoff))
    after=learning.walk_forward_optimize(candidates,changed)
    assert before==after
    assert before['selection_informative']
    assert before['training_prices']==cutoff
    evaluated=pipeline.evaluate('SPY',bars(p),research.daily_idea(date(2026,10,17)),'daily',20)
    assert evaluated['holdout_entries']>=5
    assert evaluated['robustness']['simulations']==20


def test_new_family_has_no_backfilled_forward_sessions(tmp_path,monkeypatch):
    monkeypatch.delenv('MIDAS_ENV',raising=False)
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'forward.db'))
    store=Storage()
    b=bars(fixture({250:-.05}))
    assert store.observe_shadow('SPY',b[:400],[strategy()])=={'recorded':1,'resolved':0}
    assert store.observe_shadow('SPY',b[:400],[strategy()])=={'recorded':0,'resolved':0}
    assert store.observe_shadow('SPY',b[:401],[strategy()])=={'recorded':1,'resolved':1}
    leaders=store.shadow_leaders(min_observations=60)
    assert leaders[0]['observations']==1
    assert leaders[0]['eligible_shadow'] is False


def test_round_trip_cost_is_not_omitted():
    p=fixture({100:-.05})
    gross=core.backtest(strategy(),p,cost_bps=0)
    net=core.backtest(strategy(),p,cost_bps=8)
    assert float((gross-net).sum())==pytest.approx(.0016)
