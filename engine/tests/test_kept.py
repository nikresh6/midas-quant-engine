"""What was already read is not read again, and a remembered value is never an old one."""
from itertools import count
import json
import sqlite3
import threading
import pytest
from midas import kept, storage as st
from midas.storage import Storage


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.delenv('TIDB_HOST', raising=False)
    monkeypatch.setenv('MIDAS_ENV', 'development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH', str(tmp_path/'kept.db'))
    monkeypatch.setattr(kept, 'GRACE', -1)
    return Storage()


def behind(store, key, value):
    """A change this process does not know about, to tell a remembered value from a read one."""
    with sqlite3.connect(store.path) as db:
        db.execute('UPDATE engine_state SET value_json=? WHERE state_key=?', (json.dumps(value), key))


def test_a_value_is_read_once_and_again_after_every_kind_of_write(store):
    store.set_state('a', {'n': 1, 'last_session': '2026-12-30'})
    assert store.get_state('a')['n'] == 1 and store.state_fields('a', 'n') == {'n': 1}
    behind(store, 'a', {'n': 99})
    assert store.get_state('a')['n'] == 1 and store.state_fields('a', 'n') == {'n': 1}, 'remembered'
    store.set_state('b', {'n': 5})
    assert store.get_state('a')['n'] == 1, 'another key changes nothing'
    store.set_state('a', {'n': 2})
    assert store.get_state('a')['n'] == 2 and store.state_fields('a', 'n') == {'n': 2}
    assert store.get_state('once') is None
    store.state_once('once', {'n': 3})
    assert store.get_state('once') == {'n': 3}, 'an absent value is forgotten when it appears'
    store.set_state('v5:x', {'last_session': '2026-12-30'})
    assert store.get_state('v5:x')
    assert store.commit_v5('v5:x', '2026-12-30', {'last_session': '2026-12-31'}, 'v5:x:2026-12-31', {'session': '2026-12-31'})
    assert store.get_state('v5:x') == {'last_session': '2026-12-31'} and store.get_state('v5:x:2026-12-31') == {'session': '2026-12-31'}


def test_changing_what_was_returned_never_changes_what_is_remembered(store):
    store.set_state('a', {'rows': [1]})
    store.get_state('a')['rows'].append(2)
    assert store.get_state('a') == {'rows': [1]}


def test_a_commit_still_compares_the_stored_row_itself(store):
    store.set_state('v5:x', {'last_session': '2026-12-29'})
    assert store.get_state('v5:x')['last_session'] == '2026-12-29'
    behind(store, 'v5:x', {'last_session': '2026-12-30'})
    assert store.commit_v5('v5:x', '2026-12-29', {'last_session': '2026-12-31'}, 'v5:x:j', {'session': '2026-12-31'}) is False


def test_a_reader_that_began_before_a_write_cannot_leave_the_old_value_behind(store):
    store.set_state('a', {'n': 1})
    where = kept.place(store._place())
    began = where.commits
    store.set_state('a', {'n': 2})
    where.keep('a', 'value', '{"n": 1}', began)
    assert where.read('a', 'value', where.commits) == (False, None) and store.get_state('a') == {'n': 2}
    # And a page that began before the write is not given the newer value.
    assert where.read('a', 'value', began) == (False, None)


def test_nothing_is_remembered_while_an_older_process_may_still_write(store, monkeypatch):
    monkeypatch.setattr(kept, 'STARTED', kept.time.monotonic())
    monkeypatch.setattr(kept, 'GRACE', 900)
    store.set_state('a', {'n': 1})
    store.get_state('a')
    behind(store, 'a', {'n': 2})
    assert store.get_state('a') == {'n': 2}


def test_everything_is_read_again_in_time_and_memory_is_bounded(store, monkeypatch):
    store.set_state('a', {'n': 1})
    store.get_state('a')
    behind(store, 'a', {'n': 2})
    monkeypatch.setattr(kept, 'LIFE', -1)
    assert store.get_state('a') == {'n': 2}
    where = kept.Place()
    monkeypatch.setattr(kept, 'CAP', 3000)
    for i in range(50):
        where.keep(f'k{i}', 'value', f'{i}', 0)
    assert where.size <= 3000 and 0 < len(where.rows) < 50


def test_writers_and_readers_at_once_never_see_a_value_go_back(store):
    store.set_state('n', {'n': 0})
    wrong, stop = [], threading.Event()

    def read():
        last = 0
        while not stop.is_set():
            n = Storage().get_state('n')['n']
            if n < last:
                wrong.append((last, n))
            last = n
    readers = [threading.Thread(target=read) for _ in range(3)]
    for t in readers:
        t.start()
    for i in range(1, 150):
        store.set_state('n', {'n': i})
        if store.get_state('n') != {'n': i}:
            wrong.append(i)
    stop.set()
    for t in readers:
        t.join()
    assert wrong == []


def test_nothing_is_remembered_from_a_connection_whose_writes_go_unnoticed(store, monkeypatch):
    def plain(self):
        db = sqlite3.connect(self.path, factory=type('Plain', (sqlite3.Connection,), {}))
        return self._noting(db)
    monkeypatch.setattr(Storage, '_open_db', plain)
    for n in range(3):
        store.set_state('a', {'n': n})
        assert store.get_state('a') == {'n': n}


def test_every_statement_that_writes_state_names_its_key():
    assert kept.touched('SELECT value_json FROM engine_state WHERE state_key=%s', ('a',)) == set()
    assert kept.touched('INSERT INTO research_jobs VALUES (%s)', ('a',)) == {None}
    assert kept.touched('UPDATE engine_state SET value_json=%s WHERE state_key=%s', ('{"a":1}', 'a')) == {'a'}
    with pytest.raises(ValueError):
        kept.touched("UPDATE engine_state SET value_json='{}'", ())


class Driver:
    """Stands in for the MySQL driver: what matters here is when connections open and close."""
    class err:
        class OperationalError(Exception):
            pass

    def __init__(self):
        self.opened, self.closed, self.alive = count(1), [], True

    def connect(self, **_):
        driver, number = self, next(self.opened)

        class Connection:
            n = number

            def cursor(self):
                return type('Cursor', (), {'execute': lambda *a: None})()

            def commit(self): pass
            def rollback(self): pass
            def close(self): driver.closed.append(number)

            def ping(self, reconnect):
                if not driver.alive:
                    raise driver.err.OperationalError(2006, 'gone')
        return Connection()


def remote(name):
    store = object.__new__(Storage)
    store.host, store.mysql, store.config, store._read_session = name, Driver(), {}, threading.local()
    return store


def test_a_clean_connection_is_used_again_and_a_doubtful_one_is_not(monkeypatch):
    store = remote('reuse.invalid')
    used = []
    for _ in range(3):
        with store.connect() as db:
            used.append(db.n)
    assert used == [1, 1, 1] and store.mysql.closed == []
    with pytest.raises(RuntimeError):
        with store.connect() as db:
            raise RuntimeError('failed half way')
    assert store.mysql.closed == [1], 'a failed transaction never lends its connection on'
    with store.connect() as db, store.connect() as other:
        assert (db.n, other.n) == (2, 3)
    assert len(store.mysql.closed) == 2, 'one spare is kept, not a pile'
    store.mysql.alive = False
    with store.connect() as db:
        assert db.n == 4, 'the database closed the spare one'
    store.mysql.alive = True
    monkeypatch.setattr(kept, 'IDLE', -1)
    with store.connect() as db:
        assert db.n == 5


def test_the_cost_report_names_kinds_of_keys_and_never_a_value():
    where = kept.Place()
    where.bill(kept.label('SELECT value_json FROM engine_state WHERE state_key=%s', ('v5:fund:quant:2026-12-31',)), 20, 1024)
    where.bill(kept.label('SELECT value_json FROM engine_state WHERE state_key=%s', ('v5:market:SPY',)), 0, 1024)
    where.bill(kept.label('SELECT id FROM research_results WHERE strategy_key=%s', ('SPY:trend:2:8',)), 2, 0)
    x = where.report()
    assert [r['what'] for r in x['largest']] == ['state v5:fund:quant:#', 'select research_results', 'state v5:market:#']
    assert x['units'] == 24 and x['largest'][0] == {'what': 'state v5:fund:quant:#', 'reads': 1, 'units': 21}
