"""Pentagon announcements join the thesis model as contracts, with only the money that is committed now."""
import pytest
from midas import alternative_ingestion as sec, early_contracts as early
from midas.v5 import announced, thesis as m, thesis_runtime as rt, views
from test_v5_ownership import Broker, DATES, at, cal, source_journal


def notice(i, n=1, symbol='LMT', now=40e6, **changes):
    row = early.base(early.DOD, symbol, 936468, ['url', n], f'{symbol}: official contract announcement', 'https://www.war.gov/News/Contracts/Contract/Article/1/',
                     {'publication_date': DATES[i], 'publication_at': None, 'publication_precision': 'date'}, at(DATES[i]))
    return {**row, 'amount': 900e6, 'incremental_obligation': now, 'contract_number': 'N1', **changes}


@pytest.fixture
def revenue(monkeypatch):
    monkeypatch.setattr(sec, 'fundamentals', lambda store, events, legacy, now: ({e['symbol']: {'facts': {'revenue': {'value': 1e9}}} for e in events}, {}))


def collected(store, *rows):
    store.set_state(early.KEY, {'observations': list(rows), 'sources': {early.DOD: {'status': 'ok', 'count': len(rows)}}})


def test_an_announcement_is_judged_once_measured_and_learned(store, revenue):
    collected(store, notice(25))
    broker = Broker(lambda s, i: 100. if s == 'SPY' else 50+i*.1)
    for i in range(26, 26+m.HORIZON+1):
        source_journal(store, DATES[i])
        assert rt.run_step(store, broker, cal(i), at(DATES[i]))['status'] == 'completed'
    s = store.get_state(rt.STATE)
    assert len(s['announced']) == 1 and s['beliefs']['by_source']['USAspending']['events'] == 1
    key = next(k for k in s['pending_outcomes'])
    saved = store.get_state(rt.RECORD+key)
    # Size is the money committed now, 4% of revenue, never the $900 million headline.
    assert saved['title'] == 'The Pentagon announced a $900.0 million contract for LMT, 4.0% of annual revenue now'
    assert saved['assessment']['factors']['materiality'] == pytest.approx(m.log_scale(.04, .001, .10), abs=1e-3)
    assert set(s['pending_outcomes'][key]['resolved']) == {'1', '5', '10', '20'}
    row = next(r for r in views.sources(store) if r['key'] == early.DOD)
    assert row['status'] == 'working' and row['recent'] == 1 and row['learned'] == 1 and row['trades']
    assert next(r for r in views.sources(store) if r['key'] == 'USAspending')['recent'] == 0


def test_an_unknown_commitment_stays_unknown_and_cannot_be_bought(store, revenue):
    collected(store, notice(25, now=None))
    source_journal(store, DATES[26])
    assert rt.run_step(store, Broker(lambda s, i: 100.), cal(26), at(DATES[26]))['status'] == 'completed'
    s = store.get_state(rt.STATE)
    saved = store.get_state(rt.RECORD+next(iter(s['pending_outcomes'])))
    assert saved['assessment']['factors']['materiality'] is None and saved['verdict'] != 'candidate' and not s['open']


def test_only_new_readable_recent_and_unrevised_notices_count(store):
    late = at(DATES[27]).isoformat()
    collected(store, notice(25), notice(10, 2), notice(27, 3), notice(25, 4, revision_detected=True), notice(25, 5, observed_at=late), notice(25, 6, publication_date=None), {**notice(25, 7), 'source': early.SAM})
    seen = announced.unread(store, [], DATES[26], at(DATES[26]))
    assert [e['id'] for e in seen] == [announced.PREFIX+notice(25)['id']]
    assert announced.unread(store, [seen[0]['signal_id']], DATES[26], at(DATES[26])) == []


def test_missing_company_facts_never_stop_the_step(store, monkeypatch):
    monkeypatch.setattr(sec, 'fundamentals', lambda *a: (_ for _ in ()).throw(TimeoutError()))
    collected(store, notice(25))
    source_journal(store, DATES[26])
    assert rt.run_step(store, Broker(lambda s, i: 100.), cal(26), at(DATES[26]))['status'] == 'completed'


@pytest.mark.parametrize('reports,status,words', [
    ({early.DOD: {'status': 'unavailable', 'http_status': 403, 'latest_list': '2026-12-23'}}, 'refused', 'refuses automated readers'),
    ({early.DOD: {'status': 'unavailable', 'http_status': 429}}, 'problem', 'limits how often'),
    ({early.DOD: {'status': 'unavailable', 'http_status': None}}, 'problem', 'keeps asking'),
    ({early.DOD: {'status': 'partial'}}, 'working', None), ({}, 'not_reported', None)])
def test_a_source_that_fails_says_why(store, reports, status, words):
    store.set_state(early.KEY, {'observations': [], 'sources': reports})
    row = next(r for r in views.sources(store) if r['key'] == early.DOD)
    assert row['status'] == status and (words in row['why'] if words else row['why'] is None)


def test_award_notices_work_when_either_official_route_does(store):
    down, up = {'status': 'unavailable', 'http_status': None, 'checked_at': '2026-12-24T18:00:00+00:00'}, {'status': 'partial', 'count': 3, 'checked_at': '2026-12-24T13:00:00+00:00', 'last_success_at': '2026-12-24T13:00:00+00:00'}
    for search, file, status in ((down, up, 'working'), (up, down, 'working'), (down, down, 'problem'), ({'status': 'setup_required'}, up, 'working'), ({'status': 'setup_required'}, down, 'problem')):
        store.set_state(early.KEY, {'observations': [], 'sources': {early.SAM: search, early.SAM_FILE: file}})
        row = next(r for r in views.sources(store) if r['key'] == early.SAM)
        assert row['status'] == status and row['trades'] is False, 'award notices are still only watched'
        assert row['checked_at'] == (up if status == 'working' else down)['checked_at']
