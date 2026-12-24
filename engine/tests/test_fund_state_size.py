"""A fund's saved state must fit the database, and a failed close must be tried again that night."""
from datetime import datetime,timezone
import sqlite3
import pytest
from midas import experimental_funds as funds
from midas.storage import Storage

KEY='simulation:family:v2:alternative'
JOURNAL='simulation:session:v2:alternative:2026-12-23'


@pytest.fixture
def store(tmp_path,monkeypatch):
    monkeypatch.delenv('TIDB_HOST',raising=False)
    monkeypatch.setenv('MIDAS_ENV','development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH',str(tmp_path/'funds.sqlite'))
    return Storage()


def stored(store,key):
    with sqlite3.connect(store.path) as db:
        return db.execute('SELECT value_json FROM engine_state WHERE state_key=?',(key,)).fetchone()[0]


def large(n,session='2026-12-23'):
    rows=[{'event_id':f'transaction:{i}','symbol':'LMT','assessment':{'parts':[{'key':k,'value':50.+i%7,'weight':20} for k in 'abcdefgh']}} for i in range(n)]
    return {'family':'alternative','last_session':session,'forward_evidence_state':{'pending':rows}}


def test_a_large_state_and_journal_stay_far_below_the_database_limit(store):
    store.set_state(KEY,{'family':'alternative','last_session':'2026-12-22'})
    state=large(14_000);journal={'family':'alternative','session':'2026-12-23','signals':large(14_000)['forward_evidence_state']['pending']}
    assert store.commit_fund_session('alternative','2026-12-22',state,journal)
    # TiDB refuses one value above 6,291,456 bytes, and stores JSON larger than its text.
    assert len(stored(store,KEY))<2_000_000 and len(stored(store,JOURNAL))<2_000_000
    assert store.get_state(KEY)==state and store.get_state(JOURNAL)==journal
    assert store.state_prefix('simulation:session:v2:alternative:')==[journal]


def test_a_packed_state_still_refuses_a_second_or_stale_close(store):
    store.set_state(KEY,{'family':'alternative','last_session':'2026-12-22'})
    state=large(4_000);journal={'family':'alternative','session':'2026-12-23'}
    assert store.commit_fund_session('alternative','2026-12-22',state,journal)
    assert not store.commit_fund_session('alternative','2026-12-22',state,journal)
    after=large(4_000,'2026-12-24')
    assert store.commit_fund_session('alternative','2026-12-23',after,{'family':'alternative','session':'2026-12-24'})
    assert store.get_state(KEY)==after and store.get_state(JOURNAL)==journal


def test_a_small_state_is_stored_as_before(store):
    store.set_state(KEY,{'family':'alternative','last_session':'2026-12-22'})
    assert store.commit_fund_session('alternative','2026-12-22',large(2),{'family':'alternative','session':'2026-12-23'})
    assert '_audit_zlib_v1' not in stored(store,KEY)


def test_a_state_too_large_to_read_back_is_never_saved(store):
    store.set_state(KEY,{'family':'alternative','last_session':'2026-12-22'})
    with pytest.raises(ValueError):
        store.commit_fund_session('alternative','2026-12-22',{**large(2),'x':'y'*16_000_001},{'family':'alternative','session':'2026-12-23'})
    assert store.get_state(KEY)=={'family':'alternative','last_session':'2026-12-22'} and store.get_state(JOURNAL) is None


def test_a_close_that_failed_three_times_is_tried_again_the_next_hour(store,monkeypatch):
    calls=[]
    def broken(store,broker,now,family):
        calls.append((family,now.hour))
        if now.hour<23:raise RuntimeError('database refused')
        return {'status':'completed'}
    monkeypatch.setattr(funds,'initialize',lambda s:None)
    monkeypatch.setattr(funds,'run_family',broken)
    monkeypatch.setattr(funds,'discovery',lambda s,n:{'status':'x'})
    monkeypatch.setattr(funds,'daily_fund_readiness',lambda s,n:'daily_research_pending')
    late=datetime(2026,12,23,23,5,tzinfo=timezone.utc)
    for _ in range(5):
        funds.run_job(store,object(),datetime(2026,12,23,22,5,tzinfo=timezone.utc))
        with sqlite3.connect(store.path) as db:db.execute("UPDATE research_jobs SET started_at='2026-01-01T00:00:00'")
    assert calls==[('alternative',22)]*3
    assert funds.run_job(store,object(),late)['families']['alternative']['status']=='completed'
    assert funds.run_job(store,object(),late)['families']['alternative']['status']=='already_running_or_complete'
