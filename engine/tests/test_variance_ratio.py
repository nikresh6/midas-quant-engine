"""Synthetic fixtures verify mechanics, never establish a profitable edge."""
from datetime import date, datetime, timedelta, timezone
from test_pipeline import observe
from fractions import Fraction
import numpy as np
import pytest
from midas import core, pipeline, research, paper
from midas.core import Strategy, signal, variance_ratio_statistic
from midas.storage import Storage


def prices(n=652):
    return 100 * np.exp(np.cumsum(np.random.default_rng(71).normal(.0005, .009, n)))


def bars(p):
    from test_pipeline import make_bars
    return [dict(b,c=float(v)) for b,v in zip(make_bars(len(p)),p)]


def strategy(q=4):
    return Strategy('Persistence', 'variance_ratio', q, 126)


def test_variance_ratio_matches_independent_exact_arithmetic():
    # Integer log increments allow a rational oracle without the implementation's
    # vectorized log-level differences or floating-point centering.
    increments = [1, 3, 5, 2, -1, -3, -2, 0, 2, 4, 3, 1]
    n, q = len(increments), 3
    mu = Fraction(sum(increments), n)
    centered = [Fraction(v) - mu for v in increments]
    ss = sum(v*v for v in centered)
    aggregates = [sum(centered[i:i+q]) for i in range(n-q+1)]
    denominator = q * (n-q+1) * (1-Fraction(q, n))
    expected_vr = sum(v*v for v in aggregates) / denominator / (ss/(n-1))
    expected_var = sum((2*(1-Fraction(j, q)))**2 *
                       sum(centered[i]**2 * centered[i-j]**2 for i in range(j, n)) / ss**2
                       for j in range(1, q))
    p = 100 * np.exp(np.r_[0., np.cumsum(increments)] * .001)
    vr, z, drift = variance_ratio_statistic(p, q)
    assert vr == pytest.approx(float(expected_vr), abs=1e-11)
    assert z == pytest.approx((float(expected_vr)-1)/float(expected_var)**.5, abs=1e-11)
    assert drift == pytest.approx(float(mu)*.001)


@pytest.mark.parametrize('p', [np.ones(126)*100, 100*np.exp(np.arange(126)*.001)])
def test_degenerate_windows_remain_cash(p):
    _, z, _ = variance_ratio_statistic(p, 4)
    assert z == 0
    assert signal(strategy(), p)[-1] == 0


@pytest.mark.parametrize('p,q', [([1,2,3,4],1), ([1,2,3,4],3), ([1,2,3,4],2.5),
                               ([1,2,3,4],True), ([1,0,3,4],2),
                               ([1,np.nan,3,4],2), ([[1,2],[3,4]],2)])
def test_invalid_statistic_inputs_rejected(p,q):
    with pytest.raises(ValueError):
        variance_ratio_statistic(p,q)


def test_family_validates_aggregation_horizon():
    for q, slow in [(1,126), (40,126)]:
        with pytest.raises(ValueError):
            signal(Strategy('bad','variance_ratio',q,slow),prices())


def test_positive_persistence_required_not_merely_positive_drift():
    smooth = .001 + .003*np.sin(np.arange(125)/9)
    persistent = 100*np.exp(np.r_[0., np.cumsum(smooth)])
    negative = 100*np.exp(np.r_[0., np.cumsum(smooth-.004)])
    alternating = 100*np.exp(np.r_[0.,np.cumsum(.001+.004*(-1.)**np.arange(125))])
    assert signal(strategy(),persistent)[-1] == 1
    assert signal(strategy(),negative)[-1] == 0
    assert signal(strategy(),alternating)[-1] == 0


@pytest.mark.parametrize('q',[2,4,8])
def test_signal_causal_scale_invariant_and_warmed_up(q):
    p = prices(450)
    s = strategy(q)
    positions = signal(s,p)
    assert not positions[:125].any()
    assert np.array_equal(positions,signal(s,p*100))
    for cutoff in (126,200,301):
        assert np.array_equal(positions[:cutoff],signal(s,p[:cutoff]))
        changed=p.copy();changed[cutoff:]*=10
        assert np.array_equal(positions[:cutoff],signal(s,changed)[:cutoff])
    assert set(positions) <= {0.,1.}


def test_new_signal_cannot_earn_the_same_bar_move():
    p=100*np.exp(np.r_[0.,np.cumsum(.001+.003*np.sin(np.arange(449)/9))])
    s=strategy()
    positions=signal(s,p)
    result=core.backtest(s,p,cost_bps=0)
    assert np.allclose(result,positions[:-1]*(p[1:]/p[:-1]-1))
    transitions=np.flatnonzero(np.diff(positions)==1)+1
    assert len(transitions)>0
    assert np.all(result[transitions-1]==0)


def test_dated_hypothesis_is_immutable_and_does_not_replace_rotation():
    idea=research.daily_idea(date(2026,10,16))
    assert idea['family']=='variance_ratio'
    assert [(s.fast,s.slow) for s in idea['candidates']]==[(2,126),(4,126),(8,126)]
    with pytest.raises(TypeError):
        research.DAILY_IDEA_OVERRIDES['2026-10-16']=('trend','replacement',())
    old=date(2026,10,15)
    assert research.daily_idea(old)['family']==research.STRATEGY_IDEAS[old.toordinal()%5][0]
    assert len([s for s in research.all_candidates() if s.family=='variance_ratio'])==3


def test_training_calls_receive_only_first_55_percent(monkeypatch):
    real_backtest=core.backtest
    observed=[]
    def tracked(s,p,cost_bps=8):
        observed.append(len(p))
        return real_backtest(s,p,cost_bps)
    monkeypatch.setattr(core,'backtest',tracked)
    p=prices()
    core.training_result(strategy(),p)
    assert observed==[int(len(p)*.55)]
    for method in (core.training_result,core.split_backtest):
        with pytest.raises(ValueError,match='55%'):
            method(strategy(),p,train_share=.70)


def test_holdout_changes_cannot_select_a_different_candidate():
    p=prices()
    boundary=int(len(p)*.55)
    changed=p.copy()
    changed[boundary:]=p[boundary-1]*np.exp(np.linspace(0,-.8,len(p)-boundary))
    idea=research.daily_idea(date(2026,10,16))
    before=pipeline.evaluate('SPY',bars(p),idea,'daily',20)
    after=pipeline.evaluate('SPY',bars(changed),idea,'daily',20)
    for field in ('strategy_key','selection_score_train','train'):
        assert before[field]==after[field]
    # The old returns-length cutoff omitted a return for this 652-price fixture.
    assert before['out_of_sample']['observations']==len(p)-boundary
    assert sum(f['observations'] for f in before['folds'])==len(p)-boundary
    chosen=next(s for s in idea['candidates'] if s.fast==before['fast'])
    split=core.split_backtest(chosen,p)
    assert before['out_of_sample']==split['test']
    a=research.evaluate_daily_idea(p,date(2026,10,16),20)
    b=research.evaluate_daily_idea(changed,date(2026,10,16),20)
    assert a['name']==b['name'] and a['train']==b['train']
    assert a['origin']=='dated research hypothesis'


def test_new_family_must_accumulate_independent_forward_observations(tmp_path,monkeypatch):
    monkeypatch.delenv('MIDAS_ENV',raising=False)
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'forward.db'))
    store=Storage()
    b=bars(prices(600))
    assert observe(store,b[:500],[strategy()])['resolved']==0
    assert observe(store,b[:500],[strategy()])['recorded']==0
    assert observe(store,b[:501],[strategy()])['resolved']==0
    for end in range(502,561):
        assert observe(store,b[:end],[strategy()])['resolved']==1
    leaders=store.shadow_leaders(min_observations=60)
    assert leaders[0]['observations']==59
    assert leaders[0]['eligible_shadow'] is False


@pytest.mark.parametrize('first,second',[('false','false'),('true','false'),('false','true')])
def test_both_paper_opt_ins_required_without_broker_access(monkeypatch,first,second):
    monkeypatch.setenv('MIDAS_PAPER_ORDERS_ENABLED',first)
    monkeypatch.setenv('MIDAS_AUTO_PAPER_ENABLED',second)
    def forbidden():
        pytest.fail('Broker must not be constructed without both paper flags')
    monkeypatch.setattr(paper,'Alpaca',forbidden)
    assert paper.paper_cycle()['status']=='disabled'


def test_eight_and_ten_percent_drawdown_rules():
    s=strategy()
    full=core.risk_allocation([(s,1)],1000,-.079)[s.name]
    assert core.risk_allocation([(s,1)],1000,-.08)[s.name]==full/2
    assert core.risk_allocation([(s,1)],1000,-.10)=={}


@pytest.mark.parametrize('configured',['9000','200'])
def test_paper_cap_configuration_never_bypasses_reconciliation_block(monkeypatch,configured):
    # A nominal allocation cap alone is not proof that the broker's fills,
    # realized P&L and cash transfers belong to MiDAS. No order is allowed.
    class Broker:
        def __init__(self):
            raise AssertionError('No broker access while paper accounting is blocked')
    class Store:
        def get_state(self,key):
            assert key=='paper-execution:approval:v1'
            return None  # Cap and opt-ins cannot substitute for reviewed approval.
    monkeypatch.setattr(paper,'Alpaca',Broker)
    monkeypatch.setattr(paper,'Storage',Store)
    monkeypatch.setenv('MIDAS_PAPER_ORDERS_ENABLED','true')
    monkeypatch.setenv('MIDAS_AUTO_PAPER_ENABLED','true')
    monkeypatch.setenv('MIDAS_PAPER_CAPITAL_USD',configured)
    monkeypatch.delenv('MIDAS_PAPER_KILL_SWITCH',raising=False)
    result=paper.paper_cycle(datetime(2026,10,16,16,tzinfo=timezone.utc))
    assert result['status']=='blocked'
    assert 'reconciliation' in result['reason']


def test_daily_finalist_still_gets_10000_simulations(monkeypatch):
    calls=[]
    class Broker:
        def daily_bars(self,symbols,days): return {s:[] for s in symbols}
    class Store:
        def observe_shadow(self,*args,**kwargs): return {'recorded':0,'resolved':0}
        def add_research(self,result): pass
        def add_experiment(self,period,result): pass
        def shadow_leaders(self,min_observations,limit):
            assert min_observations==60
            return []
        def set_state(self,*args): pass
        def get_state(self,*args): return None
        def event(self,*args): pass
    def evaluated(symbol,data,idea,timeframe,simulations):
        calls.append((symbol,simulations))
        return {'symbol':symbol,'strategy_key':symbol+':variance_ratio:2:126',
                'selection_informative':True,
                'gates':{'min_holdout_trades':True},
                'passed_research_gates':False,
                'robustness':{'sharpe_p05':-1,'simulations':simulations}}
    monkeypatch.setattr(pipeline,'Alpaca',Broker)
    monkeypatch.setattr(pipeline,'Storage',Store)
    monkeypatch.setattr(pipeline,'evaluate',evaluated)
    monkeypatch.setattr(pipeline,'daily_history',lambda broker,store,symbols,now: {s:[] for s in symbols})
    pipeline.run_research('daily',datetime(2026,10,16,16,tzinfo=timezone.utc))
    assert [n for _,n in calls]==[200]*5+[10000]


@pytest.mark.parametrize('constant',[0.,-.000031,.000031])
def test_constant_return_sharpe_does_not_amplify_roundoff(constant):
    result=core.metrics(np.full(428,constant))
    assert result['volatility']==0
    assert result['sharpe']==0  # Undefined Sharpe represented by neutral convention.
    if constant < 0:
        assert result['total_return']<0


def test_cash_bootstrap_stays_finite_and_fails_positive_sharpe_gate():
    result=core.bootstrap_stress(np.zeros(428),n=100)
    assert result['sharpe_p05']==result['sharpe_mean']==0
    assert result['cagr_p05']<0

