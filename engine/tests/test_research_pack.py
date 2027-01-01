"""Research records take a fraction of the space and come back exactly as they were saved."""
import json
import random
import sqlite3
import pytest
from midas import research_pack as rp, storage as st
from midas.storage import Storage, _research_json


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.delenv('TIDB_HOST', raising=False)
    monkeypatch.setenv('MIDAS_ENV', 'development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH', str(tmp_path/'pack.db'))
    st._kept.clear()
    return Storage()


def record(seed, hour=0):
    r = random.Random(seed)
    trials = [{'family': 'trend', 'fast': f, 'slow': f*4, 'score': r.random()+hour, 'holdout': None,
               'training_robustness': {'passed': False, 'historical_checks': {'completed_checks': 200, 'scenarios': {'base': {'profitable': 3, 'checks': [r.random() for _ in range(200)]}}}},
               **({'diagnostics': None} if f % 2 else {'diagnostics': {'folds': [r.random() for _ in range(20)]}})} for f in range(2, 22)]
    return {'name': 'trend', 'strategy_key': 'SPY:trend:2:8', 'symbol': 'SPY', 'period': 'hourly', 'asof': f'2027-01-04T1{hour}', 'evaluation_version': 'v9', 'data_fingerprint': f'f{seed}{hour}',
            'optimization': {'method': 'training-only', 'training_prices': 100, 'validation_return_boundaries': [1, 2], 'trials': trials}}


def saved(store, sql):
    with store.connect() as db:
        return db.cursor().execute(sql).fetchall()


def test_every_reader_gets_the_whole_record_back(store):
    first, second = record(1), record(1, hour=1)
    for r in (first, second):
        store.add_research(r)
        assert store.add_experiment('hourly', r) and not store.add_experiment('hourly', r)
    assert store.add_research(first) is False, 'the same result is still recognised'
    assert [json.dumps(r) for r in store.recent_research()] == [json.dumps(second), json.dumps(first)], 'same values in the same order'
    assert store.latest_research_for('SPY:trend:2:8') == second
    assert store.recent_experiments()[0]['trials'] == second['optimization']['trials']
    size = sum(n for (n,) in saved(store, 'SELECT length(result_json) FROM research_results UNION ALL SELECT length(experiment_json) FROM research_experiments UNION ALL SELECT length(body) FROM research_parts'))
    before = sum(len(_research_json(r)) for r in (first, second))*2
    assert size < before/5
    # Two results and two experiments share the long columns.
    assert saved(store, 'SELECT COUNT(*) FROM research_parts') == [(5,)]


def test_pages_show_the_same_summary_after_a_restart(store):
    r = record(3)
    store.add_research(r)
    store.add_experiment('hourly', r)
    at_once = store.recent_research(20, include_audit=False), store.recent_experiments(15, include_audit=False)
    st._kept.clear()
    assert (store.recent_research(20, include_audit=False), store.recent_experiments(15, include_audit=False)) == at_once
    scenario = at_once[0][0]['optimization']['trials'][0]['training_robustness']['historical_checks']['scenarios']['base']
    assert scenario == {'profitable': 3}


def test_rows_saved_before_this_format_are_still_read_and_never_rewritten(store):
    old = record(5)
    with store.connect() as db:
        db.cursor().execute("INSERT INTO research_results(created_at,strategy_key,result_json) VALUES ('2026-12-28T00:00:00','SPY:trend:2:8',?)", (_research_json(old),))
    before = saved(store, 'SELECT result_json FROM research_results')
    store.add_research(record(6))
    assert store.recent_research()[1] == old
    assert saved(store, 'SELECT result_json FROM research_results ORDER BY id LIMIT 1') == before


def test_a_damaged_or_missing_part_is_an_error_not_a_changed_record(store):
    store.add_research(record(7))
    with store.connect() as db:
        db.cursor().execute('UPDATE research_parts SET body=? WHERE part_hash=(SELECT MIN(part_hash) FROM research_parts)', (rp.squeeze([1]),))
    with pytest.raises(ValueError):
        store.recent_research()
    with store.connect() as db:
        db.cursor().execute('DELETE FROM research_parts')
    with pytest.raises(KeyError):
        store.recent_research()


def test_a_record_that_would_not_come_back_identical_is_stored_the_long_way(monkeypatch):
    assert rp.pack({'name': 'no trials'}) is None
    assert rp.pack({**record(1), rp.ROW: {}}) is None
    real = rp.unpack
    monkeypatch.setattr(rp, 'unpack', lambda *a: {**real(*a), 'name': 'changed'})
    assert rp.pack(record(1)) is None


def test_evidence_keeps_its_figures_readable_and_its_long_lists_whole(store):
    summary = {'version': 'e1', 'effective_observations': 300, 'trades': 31, 'historical_windows': [{'start': i, 'return': i/7} for i in range(200)], 'regime_coverage': 3, 'status': 'Developing'}
    store.record_evidence('SPY:trend:2:8', 'daily', '2027-01-04', 'f', summary)
    assert json.dumps(store.quality_summaries()['SPY:trend:2:8']) == json.dumps(summary)
    row = json.loads(saved(store, 'SELECT summary_json FROM research_evidence')[0][0])
    assert row['effective_observations'] == 300 and 'historical_windows' not in row
    assert len(json.dumps(row)) < len(json.dumps(summary))/2
