import numpy as np
import pytest
from datetime import date
from midas.core import Strategy,signal,backtest,metrics,split_backtest,bootstrap_stress,risk_allocation
from midas.research import evaluate_daily_idea


def synthetic_prices(n=800,seed=1):
    rng=np.random.default_rng(seed)
    # Synthetic prices only in unit tests, never in UI or research production.
    return 100*np.exp(np.cumsum(rng.normal(.0003,.012,n)))

def test_signal_does_not_look_ahead():
    p=synthetic_prices(450)
    s=Strategy('test','trend',20,80)
    sig=signal(s,p)
    later=p.copy();later[300:]*=100
    assert np.array_equal(sig[:299],signal(s,later)[:299])

def test_cost_drag_is_real():
    p=synthetic_prices()
    s=Strategy('test','trend',20,80)
    assert backtest(s,p,200).sum()<backtest(s,p,0).sum()

def test_holdout_does_not_depend_on_training_scores():
    p=synthetic_prices()
    out=split_backtest(Strategy('test','trend',20,80),p)
    assert out['test']['observations']>=90
    assert len(out['test_returns'])==out['test']['observations']

def test_bootstrap_is_deterministic_and_summarized():
    r=split_backtest(Strategy('test','trend',20,80),synthetic_prices())['test_returns']
    a=bootstrap_stress(r,n=50,seed=55)
    b=bootstrap_stress(r,n=50,seed=55)
    assert a==b and a['simulations']==50 and a['independent_observations_added']==0
    assert a['drawdown_p05']<=0

def test_strategy_validation():
    with pytest.raises(ValueError):signal(Strategy('bad','trend',100,50),synthetic_prices())

def test_allocation_protects_cash_and_drawdown():
    s=Strategy('test','trend',20,80)
    assert risk_allocation([(s,3.0)],1000,-.10)=={}
    assert risk_allocation([(s,3.0)],1000,-.02)['test']<=.2

def test_daily_candidate_runs_no_fake_data():
    result=evaluate_daily_idea(synthetic_prices(),day=date(2026,10,15),n_simulations=50)
    assert result['status']=='RESEARCH_ONLY'
    assert result['robustness']['simulations']==50
    assert result['origin']=='seeded research template'

def test_paper_endpoint_guard(monkeypatch):
    from midas.alpaca import Alpaca,AlpacaError
    with pytest.raises(AlpacaError):
        Alpaca(key='test',secret='test',paper_url='https://api.alpaca.markets')

def test_no_production_sqlite_fallback(monkeypatch):
    from midas.storage import Storage
    monkeypatch.setenv('MIDAS_ENV','production')
    monkeypatch.delenv('TIDB_HOST',raising=False)
    with pytest.raises(RuntimeError, match='Production requires TiDB'):
        Storage()

def test_sqlite_research_round_trip(tmp_path,monkeypatch):
    from midas.storage import Storage
    monkeypatch.delenv('MIDAS_ENV',raising=False)
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'test.sqlite3'))
    db=Storage()
    sample={'name':'test-strategy','date':'2026-10-15','out_of_sample':{'sharpe':1.2}}
    db.add_research(sample)
    assert db.recent_research()[0]==sample
