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
    for path in ('overview', 'laboratory', 'relationships', 'market/SPY', 'thesis/x', 'signals', 'balance', 'quant', 'quant/SPY'):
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


def test_new_fund_routes_are_honest_when_empty(client):
    x = client.get('/v1/v5/signals', headers=HEAD).json()
    assert len(x['sources']) == 8 and all(s['status'] == 'not_reported' for s in x['sources']), 'a source that never answered is not called working'
    assert x['connections']['companies'] == [] and x['large']['recent'] == [] and x['study']['large']['real']['cases'] > 2000
    assert client.get('/v1/v5/balance', headers=HEAD).status_code == 404
    assert client.get('/v1/v5/overview', headers=HEAD).json()['funds']['adaptive'] is None


def test_risk_shares_add_up_and_follow_the_holdings(client, store, market):
    from midas.v5 import funds
    for s, rows in market.items():
        store.set_state(rt.MARKET+s, {'dates': [r['t'][:10] for r in rows], 'close': [r['c'] for r in rows]})
    x = client.get('/v1/v5/balance', headers=HEAD).json()
    assert x['risk'] is None and x['days'] <= 252, 'no holdings, so no share of risk'
    held = {s: {'value': 2000., 'price': 1., 'basis': 2000.} for s in ('SPY', 'TLT')}
    store.set_state(funds.STATE+'quant', {'last_session': 'x', 'ledger': {'equity': 10_000., 'cash': 6000., 'holdings': held}})
    x = client.get('/v1/v5/balance', headers=HEAD).json()
    assert sum(x['risk']) == pytest.approx(1, abs=1e-3) and x['weights'] == [.2, 0, 0, .2, 0]
    assert x['fund_volatility'] <= x['undiversified'] and x['correlation'][0][0] == pytest.approx(1)


def test_connections_describe_timing_and_claim_nothing(store):
    from midas.v5 import thesis_runtime as alt, views
    row = lambda i, source, acted, public: {'id': i, 'source': source, 'acted': acted, 'public': public, 'amount': 1e6, 'distress': False, 'items': [], 'materiality': .01, 'people': [], 'award': None, 'session': public, 'url': None}
    lab = alt.initial()
    lab['last_session'] = '2026-12-18'
    lab['companies'] = {'AAA': [row('a', 'SEC Form 4', '2026-12-01', '2026-12-03'), row('b', 'USAspending', '2026-12-05', '2026-12-10')], 'BBB': [row('c', 'SEC Form 4', '2026-12-01', '2026-12-03')], 'OLD': [row('d', 'SEC Form 4', '2026-01-01', '2026-01-03'), row('e', 'USAspending', '2026-01-02', '2026-01-04')]}
    store.set_state(alt.STATE, lab)
    x = views.connections(store)
    assert [c['symbol'] for c in x['companies']] == ['AAA'] and x['singles'] == 1
    tie = x['companies'][0]['ties'][0]
    assert {tie['a'], tie['b']} == {'a', 'b'} and tie['tier'] == 'unproven'


def test_health_reports_memory_without_a_token(client):
    x = client.get('/health').json()
    assert x['version'] == '5.1.0' and x['memory_mb']['now'] <= x['memory_mb']['peak']
    assert not {'equity', 'positions', 'funds'} & set(x)


def test_health_names_the_research_step_that_failed_without_its_message():
    from midas.api import public_reason
    job = {'result': {'errors': ['Macro refresh: ReadTimeout', 'Market matching SPY: ValueError: see https://example.com/?key=secret',
                                 'Shadow QQQ: account 12345 refused', 'https://example.com/?key=secret']}}
    assert public_reason(job) == 'Macro refresh: ReadTimeout, Market matching: ValueError, Shadow'
    assert public_reason({'result': {'errors': ['key=secret']}}) == 'see the system page'
    assert public_reason({'result': {'error_type': 'KeyError'}}) == 'KeyError'
    assert public_reason({'result': None}) == 'see the system page'


def test_health_names_the_last_saved_close_and_the_failing_step(client, store):
    assert client.get('/health').json()['closes_saved'] == {'alternative_data': None, 'balanced_etf': None, 'adaptive_quant': None}
    for key, status, result in (('v5:fund:alternative:2026-12-23:2116', 'completed', {}), ('v5:fund:alternative:2026-12-24:2116', 'completed', {}), ('v5:fund:quant:2026-12-24:2116', 'failed', {'error_type': 'TimeoutError'}),
                                ('v5:fund:quantum:2026-12-31:2116', 'completed', {}), ('v5:quant:2026-12-23:2030', 'completed', {}), ('v5:thesis:2026-12-24:2116', 'failed', {'error': 'cash 9,900 at https://example.com?key=1'})):
        assert store.claim_job(key); store.complete_job(key, status, result)
    x = client.get('/health').json()
    assert x['closes_saved'] == {'alternative_data': '2026-12-24', 'balanced_etf': None, 'adaptive_quant': '2026-12-23'}
    assert {'step': 'v5:thesis:2026-12-24:2116', 'status': 'failed', 'reason': 'see the system page'} in x['failing'] and 'example.com' not in str(x), 'messages stay private'


def test_every_trial_is_logged_once():
    from midas.v5 import research_log as log
    ids = [t['id'] for t in log.TRIALS]
    assert len(ids) == len(set(ids)) and {'Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'A1', 'A2'} <= set(ids)
    assert all(t['result'] and t['decision'] and t['variants'] >= 0 for t in log.TRIALS)
