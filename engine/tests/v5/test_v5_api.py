from datetime import datetime, timezone
import ast
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from midas.v5 import etf_runtime as rt, jobs


@pytest.fixture
def client(store, monkeypatch):
    monkeypatch.setenv('MIDAS_API_TOKEN', 'secret')
    monkeypatch.setenv('MIDAS_LOCAL_VALIDATION', 'true')
    from midas.api import app
    return TestClient(app)


HEAD = {'x-midas-token': 'secret'}


def test_every_v5_route_needs_the_token(client):
    for path in ('overview', 'laboratory', 'relationships', 'market/SPY', 'thesis/x'):
        assert client.get('/v1/v5/'+path).status_code == 401


def test_empty_state_is_valid_and_not_invented(client):
    x = client.get('/v1/v5/overview', headers=HEAD).json()
    assert x['etf'] is None and x['thesis'] is None and x['feed'] == []
    lab = client.get('/v1/v5/laboratory', headers=HEAD).json()
    assert lab['report'] is None and lab['total_trials'] > 200
    rel = client.get('/v1/v5/relationships', headers=HEAD).json()
    assert rel['tested'] == len(rel['rows']) > 50 and not rel['tiers'].get('supported') and rel['discoveries'] == []
    assert client.get('/v1/v5/market/SPY', headers=HEAD).status_code == 404
    assert client.get('/v1/v5/market/../x', headers=HEAD).status_code in (400, 404)


def test_recorded_state_is_served_with_markers(client, store, market):
    for n in (701, 702):
        day = market['SPY'][n-1]['t'][:10]
        cal = [{'date': r['t'][:10], 'open': '09:30', 'close': '16:00'} for r in market['SPY'][n-8:n]]
        rt.run_step(store, None, cal, datetime.fromisoformat(day).replace(hour=22, tzinfo=timezone.utc), {s: r[:n] for s, r in market.items()})
    x = client.get('/v1/v5/overview', headers=HEAD).json()['etf']
    assert set(x['portfolios']) == set(rt.PORTFOLIOS) and not x['promotion']['eligible_for_review']
    m = client.get('/v1/v5/market/SPY', headers=HEAD).json()
    assert {k['portfolio'] for k in m['markers']} == set(rt.PORTFOLIOS)


def test_kill_switch(monkeypatch):
    monkeypatch.setenv('MIDAS_V5_ENABLED', 'false')
    assert jobs.tick(None, None, []) == [{'job': 'v5', 'status': 'disabled'}]


def test_v5_package_cannot_reach_order_functions():
    banned = {'paper_order', 'paper_limit_order', 'cancel_paper_order', 'paper_cycle', 'claim_paper_intent'}
    for f in Path(rt.__file__).parent.glob('*.py'):
        names = {n.attr for n in ast.walk(ast.parse(f.read_text())) if isinstance(n, ast.Attribute)} | {
            a.name for n in ast.walk(ast.parse(f.read_text())) if isinstance(n, ast.ImportFrom) for a in n.names}
        assert not names & banned, f.name


def test_exposure_matching_removes_the_credit_for_holding_cash():
    from midas.v5.presentation import exposure_matched
    days = ['a', 'b', 'c']
    spy = {'history': [{'session': d, 'equity': e} for d, e in zip(days, (100, 90, 81))]}
    fund = {'history': [{'session': d, 'equity': e, 'invested': .2} for d, e in zip(days, (100, 98, 96.04))]}
    x = exposure_matched(fund, spy)
    assert x['return'] == pytest.approx(-.0396) and x['excess'] == pytest.approx(0)


def test_a_recovered_crash_still_fails_the_drawdown_check():
    from midas.v5 import ledger as book
    from midas.v5.presentation import promotion
    def made(name, path):
        l = book.empty(name, 10_000.)
        l['history'] = [{'session': f'2026-01-{i:03}', 'equity': e} for i, e in enumerate(path)]
        l['equity'], l['peak'] = path[-1], max(path)
        return l
    flat = made('control', [10_000.]*70)
    crash = made('model', [10_000.]*30+[7_500.]*10+[11_000.]*30)
    x = promotion(crash, flat)
    assert [c['passed'] for c in x['checks']] == [True, True, False] and not x['eligible_for_review']
    tiny = promotion(made('model', [10_000.]*69+[10_000.0001]), flat)
    assert tiny['checks'][1]['passed'] is False
