"""Generated session fixtures are unit-test data, never performance evidence."""
from datetime import datetime, timedelta, timezone
import pytest
from midas.alpaca import Alpaca, AlpacaError
from midas.history import daily_history, validate_history, completed_cutoff, HISTORY_START
from midas.storage import Storage
from midas.periods import period_diagnostics
import numpy as np

NOW = datetime(2026, 10, 23, 15, tzinfo=timezone.utc)


def fixture_bars():
    d, end = datetime(2016, 1, 4, 5, tzinfo=timezone.utc), datetime(2026, 10, 23, tzinfo=timezone.utc)
    bars = []
    while d < end:
        if d.weekday() < 5:
            bars.append({'t':d.isoformat(), 'c':100.})
        d += timedelta(days=1)
    return bars


def test_persistent_cache_reused_then_refreshed_as_complete_adjusted_snapshot(tmp_path, monkeypatch):
    monkeypatch.delenv('TIDB_HOST', raising=False)
    monkeypatch.setenv('MIDAS_ENV', 'development')
    monkeypatch.setenv('MIDAS_SQLITE_PATH', str(tmp_path/'cache.db'))
    calls = []
    class Broker:
        def daily_bars(self, symbols, **kw):
            calls.append(kw)
            assert kw['feed'] == 'sip'
            assert kw['start'] == HISTORY_START if len(calls)==1 else kw['start'] > HISTORY_START
            return {s:[b for b in fixture_bars() if b['t']>=kw['start']] for s in symbols}
    a = daily_history(Broker(), Storage(), ['SPY'], NOW)
    b = daily_history(Broker(), Storage(), ['SPY'], NOW+timedelta(minutes=45))
    assert a == b and len(calls) == 1
    daily_history(Broker(), Storage(), ['SPY'], NOW+timedelta(days=1))
    assert len(calls) == 2  # Incremental overlap is checked against the same adjusted vintage.


def test_missing_symbol_aborts_before_cache_write():
    class Store:
        def get_state(self, key): return None
        def set_state(self, *args): pytest.fail('Partial batch was cached')
    class Broker:
        def daily_bars(self, symbols, **kwargs): return {'SPY':fixture_bars()}
    with pytest.raises(AlpacaError, match='empty'):
        daily_history(Broker(), Store(), ['SPY', 'QQQ'], NOW)


@pytest.mark.parametrize('mutation', ['short', 'duplicate', 'gap', 'stale', 'nan', 'future'])
def test_rejects_incomplete_or_invalid_history(mutation):
    b = fixture_bars()
    if mutation == 'short': b = b[-953:]
    if mutation == 'duplicate': b.insert(1, b[0])
    if mutation == 'gap': del b[100:120]
    if mutation == 'stale': b = b[:-10]
    if mutation == 'nan': b[1]['c'] = float('nan')
    if mutation == 'future': b.append({'t':'2026-10-23T04:00:00Z','c':100})
    with pytest.raises(AlpacaError): validate_history(b, completed_cutoff(NOW))


def test_adapter_paginates_and_removes_incomplete_session(monkeypatch):
    broker = Alpaca('unit-test', 'unit-test')
    calls = []
    def get(path, data, params):
        calls.append(params.copy())
        assert params['adjustment'] == 'all' and params['feed'] == 'sip'
        if len(calls) == 1:
            return {'bars':{'SPY':[{'t':'2016-01-04T05:00:00Z','c':100}]},'next_page_token':'next'}
        return {'bars':{'SPY':[{'t':'2026-10-23T04:00:00Z','c':105}],
                        'QQQ':[{'t':'2016-01-04T05:00:00Z','c':100}]}}
    monkeypatch.setattr(broker, 'get', get)
    data = broker.daily_bars(['SPY','QQQ'], start=HISTORY_START, now=NOW, feed='sip')
    assert calls[1]['page_token'] == 'next'
    assert len(data['SPY']) == len(data['QQQ']) == 1
    assert calls[0]['start'] == HISTORY_START


@pytest.mark.parametrize('repeating', [True, False])
def test_pagination_never_silently_truncates(monkeypatch, repeating):
    broker = Alpaca('unit-test','unit-test')
    calls = []
    def get(*args, **kwargs):
        calls.append(1)
        return {'bars':{}, 'next_page_token':'same' if repeating else str(len(calls))}
    monkeypatch.setattr(broker,'get',get)
    with pytest.raises(AlpacaError, match='pagination'):
        broker.daily_bars(['SPY'], start=HISTORY_START, now=NOW, feed='sip')


def test_periods_label_training_and_keep_rolling_checks_in_holdout():
    bars = fixture_bars()
    net = np.zeros(len(bars)-1)
    lower = int(len(bars)*.55)-1
    report = period_diagnostics(bars, net, lower)
    assert report['regimes'][0]['partition'] == 'training'
    assert report['regimes'][2]['partition'] == 'holdout'
    assert report['rolling_holdout']
    assert all(r['bars']==252 and r['partition']=='holdout' and r['start']>=bars[lower+1]['t'][:10]
               for r in report['rolling_holdout'])
    assert report['independent'] is False and report['parameters_refit'] is False
    short = period_diagnostics(bars[-953:], net[-952:], 523)
    assert all(r['status']=='insufficient' for r in short['regimes'])


def test_dashboard_preserves_totals_without_resending_raw_checks():
    from midas.diagnostics import dashboard_payload
    raw = {'historical_checks':{'completed_checks':100,'profitable_checks':60,
           'score':.3,'scenarios':{'base':{'profitable_checks':15,'checks':[{'sharpe':1}]*25}}}}
    data = {'strategies':[raw], 'research':[raw]}
    small = dashboard_payload(data)
    assert small['strategies'][0]['historical_checks']['completed_checks'] == 100
    assert small['research'][0]['historical_checks']['score'] == .3
    assert 'checks' not in small['strategies'][0]['historical_checks']['scenarios']['base']
    assert len(data['strategies'][0]['historical_checks']['scenarios']['base']['checks']) == 25
