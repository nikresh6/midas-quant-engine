"""Synthetic fixtures only, never evidence of market history or actual returns."""
from datetime import datetime, timedelta, timezone

from midas.data_catalog import (
    INCEPTION, refresh_macro, refresh_long_history, long_history_summary,
    catalog_summary, point_in_time,
)
from midas.history import daily_history


class InMemoryStore:
    def __init__(self):
        self.rows = {}
        self.reads = []
    def get_state(self, key):
        self.reads.append(key)
        return self.rows.get(key)
    def set_state(self, key, value):
        self.rows[key] = value


def synthetic_history(symbol, old=None, now=None):
    start = datetime.fromisoformat(INCEPTION[symbol]).replace(tzinfo=timezone.utc)
    end = datetime(2026, 11, 4, tzinfo=timezone.utc)
    bars = []
    while start < end:
        if start.weekday() < 5:
            bars.append({'t': start.isoformat(), 'c': 100.0, 'v': 1000.0})
        start += timedelta(days=1)
    return {
        'symbol':symbol, 'kind':'actual_etf_trading_history',
        'provider':'Synthetic test data, never production evidence',
        'source_url':'https://example.org/test-only',
        'fingerprint':'synthetic-test-hash',
        'downloaded_at':now.isoformat(), 'bars':bars,
    }


def test_macro_refresh_is_incremental_descriptive_and_never_causal():
    store = InMemoryStore()
    now = datetime(2026, 11, 3, 22, tzinfo=timezone.utc)
    requests = []
    def fake_fred(series, start):
        requests.append((series, start))
        return {
            'id':series, 'title':'synthetic test',
            'rows':[{'date':'1950-01-01','value':1.0,
                     'available_at':None,'vintage_verified':False},
                    {'date':'2026-01-01','value':2.0,
                     'available_at':None,'vintage_verified':False}],
            'downloaded_at':now.isoformat(),
            'provider':'Synthetic test data',
            'limitation':'Latest revised vintage cannot be used causally',
        }
    first = refresh_macro(store, now=now, fetcher=fake_fred, max_fetch=1)
    assert requests == [('GS10', '1776-01-01')]
    assert len(first) == 10
    row = catalog_summary(store)[0]
    assert row['first'] == '1950-01-01'
    assert row['causal_eligible'] is False
    assert point_in_time(store.get_state('macro:v3:GS10')['rows'], now) is None
    refresh_macro(store, now=now, fetcher=fake_fred, max_fetch=1)
    assert [name for name, _ in requests] == ['GS10', 'TB3MS']


def test_etf_inception_cache_stages_only_one_symbol_without_activation():
    store = InMemoryStore()
    now = datetime(2026, 11, 3, 22, tzinfo=timezone.utc)
    calls = []
    def fetch(symbol, old=None, now=None):
        calls.append(symbol)
        return synthetic_history(symbol, old, now)
    rows = refresh_long_history(store, now, fetcher=fetch, max_fetch=1)
    assert calls == ['SPY']
    assert rows[0]['status'] == 'staged_unverified'
    assert rows[1]['status'] == 'pending'
    summary = long_history_summary(store)
    assert summary[0]['first'][:4] == '1993'
    assert summary[0]['causal_eligible'] is False
    assert summary[0]['active_for_research'] is False
    assert summary[1]['observations'] == 0
    assert 'research-history-provider:v3' not in store.rows
    refresh_long_history(store, now, fetcher=fetch, max_fetch=1)
    assert calls == ['SPY', 'QQQ']


def test_research_daily_history_does_not_automatically_switch_vendor(monkeypatch):
    store = InMemoryStore()
    store.set_state('long-history:v3:SPY',
                    synthetic_history('SPY', now=datetime(2026,11,3,tzinfo=timezone.utc)))
    called = []
    class Broker:
        def daily_bars(self, symbols, **kw):
            called.append((symbols[0], kw['feed']))
            return {symbols[0]:[{'t':'2016-01-04T05:00:00+00:00','c':100.}]}
    monkeypatch.setattr('midas.history.validate_history', lambda *args: None)
    result = daily_history(Broker(), store, ['SPY'],
                           datetime(2026,11,3,22,tzinfo=timezone.utc))
    assert result['SPY'][0]['t'].startswith('2016')
    assert called == [('SPY','sip')]
    assert not any(x.startswith('long-history:v3:') for x in store.reads)


def test_source_failure_backoff_does_not_starve_following_series():
    store=InMemoryStore()
    now=datetime(2026,11,3,22,tzinfo=timezone.utc)
    macro_attempts=[]
    def bad_macro(series,start):
        macro_attempts.append(series)
        raise ValueError('Synthetic outage')
    refresh_macro(store,now,fetcher=bad_macro,max_fetch=1)
    refresh_macro(store,now,fetcher=bad_macro,max_fetch=1)
    assert macro_attempts==['GS10','TB3MS']
    etf_attempts=[]
    def uneven_etfs(symbol,old=None,now=None):
        etf_attempts.append(symbol)
        if symbol=='SPY':
            raise ValueError('Synthetic vendor outage')
        return synthetic_history(symbol,old,now)
    refresh_long_history(store,now,fetcher=uneven_etfs,max_fetch=1)
    refresh_long_history(store,now,fetcher=uneven_etfs,max_fetch=1)
    assert etf_attempts==['SPY','QQQ']
    assert long_history_summary(store)[1]['status']=='staged_unverified'
