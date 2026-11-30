"""Synthetic-only tests for price-aligned market benchmark comparisons.

No synthetic returns, prices or sample scores can become live research evidence.
"""
from datetime import datetime,timedelta,timezone
import numpy as np
import pytest

from midas.benchmark import align_spy_bars, compare_holdout
from midas.research_score import SCORE_VERSION, WEIGHTS, summarize
from midas.storage import Storage


def synthetic_prices(n=700):
    x=np.arange(n,dtype=float)
    etf=100*np.exp(np.cumsum(.0003+.004*np.sin(x/9)))
    spy=200*np.exp(np.cumsum(.0002+.003*np.cos(x/15)))
    dates=[(datetime(2020,1,1,tzinfo=timezone.utc)+timedelta(days=i)).isoformat()
           for i in range(n)]
    return etf,spy,dates


def test_exact_date_alignment_and_fail_closed_spy_series():
    p,spy,dates=synthetic_prices()
    asset=[{'t':d,'c':v} for d,v in zip(dates,p)]
    reference=[{'t':d,'c':v} for d,v in zip(dates,spy)]
    np.testing.assert_equal(align_spy_bars(asset,reference),spy)
    assert align_spy_bars(asset,reference[1:]) is None
    assert align_spy_bars(asset,reference+[reference[-1]]) is None
    assert align_spy_bars(asset,[{'t':d,'c':-1} for d in dates]) is None


def test_benchmark_diagnostics_use_matching_holdout_costs_and_no_paper_evidence():
    p,spy,_=synthetic_prices()
    # A constant cash signal should lose 8bps less entry cost than the ETF in
    # the historical benchmark comparison. Test fixtures only.
    net=np.zeros(len(p)-1)
    result=compare_holdout(net,p,spy,lower=400)
    assert result['spy_status']=='aligned'
    assert result['scope']=='reused_historical_holdout'
    assert result['independent'] is False
    assert result['execution_authorization'] is False
    assert result['etf']['sessions']==len(net)-400
    ref=p[1:]/p[:-1]-1
    expected=ref[400:].copy()
    expected[0]-=.0008
    assert result['etf']['benchmark_total_return']==pytest.approx(np.prod(1+expected)-1)
    assert result['spy']['sessions']==len(net)-400
    no_spy=compare_holdout(net,p,None,lower=400)
    assert no_spy['spy'] is None
    assert no_spy['spy_status']=='unavailable_not_aligned'


def test_35_percent_alpha_score_rewards_real_benchmark_outperformance():
    assert SCORE_VERSION=='research-score-v3-benchmark-alpha-windows'
    assert sum(WEIGHTS.values())==pytest.approx(1)
    assert WEIGHTS['benchmark_excess']+WEIGHTS['risk_adjusted_excess']==pytest.approx(.35)
    n=1200
    r=np.random.default_rng(17).normal(.0007,.01,n)
    weak={'etf':{'annualized_excess_return':-.10,'information_ratio':-.8,'outperformed':False},
          'spy':{'annualized_excess_return':-.15,'information_ratio':-1.2,'outperformed':False}}
    strong={'etf':{'annualized_excess_return':.11,'information_ratio':1.6,'outperformed':True},
            'spy':{'annualized_excess_return':.12,'information_ratio':1.7,'outperformed':True}}
    better=summarize(r,60,[],True,benchmark=strong)
    worse=summarize(r,60,[],True,benchmark=weak)
    assert better['score']>worse['score']
    assert better['components']['benchmark_excess']==pytest.approx(1)
    assert better['components']['risk_adjusted_excess']==pytest.approx(1)
    assert worse['components']['benchmark_excess']==pytest.approx(0)
    assert worse['score']<=59
    assert better['paper_qualified'] is False
    assert better['independent_holdout'] is False
    unavailable=summarize(r,60,[],True)
    assert unavailable['score']<=39
    assert unavailable['benchmark_evidence_available'] is False


def test_forward_spy_join_uses_only_real_resolved_same_date(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'bench.db'))
    store=Storage()
    stamp='2026-11-02T04:00:00Z'
    now=datetime(2026,11,3,tzinfo=timezone.utc).replace(tzinfo=None).isoformat()
    with store.connect() as db:
        cur=db.cursor()
        for key,symbol,ret,reference in [
            ('SPY:trend:20:80','SPY',.01,.004),
            ('TLT:trend:20:80','TLT',.015,.003),
        ]:
            cur.execute(
                'INSERT INTO strategy_shadows(strategy_key,symbol,bar_time,close_price,signal,created_at,evidence_policy,realized_return,benchmark_return) VALUES (?,?,?,?,?,?,?,?,?)',
                (key,symbol,stamp,100.,1.,now,'delayed-v3',ret,reference))
    results={x['key']:x for x in store.shadow_leaders()}
    assert results['TLT:trend:20:80']['observations']==1
    assert results['TLT:trend:20:80']['excess_spy_total_return']==pytest.approx(.015-.004)
    assert results['TLT:trend:20:80']['excess_total_return']==pytest.approx(.015-.003)
    assert results['TLT:trend:20:80']['spy_coverage_sessions']==1
    with store.connect() as db:
        db.execute("DELETE FROM strategy_shadows WHERE symbol='SPY'")
    without_spy={x['key']:x for x in store.shadow_leaders()}
    assert without_spy['TLT:trend:20:80']['excess_spy_total_return'] is None
    assert without_spy['TLT:trend:20:80']['beats_spy'] is None
    assert without_spy['TLT:trend:20:80']['eligible_shadow'] is False


def test_forward_exposure_distinguishes_cash_active_and_pending(tmp_path, monkeypatch):
    monkeypatch.delenv('TIDB_HOST', raising=False)
    monkeypatch.setenv('MIDAS_ENV', 'development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH', str(tmp_path/'exposure.db'))
    store = Storage()
    key = 'SPY:trend:20:80'
    with store.connect() as db:
        for day, signal, ret, benchmark in [(2, 0., 0., .01), (3, 1., 0., .0016), (4, 1., None, None)]:
            db.cursor().execute(
                'INSERT INTO strategy_shadows(strategy_key,symbol,bar_time,close_price,signal,created_at,evidence_policy,realized_return,benchmark_return) VALUES (?,?,?,?,?,?,?,?,?)',
                (key, 'SPY', f'2026-11-{day:02}T04:00:00Z', 100., signal,
                 '2026-11-04T00:00:00', 'delayed-v3', ret, benchmark))
    row = store.shadow_leaders()[0]
    assert row['return'] == 0.
    assert row['observations'] == 2
    assert row['active_sessions'] == 1
    assert row['cash_sessions'] == 1
    assert row['pending_outcomes'] == 1
    assert not row['eligible_shadow']
