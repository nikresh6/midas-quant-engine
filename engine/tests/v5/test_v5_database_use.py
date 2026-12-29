"""The free database counts every kilobyte it sends. Asking whether anything is new must stay cheap."""
from datetime import datetime, timezone
import json
import pytest
from midas import storage as st
from midas.storage import Storage, _state_json, failure_reason
from midas.v5 import adaptive, etf_runtime as etf, funds, intraday_study as study, jobs, thesis_runtime as alt

DAY, NEXT = '2026-12-28', '2026-12-29'
CAL = [{'date': d, 'open': '09:30', 'close': '16:00'} for d in ('2026-12-23', '2026-12-24', DAY, NEXT)]
NIGHT = datetime(2026, 12, 29, 5, 10, tzinfo=timezone.utc)
HEAVY = [{'id': i, 'text': 'x'*180} for i in range(4000)]


class Metered:
    """Passes everything through and counts the characters that leave the database."""
    def __init__(self, inner, seen):
        self.inner, self.seen = inner, seen

    def __getattr__(self, name):
        got = getattr(self.inner, name)
        if name == 'cursor':
            return lambda: Metered(got(), self.seen)
        if name in ('fetchone', 'fetchall'):
            def fetch():
                rows = got()
                self.seen.append(sum(len(str(v)) for r in (rows if name == 'fetchall' else [rows] if rows else []) for v in r))
                return rows
            return fetch
        return got


@pytest.fixture
def sent(monkeypatch):
    seen, opened = [], Storage._open_db
    monkeypatch.setattr(Storage, '_open_db', lambda self: Metered(opened(self), seen))
    return seen


def settled(store):
    for key in (etf.STATE, adaptive.STATE, alt.STATE, funds.STATE+'quant', funds.STATE+'alternative'):
        store.set_state(key, {'last_session': DAY, 'heavy': HEAVY})
    store.set_state(study.STATE, {'cursor': '2099-01-01', 'heavy': HEAVY})
    for d in (r['date'] for r in CAL[:3]):
        store.set_state(alt.SOURCE_JOURNAL+d, {'session': d, 'heavy': HEAVY})


def test_a_tick_with_nothing_new_leaves_the_working_states_in_the_database(store, sent, monkeypatch):
    settled(store)
    from midas.v5 import ownership, sessions
    for other in (ownership, sessions):
        monkeypatch.setattr(other, 'run_step', lambda *a: {'status': 'already_saved'})
    sent.clear()
    assert jobs.tick(store, None, CAL, NIGHT) == []
    # Eight stored values here are 800 KB each. Before this check existed one idle tick sent nine of them.
    assert sum(sent) < 5_000


def test_the_cheap_check_never_hides_new_work(store):
    settled(store)
    assert funds.settled(store, 'quant', etf.STATE)
    store.set_state(etf.STATE, {'last_session': NEXT})
    assert not funds.settled(store, 'quant', etf.STATE)
    store.set_state(alt.SOURCE_JOURNAL+NEXT, {'session': NEXT})
    assert store.newest_key(alt.SOURCE_JOURNAL) == alt.SOURCE_JOURNAL+NEXT
    assert [j['session'] for j in alt.pending_journals(store, DAY)] == [NEXT]


def test_a_missing_or_unstarted_state_is_not_settled(store):
    assert etf.last_session(store, etf.STATE) is None and not funds.settled(store, 'quant', etf.STATE)
    store.set_state(etf.STATE, {'last_session': None})
    assert etf.last_session(store, etf.STATE) is None and not funds.settled(store, 'quant', etf.STATE)
    store.set_state(etf.STATE, {'last_session': DAY})
    assert not funds.settled(store, 'quant', etf.STATE)


def test_fields_match_the_whole_value_even_when_it_is_packed(store):
    value = {'last_session': DAY, 'n': 1.5, 'flag': False, 'none': None, 'rows': [{'a': 'é"'}], 'heavy': HEAVY*2}
    names = ('last_session', 'n', 'flag', 'none', 'rows', 'absent')
    store.set_state('plain', value)
    store.set_state('packed', json.loads(_state_json(value, ('last_session',))))
    assert '_audit_zlib_v1' in _state_json(value, ('last_session',))
    for key in ('plain', 'packed'):
        assert store.state_fields(key, *names) == {n: value.get(n) for n in names}
    assert store.state_fields('nothing', 'last_session') is None
    with pytest.raises(ValueError):
        store.state_fields('plain', "a') --")


def test_a_research_row_is_sent_once_and_reads_the_same(store, sent):
    # Shaped like a real result: a readable summary beside a large packed audit.
    checks = [{'name': f'check {i}', 'value': i/7} for i in range(3000)]
    for i in range(3):
        store.add_research({'strategy_key': f'SPY:trend:{i}:50', 'name': 'trend', 'period': 'daily', 'historical_checks': {'scenarios': {'crash': {'passed': True, 'checks': checks, 'n': i}}}})
    st._kept.clear()
    sent.clear()
    first = store.recent_research(20, include_audit=False)
    cost = sum(sent)
    sent.clear()
    assert store.recent_research(20, include_audit=False) == first and sum(sent) < 100
    assert [r['historical_checks']['scenarios']['crash'] for r in first] == [{'passed': True, 'n': i} for i in (2, 1, 0)]
    store.add_research({'strategy_key': 'SPY:trend:9:50', 'name': 'trend'})
    assert store.recent_research(20, include_audit=False)[0]['strategy_key'] == 'SPY:trend:9:50'
    # The complete audit is still there for anyone who asks for it.
    assert len(store.recent_research(20)[1]['historical_checks']['scenarios']['crash']['checks']) == 3000 and cost < 5_000


def test_kept_rows_stay_within_their_memory_limit(store, monkeypatch):
    st._kept.clear()
    monkeypatch.setattr(st, 'KEEP_BYTES', 300)
    for i in range(12):
        store.add_research({'strategy_key': f'SPY:trend:{i}:50', 'name': 'trend'})
    assert len(store.recent_research(20, include_audit=False)) == 12
    assert 0 < sum(map(len, st._kept.values())) <= 300


@pytest.mark.parametrize('error, reason', [
    (Exception(1105, 'Due to the usage quota being exhausted, access to the cluster has been restricted.'), 'monthly_allowance_used'),
    (Exception(1105, 'unknown'), 'refused'), (Exception(1045, "Access denied for 'someone'"), 'login_refused'),
    (Exception(2003, 'cannot connect to host'), 'unreachable'), (TimeoutError('slow'), 'unreachable'), (KeyError('TIDB_USER'), 'unknown')])
def test_health_names_the_reason_and_never_the_message(error, reason, monkeypatch):
    from fastapi.testclient import TestClient
    from midas import api
    assert failure_reason(error) == reason

    def refuse():
        raise error
    monkeypatch.setattr(api, 'Storage', refuse)
    r = TestClient(api.app).get('/health')
    assert r.status_code == 503 and r.json()['storage_reason'] == reason
    assert not any(w in r.text for w in ('someone', 'cluster', 'cannot connect', 'TIDB_USER'))


def test_a_used_up_allowance_does_not_switch_the_scheduler_off(monkeypatch):
    from fastapi.testclient import TestClient
    from midas import api
    monkeypatch.setenv('MIDAS_CRON_TOKEN', 'cron')
    ran, client, head = [], TestClient(api.app), {'X-Midas-Cron-Token': 'cron'}
    monkeypatch.setattr(api, 'tick', lambda: ran.append(1))

    def refuse(message):
        def store():
            raise Exception(1105, message)
        monkeypatch.setattr(api, 'Storage', store)
    refuse('Due to the usage quota being exhausted')
    r = client.post('/v1/jobs/tick', headers=head)
    assert r.status_code == 200 and r.json()['accepted'] is False and 'NOT queued' in r.json()['message'] and not ran
    assert client.post('/v1/jobs/tick').status_code == 401
    refuse('something else')
    assert client.post('/v1/jobs/tick', headers=head).status_code == 503 and not ran
