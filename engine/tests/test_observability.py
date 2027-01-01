from datetime import datetime, timezone, timedelta
import pytest
from midas import pipeline
from midas.core import Strategy
from midas.storage import Storage
from midas.diagnostics import research_health
from test_pipeline import setup_store, make_bars, observe
from test_learning import prices
from midas.learning import walk_forward_optimize


def test_pending_forward_strategy_visible_without_invented_return(tmp_path, monkeypatch):
    store = setup_store(tmp_path, monkeypatch)
    candidates = [Strategy('Trend', 'trend', 10, 60)]
    observe(store,make_bars(500),candidates)
    leaders = store.shadow_leaders()
    assert len(leaders) == 1
    assert leaders[0]['observations'] == 0
    assert leaders[0]['return'] is None
    assert leaders[0]['max_drawdown'] is None
    assert not leaders[0]['eligible_shadow']
    catalog = store.strategy_dashboard(['SPY', 'QQQ'], candidates)
    assert len(catalog) == 2
    assert catalog[0]['forward']['observations'] == 0
    assert catalog[1]['forward'] is None


def test_catchup_only_resolves_preexisting_signals(tmp_path, monkeypatch):
    store = setup_store(tmp_path, monkeypatch)
    candidates = [Strategy('Trend', 'trend', 10, 60)]
    bars = make_bars(500)
    observe(store,bars,candidates)
    result = observe(store,make_bars(502),candidates,record_signals=False)
    assert result == {'recorded': 0, 'resolved': 1}
    again = observe(store,make_bars(503),candidates,record_signals=False)
    assert again == {'recorded': 0, 'resolved': 0}
    assert store.shadow_leaders()[0]['observations'] == 1


def test_catalog_does_not_copy_winner_holdout_to_other_trials(tmp_path, monkeypatch):
    store = setup_store(tmp_path, monkeypatch)
    candidates = [Strategy('Fast', 'trend', 10, 60), Strategy('Slow', 'trend', 20, 80)]
    opt = walk_forward_optimize(candidates, prices())
    raw = {k:v for k,v in opt.items() if k != 'selected'}
    for period, ret in [('daily', .1), ('hourly', .2)]:
        result = {'strategy_key':'SPY:trend:10:60', 'name':'Fast', 'symbol':'SPY',
                  'period':period, 'asof':'2026-10-16T20:00:00Z', 'optimization':raw,
                  'out_of_sample':{'total_return':ret}}
        store.add_experiment(period, result)
        store.add_research(result)
    catalog = store.strategy_dashboard(['SPY'], candidates)
    assert catalog[0]['evaluations']['daily']['out_of_sample']['total_return'] == .1
    assert catalog[0]['evaluations']['hourly']['out_of_sample']['total_return'] == .2
    assert catalog[1]['evaluations']['daily']['out_of_sample'] is None
    assert catalog[1]['evaluations']['daily']['trial']['family'] == 'trend'
    # An older selected holdout must not be attached to a newer training trial.
    result['asof'] = '2026-10-19T20:00:00Z'
    store.add_experiment('hourly', result)
    catalog = store.strategy_dashboard(['SPY'], candidates)
    assert catalog[0]['evaluations']['hourly']['out_of_sample'] is None


def test_scheduler_health_distinguishes_liveness_from_job_execution(tmp_path, monkeypatch):
    store = setup_store(tmp_path, monkeypatch)
    now = datetime(2026,10,19,17,tzinfo=timezone.utc)
    assert research_health(store, now)['status'] == 'unverified'
    store.set_state('scheduler_heartbeat', {'started_at':(now-timedelta(minutes=21)).isoformat()})
    assert research_health(store, now)['status'] == 'stale'
    store.set_state('scheduler_heartbeat', {'started_at':now.isoformat()})
    assert research_health(store, now)['status'] == 'healthy'
    assert store.claim_job('research:daily:20261016')
    store.complete_job('research:daily:20261016','failed',{'error':'test-only failure'})
    assert research_health(store, now)['status'] == 'degraded'
    assert research_health(store, now)['failed_periods'] == ['research:daily:20261016']


def test_weekend_does_not_raise_stale_heartbeat(tmp_path, monkeypatch):
    store = setup_store(tmp_path, monkeypatch)
    store.set_state('scheduler_heartbeat', {'started_at':'2026-10-16T21:00:00+00:00'})
    assert research_health(store, datetime(2026,10,18,17,tzinfo=timezone.utc))['status'] == 'outside_window'


def test_monday_recovers_friday_daily_once_without_forward_backfill(tmp_path, monkeypatch):
    store = setup_store(tmp_path, monkeypatch)
    # The production upgrade retained this completed legacy job. It must not
    # suppress the v3 computation that creates evidence, stress tasks and twins.
    legacy = 'research:daily:20261016:close'
    assert store.claim_job(legacy)
    store.complete_job(legacy, 'completed', {'scored':5, 'version':'legacy'})
    monkeypatch.setattr(pipeline, 'Storage', lambda:store)
    calls = []
    def research(period, now, **kwargs):
        calls.append((period, kwargs))
        return {'scored':5}
    monkeypatch.setattr(pipeline, 'run_research', research)
    monkeypatch.setattr(pipeline, 'paper_cycle', lambda now:{'status':'disabled'})
    now = datetime(2026,10,19,13,0,tzinfo=timezone.utc)
    monkeypatch.setattr('midas.research_calendar.market_calendar',lambda *args:[{'date':'2026-10-16','open':'09:30','close':'16:00'},{'date':'2026-10-19','open':'09:30','close':'16:00'}])
    monkeypatch.setattr(pipeline,'Alpaca',lambda:object())
    pipeline.tick(now)
    pipeline.tick(now)
    assert calls == [('daily', {'record_forward':False})]
    job = store.recent_jobs()[0]
    assert job['key'] == 'research:daily:20261016:close:v3'
    assert job['result']['catchup']
    assert not job['result']['forward_signals_recorded']
    assert store.get_state('scheduler_heartbeat')['started_at'] == now.isoformat()


def test_failed_job_retries_after_five_minutes(tmp_path, monkeypatch):
    store = setup_store(tmp_path, monkeypatch)
    key = 'research:daily:test'
    assert store.claim_job(key)
    store.complete_job(key, 'failed', {'error':'temporary'})
    assert not store.claim_job(key)
    with store.connect() as db:
        db.execute('UPDATE research_jobs SET started_at=? WHERE job_key=?',
                   ((datetime.now(timezone.utc)-timedelta(minutes=6)).replace(tzinfo=None).isoformat(), key))
    assert store.claim_job(key)
    assert store.recent_jobs()[0]['attempts'] == 2


def test_health_only_publishes_operational_metadata(tmp_path, monkeypatch):
    setup_store(tmp_path, monkeypatch)
    from fastapi.testclient import TestClient
    from midas.api import app
    client = TestClient(app)
    result = client.get('/health')
    assert result.status_code == 200
    payload = result.json()
    assert payload['version'] == '5.1.0'
    assert payload['storage_status'] == 'connected'
    assert payload['scheduler_status'] == 'unverified'
    assert not {'account','positions','strategies','research','token'} & payload.keys()
    assert client.get('/v1/overview').status_code == 401


def test_all_variant_holdout_diagnostics_do_not_change_training_selection():
    from midas.pipeline import evaluate
    from midas.core import TRAIN_SHARE
    bars = make_bars(710)
    candidates = [Strategy('Fast','trend',10,60), Strategy('Slow','trend',20,80)]
    idea = {'candidates':candidates}
    before = evaluate('SPY', bars, idea, 'daily', 5)
    changed = [dict(b) for b in bars]
    cutoff = int(len(changed)*TRAIN_SHARE)
    for i in range(cutoff, len(changed)):
        changed[i]['c'] *= 1 + (i-cutoff)*.001
    after = evaluate('SPY', changed, idea, 'daily', 5)
    assert before['strategy_key'] == after['strategy_key']
    assert before['selection_score_train'] == after['selection_score_train']
    assert len(before['optimization']['trials']) == 2
    assert all(t['holdout_reporting_only'] for t in before['optimization']['trials'])
    assert before['optimization']['trials'][0]['out_of_sample'] != after['optimization']['trials'][0]['out_of_sample']


def test_authenticated_overview_returns_all_registered_variants(tmp_path, monkeypatch):
    store = setup_store(tmp_path, monkeypatch)
    from fastapi.testclient import TestClient
    from midas import api
    from midas.research import all_candidates
    candidates = all_candidates()
    observe(store,make_bars(500),candidates)
    class TestBroker:
        def account(self): return {'equity':'100000','cash':'100000'}
        def positions(self): return []
        def clock(self): return {'is_open':False}
    monkeypatch.setattr(api, 'Alpaca', TestBroker)
    monkeypatch.setenv('MIDAS_API_TOKEN', 'isolated-unit-test-token')
    client = TestClient(api.app)
    response = client.get('/v1/overview', headers={'X-Midas-Token':'isolated-unit-test-token'})
    assert response.status_code == 200
    result = response.json()
    assert result['research_ready']
    assert len(result['strategies']) == len(candidates)*len(pipeline.SYMBOLS)
    assert len(result['shadow_leaders']) == len(candidates)
    assert all(r['observations'] == 0 and r['return'] is None for r in result['shadow_leaders'])
    assert result['research_health']['status'] == 'unverified'
    assert result['paper_execution_enabled'] is False
    assert 'reconciliation' in result['paper_execution_blocker']
    assert client.get('/v1/overview').status_code == 401


def test_daily_fallback_ignores_legacy_morning_key_and_is_research_only(tmp_path, monkeypatch):
    store = setup_store(tmp_path, monkeypatch)
    from midas import api
    from datetime import datetime as RealDateTime
    class FrozenDateTime(RealDateTime):
        @classmethod
        def now(cls, tz=None):
            return RealDateTime(2026,10,18,22,tzinfo=timezone.utc)
    monkeypatch.setattr(api, 'datetime', FrozenDateTime)
    calls=[]
    def research(period, now, record_forward):
        calls.append((period, record_forward))
        return {'scored':5}
    monkeypatch.setattr(api, 'run_research', research)
    key='research:daily:20261018'
    store.claim_job(key)
    store.complete_job(key,'completed',{'scored':5})
    api._scheduled_daily_research()
    api._scheduled_daily_research()
    assert calls == [('daily',False)]
    assert store.recent_jobs()[0]['key'] == key+':verification:v3'
    assert store.recent_jobs()[0]['status'] == 'completed'
    from fastapi.testclient import TestClient
    monkeypatch.setenv('MIDAS_API_TOKEN','isolated-unit-test-token')
    client=TestClient(api.app)
    assert client.post('/v1/jobs/daily-research').status_code == 401
    assert client.post('/v1/jobs/daily-research',headers={'X-Midas-Token':'isolated-unit-test-token'}).status_code == 202
    assert len(calls) == 1


def test_morning_verification_cannot_consume_after_close_lease(tmp_path, monkeypatch):
    store=setup_store(tmp_path,monkeypatch)
    from midas import api
    from datetime import datetime as RealDateTime
    current=[RealDateTime(2026,10,19,15,tzinfo=timezone.utc)]
    class FrozenDateTime(RealDateTime):
        @classmethod
        def now(cls,tz=None): return current[0]
    monkeypatch.setattr(api,'datetime',FrozenDateTime)
    calls=[]
    monkeypatch.setattr(api,'run_research',lambda period,now,record_forward: calls.append(record_forward) or {'scored':5})
    api._scheduled_daily_research()
    current[0]=RealDateTime(2026,10,19,22,tzinfo=timezone.utc)
    api._scheduled_daily_research()
    api._scheduled_daily_research()
    assert calls == [False,True]
    assert {j['key'] for j in store.recent_jobs()} == {'research:daily:20261019:verification:v3','research:daily:20261019:close:v3'}


def test_initial_bootstrap_cannot_backfill_forward_observations(tmp_path, monkeypatch):
    from midas import api
    store = setup_store(tmp_path, monkeypatch)
    legacy = 'research:bootstrap:initial'
    store.claim_job(legacy)
    store.complete_job(legacy, 'completed', {'scored':5})
    calls = []
    monkeypatch.setattr(api, 'Storage', lambda:store)
    monkeypatch.setattr(api, 'run_research', lambda period, **kw: calls.append((period,kw)) or {'scored':5})
    api._bootstrap_research()
    api._bootstrap_research()
    assert calls == [('daily', {'record_forward':False})]
    assert {j['key'] for j in store.recent_jobs()} == {legacy, 'research:bootstrap:initial:v3'}


def test_cron_admission_returns_503_when_tidb_is_unreachable(monkeypatch):
    from fastapi.testclient import TestClient
    from midas import api
    class OfflineStore:
        def ping(self):
            raise TimeoutError("simulated database handshake timeout")
    monkeypatch.setattr(api, 'Storage', OfflineStore)
    monkeypatch.setenv('MIDAS_CRON_TOKEN', 'isolated-test-cron-token')
    monkeypatch.setenv('MIDAS_API_TOKEN', 'isolated-test-api-token')
    client = TestClient(api.app, raise_server_exceptions=False)
    result = client.post('/v1/jobs/tick', headers={'X-Midas-Cron-Token':'isolated-test-cron-token'})
    assert result.status_code == 503
    assert 'NOT queued' in result.json()['detail']
    assert client.post('/v1/jobs/daily-research',
                       headers={'X-Midas-Token':'isolated-test-api-token'}).status_code == 503
    assert client.post('/v1/jobs/bootstrap',
                       headers={'X-Midas-Cron-Token':'isolated-test-cron-token'}).status_code == 503
    assert client.post('/v1/jobs/tick').status_code == 401


def test_cron_ready_response_only_means_queued(monkeypatch):
    from fastapi.testclient import TestClient
    from midas import api
    seen = []
    class ReadyStore:
        def ping(self):
            seen.append("readiness")
    monkeypatch.setattr(api, 'Storage', ReadyStore)
    monkeypatch.setattr(api, 'tick', lambda: seen.append("background"))
    monkeypatch.setenv('MIDAS_CRON_TOKEN', 'isolated-test-cron-token')
    client = TestClient(api.app)
    response = client.post('/v1/jobs/tick',
                           headers={'X-Midas-Cron-Token':'isolated-test-cron-token'})
    assert response.status_code == 202
    assert response.json()['accepted'] is True
    assert seen == ["readiness", "background"]


def test_transient_tidb_handshake_retries_without_repeating_transaction(monkeypatch):
    from midas import storage as storage_module
    attempts = []
    class FakeOperationalError(Exception):
        pass
    class FakeCursor:
        def execute(self, statement):
            assert statement == "SELECT 1"
    class FakeConnection:
        def cursor(self):
            return FakeCursor()
        def commit(self):
            attempts.append("commit")
        def close(self):
            attempts.append("close")
    class FakeDriver:
        err = type('Errors', (), {'OperationalError': FakeOperationalError})
        def connect(self, **kwargs):
            attempts.append("connect")
            if attempts.count("connect") == 1:
                raise FakeOperationalError(2013, 'transient handshake failure')
            return FakeConnection()
    store = object.__new__(Storage)
    store.host = "retry.invalid"
    store.mysql = FakeDriver()
    store.config = {}
    monkeypatch.setattr(storage_module.time, 'sleep', lambda seconds: attempts.append("sleep"))
    store.ping()
    # The connection stays open for the next question instead of being closed.
    assert attempts == ["connect", "sleep", "connect", "commit"]


def test_transient_tidb_retry_stops_after_two_attempts(monkeypatch):
    from midas import storage as storage_module
    calls = []
    class FakeOperationalError(Exception):
        pass
    class FakeDriver:
        err = type('Errors', (), {'OperationalError': FakeOperationalError})
        def connect(self, **kwargs):
            calls.append("connect")
            raise FakeOperationalError(2013, 'database unavailable')
    store = object.__new__(Storage)
    store.host = "offline.invalid"
    store.mysql = FakeDriver()
    store.config = {}
    monkeypatch.setattr(storage_module.time, 'sleep', lambda seconds: None)
    with pytest.raises(FakeOperationalError):
        store.ping()
    assert len(calls) == 2


def test_public_health_returns_503_when_research_storage_is_unavailable(monkeypatch):
    from fastapi.testclient import TestClient
    from midas import api
    class OfflineStore:
        def __init__(self):
            raise TimeoutError("synthetic storage offline")
    monkeypatch.setattr(api, 'Storage', OfflineStore)
    result = TestClient(api.app).get('/health')
    assert result.status_code == 503
    assert result.json()['status'] == 'degraded'
    assert result.json()['storage_status'] == 'unavailable'
    assert 'account' not in result.json()


def test_overview_compaction_preserves_trials_metrics_and_original_audit():
    from copy import deepcopy
    from midas.diagnostics import overview_payload
    trial={'family':'trend','fast':20,'slow':80,'score':.4,'out_of_sample':{'total_return':.1},
           'training_robustness':{'passed':False,'gates':{'cost':False},'audit':list(range(1000))},
           'diagnostics':{'baseline':{'sharpe':1},'holdout_folds':[{'total_return':.1}]*3,
                          'cost_bps':{'32':{'total_return':-.1}},'extra':list(range(1000))}}
    result={'optimization':{'trials':[trial]*21,'method':'training-only'},'robustness':{'simulations':10000},
            'period_diagnostics':[trial]*100}
    source={'research':[result],'experiments':[{'trials':[trial]*21}],
            'strategies':[{'evaluations':{'daily':{'trial':trial,'result':result}}}]}
    before=deepcopy(source);out=overview_payload(source)
    assert source==before
    assert out['research'][0]['optimization']['trials_count']==21
    assert len(out['experiments'][0]['trials'])==21
    saved=out['strategies'][0]['evaluations']['daily']['trial']
    assert saved['out_of_sample']==trial['out_of_sample']
    assert saved['training_robustness']['passed'] is False
    assert saved['diagnostics']['cost_bps']==trial['diagnostics']['cost_bps']
    assert out['research'][0]['robustness']['simulations']==10000


def test_dashboard_snapshot_reuses_connection_and_never_commits(tmp_path, monkeypatch):
    store=setup_store(tmp_path,monkeypatch)
    opened=[]
    original=store._open_db
    def track():
        opened.append(1)
        return original()
    monkeypatch.setattr(store,'_open_db',track)
    with store.read_snapshot():
        assert store.get_state('temporary') is None
        with store.read_snapshot():
            store.set_state('temporary',{'value':1})
            assert store.get_state('temporary')=={'value':1}
        store.recent_jobs()
        store.recent_research(include_audit=False)
    assert len(opened)==1
    assert store.get_state('temporary') is None
    store.set_state('persistent',{'value':2})
    assert store.get_state('persistent')=={'value':2}


def test_dashboard_summary_does_not_expand_audit_but_history_stays_lossless(tmp_path, monkeypatch):
    store=setup_store(tmp_path,monkeypatch)
    value={'name':'preserved-audit','strategy_key':'SPY:trend:10:60',
           'historical_checks':{'completed_checks':1000,'scenarios':{'base':{
               'profitable_checks':300,'checks':[{'start':n,'return':.1} for n in range(1000)]}}}}
    store.add_research(value)
    summary=store.recent_research(include_audit=False)[0]
    assert summary['historical_checks']['completed_checks']==1000
    assert 'checks' not in summary['historical_checks']['scenarios']['base']
    assert '_audit_zlib_v1' not in summary
    assert store.recent_research()[0]==value
    assert store.latest_research_for(value['strategy_key'])==value


def test_dashboard_uses_latest_asset_period_result_and_preserves_all_trials(tmp_path, monkeypatch):
    store=setup_store(tmp_path,monkeypatch)
    candidates=[Strategy('Fast','trend',10,60),Strategy('Slow','trend',20,80)]
    opt=walk_forward_optimize(candidates,prices())
    raw={k:v for k,v in opt.items() if k!='selected'}
    for trial,value in zip(raw['trials'],[.11,.22]):trial['out_of_sample']={'total_return':value}
    old={'name':'Fast','symbol':'SPY','strategy_key':'SPY:trend:10:60','period':'daily',
         'asof':'2026-11-02T21:00:00Z','optimization':raw,'out_of_sample':{'total_return':.9}}
    current={**old,'name':'Slow','strategy_key':'SPY:trend:20:80','out_of_sample':{'total_return':.22}}
    store.add_research(old);store.add_research(current);store.add_experiment('daily',current)
    rows=store.strategy_dashboard(['SPY'],candidates,include_audit=False)
    assert 'result' not in rows[0]['evaluations']['daily']
    assert rows[0]['evaluations']['daily']['out_of_sample']['total_return']==.11
    assert rows[1]['evaluations']['daily']['result']['strategy_key']==current['strategy_key']
    assert store.latest_research_for(old['strategy_key'])==old
