"""Synthetic paths verify accounting and isolation, not strategy performance."""
from copy import deepcopy
import numpy as np
from midas.core import Strategy, TRAIN_SHARE, backtest, signal, metrics
from midas.evidence import comparisons, data_fingerprint
from midas.pipeline import evaluate
from test_pipeline import make_bars, setup_store


def test_cost_scenarios_match_full_backtests_and_boundary_accounting():
    bars = make_bars(710)
    prices = np.array([b['c'] for b in bars])
    s = Strategy('reversion', 'reversion', 5, 30)
    lower = int(len(prices) * TRAIN_SHARE) - 1
    held = signal(s, prices)[:-1]
    d = comparisons(prices, held, lower)
    for bps in (8, 16, 32):
        assert d['cost_bps'][str(bps)] == metrics(backtest(s, prices, bps)[lower:])
    raw = prices[1:] / prices[:-1] - 1
    baseline = raw[lower:].copy()
    baseline[0] -= .0008
    assert d['baseline'] == metrics(baseline)
    delayed = np.r_[0., held[:-1]]
    net = delayed * raw - np.abs(np.diff(np.r_[0., delayed])) * .0008
    assert d['one_bar_delay'] == metrics(net[lower:])
    assert d['cost_bps']['32']['total_return'] <= d['cost_bps']['8']['total_return']


def test_future_changes_affect_reporting_but_never_training_selection():
    bars = make_bars(710)
    idea = {'candidates': [Strategy('trend', 'trend', 10, 60),
                           Strategy('reversion', 'reversion', 5, 30)]}
    a = evaluate('SPY', bars, idea, 'daily', 10)
    changed = deepcopy(bars)
    for i in range(int(len(bars)*TRAIN_SHARE), len(bars)):
        changed[i]['c'] *= np.exp(.002 * (i - int(len(bars)*TRAIN_SHARE)))
    b = evaluate('SPY', changed, idea, 'daily', 10)
    assert a['strategy_key'] == b['strategy_key']
    for x, y in zip(a['optimization']['trials'], b['optimization']['trials']):
        for field in ('score', 'train', 'validation_folds', 'informative'):
            assert x[field] == y[field]
        assert x['diagnostics']['reporting_only'] is True
    assert a['data_fingerprint'] != b['data_fingerprint']
    assert a['diagnostics'] != b['diagnostics']
    assert a['holdout_start'] == bars[int(len(bars)*TRAIN_SHARE)]['t']


def test_no_position_has_zero_cost_and_no_fabricated_activity():
    prices = np.exp(np.linspace(4, 5, 500))
    d = comparisons(prices, np.zeros(499), 274)
    assert d['position_changes'] == 0
    assert d['exposure'] == 0
    assert all(m['total_return'] == 0 for m in d['cost_bps'].values())
    assert d['one_bar_delay']['total_return'] == 0


def test_versioned_evidence_is_idempotent_and_preserves_old_experiment(tmp_path, monkeypatch):
    store = setup_store(tmp_path, monkeypatch)
    s = Strategy('trend', 'trend', 10, 60)
    result = evaluate('SPY', make_bars(710), {'candidates': [s]}, 'daily', 10)
    old = deepcopy(result)
    old.pop('evaluation_version')
    old.pop('data_fingerprint')
    store.add_experiment('daily', old)
    store.add_experiment('daily', result)
    store.add_experiment('daily', result)
    store.add_research(result)
    assert len(store.recent_experiments()) == 2
    row = store.strategy_dashboard(['SPY'], [s])[0]['evaluations']['daily']
    assert row['trial']['diagnostics'] == result['diagnostics']
    assert row['data_fingerprint'] == result['data_fingerprint']
    assert row['result']['data_fingerprint'] == row['data_fingerprint']
    assert row['data_coverage'] == result['data_coverage']
    assert row['trial']['period_diagnostics'] == result['period_diagnostics']
    assert row['data_coverage']['bars'] == 710
    # The actual overview route must retain coverage while compacting checks.
    from midas import api
    from midas.alpaca import AlpacaError
    monkeypatch.setenv('MIDAS_API_TOKEN', 'unit-test-only')
    monkeypatch.setattr(api, 'Storage', lambda:store)
    def unavailable(): raise AlpacaError('No test brokerage')
    monkeypatch.setattr(api, 'Alpaca', unavailable)
    overview = api.overview('unit-test-only')
    view = next(r for r in overview['strategies'] if r['key'] == 'SPY:trend:10:60')['evaluations']['daily']
    assert view['data_coverage']['bars'] == 710
    assert 'checks' not in view['trial']['training_robustness']['historical_checks']['scenarios']['base_8bps']
    assert 'checks' in store.recent_experiments()[0]['trials'][0]['training_robustness']['historical_checks']['scenarios']['base_8bps']


def test_fingerprint_does_not_depend_on_unused_bar_fields():
    bars = make_bars(400)
    other = [{**b, 'v': 123} for b in bars]
    assert data_fingerprint(bars) == data_fingerprint(other)


def test_same_timestamp_different_data_cannot_borrow_selected_stress(tmp_path, monkeypatch):
    store = setup_store(tmp_path, monkeypatch)
    s = Strategy('trend', 'trend', 10, 60)
    result = evaluate('SPY', make_bars(710), {'candidates': [s]}, 'daily', 10)
    store.add_experiment('daily', result)
    other = deepcopy(result)
    other['data_fingerprint'] = 'different-input-data'
    store.add_research(other)
    row = store.strategy_dashboard(['SPY'], [s])[0]['evaluations']['daily']
    assert 'result' not in row
    assert row['out_of_sample'] == result['out_of_sample']


def test_complete_catalog_does_not_drop_forward_rows_after_one_hundred(tmp_path, monkeypatch):
    store = setup_store(tmp_path, monkeypatch)
    candidates = [Strategy(f'reversion-{n}', 'reversion', n, 60) for n in range(1, 22)]
    symbols = ['SPY', 'QQQ', 'IWM', 'TLT', 'GLD']
    with store.connect() as db:
        for symbol in symbols:
            for s in candidates:
                db.cursor().execute('INSERT INTO strategy_shadows '
                    '(strategy_key,symbol,bar_time,close_price,signal,created_at) '
                    'VALUES (?,?,?,?,?,?)',
                    (f'{symbol}:{s.family}:{s.fast}:{s.slow}', symbol,
                     '2026-10-19T04:00:00Z', 100., 0., '2026-10-19T21:00:00'))
    catalog = store.strategy_dashboard(symbols, candidates)
    assert len(catalog) == 105
    assert all(row['forward'] is not None for row in catalog)
    assert all(row['forward']['observations'] == 0 for row in catalog)
