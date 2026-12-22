from datetime import datetime, timedelta, timezone
from midas.v5 import etf_runtime as rt, ledger as book

UTC = timezone.utc


def calendar(market, through):
    return [{'date': r['t'][:10], 'open': '09:30', 'close': '16:00'} for r in market['SPY'][:through]][-10:]


def close_time(day):
    return datetime.fromisoformat(day).replace(hour=22, tzinfo=UTC)


def cut(market, n):
    return {s: rows[:n] for s, rows in market.items()}


def test_two_sessions_decide_then_fill_next_open(market, store):
    d0, d1 = market['SPY'][700]['t'][:10], market['SPY'][701]['t'][:10]
    a = rt.run_step(store, None, calendar(market, 701), close_time(d0), cut(market, 701))
    assert a['status'] == 'completed' and a['prospective'] and a['report_refreshed']
    s = store.get_state(rt.STATE)
    assert all(not l['holdings'] and l['pending'] for l in s['ledgers'].values())
    b = rt.run_step(store, None, calendar(market, 702), close_time(d1), cut(market, 702))
    assert b['status'] == 'completed' and not b['report_refreshed']
    s = store.get_state(rt.STATE)
    for l in s['ledgers'].values():
        assert l['holdings'] and all(f['decided'] == d0 and f['session'] == d1 for f in l['fills'])
        book.check(l)
    assert store.get_state(rt.JOURNAL+d0)['decision']['session'] == d0
    assert rt.run_step(store, None, calendar(market, 702), close_time(d1), cut(market, 702))['status'] == 'already_saved'


def test_missed_days_are_disclosed_and_not_backfilled(market, store):
    d0, d3 = market['SPY'][700]['t'][:10], market['SPY'][703]['t'][:10]
    rt.run_step(store, None, calendar(market, 701), close_time(d0), cut(market, 701))
    rt.run_step(store, None, calendar(market, 704), close_time(d3), cut(market, 704))
    s = store.get_state(rt.STATE)
    assert s['gaps'][0]['sessions'] == 2
    assert {f['decided'] for l in s['ledgers'].values() for f in l['fills']} == {d0}


def test_decision_after_the_next_open_plans_nothing(market, store):
    d0, d1 = market['SPY'][700]['t'][:10], market['SPY'][701]['t'][:10]
    late = datetime.fromisoformat(d1).replace(hour=16, tzinfo=UTC)
    r = rt.run_step(store, None, calendar(market, 702), late, cut(market, 701))
    assert r['status'] == 'completed' and r['prospective'] is False
    assert all(l['pending'] is None for l in store.get_state(rt.STATE)['ledgers'].values())


def test_stale_history_fails_visibly_without_changing_state(market, store):
    d1 = market['SPY'][701]['t'][:10]
    r = rt.run_step(store, None, calendar(market, 702), close_time(d1), cut(market, 701))
    assert r['status'] == 'failed' and store.get_state(rt.STATE)['last_session'] is None


def test_v5_commit_cannot_touch_existing_fund_keys(store):
    import pytest
    with pytest.raises(ValueError):
        store.commit_v5('simulation:family:v2:quant', None, {'last_session': 'x'}, 'v5:x', {'session': 'x'})


def test_chart_payload_is_bounded_and_aligned(market, store):
    d0 = market['SPY'][700]['t'][:10]
    rt.run_step(store, None, calendar(market, 701), close_time(d0), cut(market, 701))
    m = store.get_state(rt.MARKET+'SPY')
    n = len(m['dates'])
    assert 0 < n <= rt.CHART_SESSIONS and m['asof'] == d0
    assert all(len(v) == n for v in (*m['indicators'].values(), *m['sleeves'].values(), m['close'], m['model_weight']))
