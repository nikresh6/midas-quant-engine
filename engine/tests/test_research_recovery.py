"""Regression tests for no-migration research recovery; synthetic fixtures only."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import pytest

from midas.adaptive import _screen_key
from midas.alpaca import AlpacaError
from midas.core import Strategy
from midas.hourly_history import hourly_history


class Store:
    def __init__(self, states, reject_archive=False):
        self.states = deepcopy(states)
        self.reject_archive = reject_archive
    def get_state(self, key):
        return deepcopy(self.states.get(key))
    def state_once(self, key, value):
        if self.reject_archive:
            return False
        if key in self.states:
            return False
        self.states[key] = deepcopy(value)
        return True
    def set_state(self, key, value):
        self.states[key] = deepcopy(value)


class Broker:
    def __init__(self, recent, full):
        self.recent, self.full = recent, full
        self.calls = []
    def hourly_bars(self, symbols, days):
        self.calls.append((list(symbols), days))
        return deepcopy(self.recent if len(self.calls) == 1 else self.full)


def fixtures():
    start = datetime.now(timezone.utc) - timedelta(days=12)
    bars = [{'t': (start + timedelta(hours=i)).isoformat(), 'c': 100. + i}
            for i in range(10)]
    key = 'hourly-history:v3:SPY'
    boundary_key = 'research-boundary:v3:hourly:SPY'
    states = {key: {'bars': bars[:8]},
              boundary_key: {'first_bar': bars[0]['t'], 'training_end': bars[3]['t'], 'count': 4},
              'unrelated-evidence': {'observations': 225}}
    revised = [{**b, 'c': b['c'] * .99} for b in bars]
    return key, boundary_key, states, bars, revised


def test_screen_key_fits_tidb_and_preserves_identity():
    parent = Strategy('trend', 'trend', 20, 80)
    child = Strategy('trend', 'trend', 23, 80)
    other = Strategy('trend', 'trend', 17, 80)
    key = _screen_key('a' * 64, parent, child)
    assert len(key) <= 120
    assert key == _screen_key('a' * 64, parent, child)
    assert key != _screen_key('b' * 64, parent, child)
    assert key != _screen_key('a' * 64, parent, other)
    assert key != _screen_key('a' * 64, child, parent)


def test_append_only_does_not_archive_or_move_boundary():
    key, boundary, states, bars, _ = fixtures()
    store = Store(states)
    broker = Broker({'SPY': bars[5:]}, {})
    metadata = {}
    assert hourly_history(broker, store, ['SPY'], metadata)['SPY'] == bars
    assert len(broker.calls) == 1
    assert store.states[boundary] == states[boundary]
    assert not any(k.startswith('hourly-archive:') for k in store.states)
    assert not metadata['SPY']['revision']


def test_revised_prices_archive_and_verify_before_activation():
    key, boundary, states, _, revised = fixtures()
    store = Store(states)
    broker = Broker({'SPY': revised[5:]}, {'SPY': revised})
    metadata = {}
    assert hourly_history(broker, store, ['SPY'], metadata)['SPY'] == revised
    archive = metadata['SPY']['archive_key']
    assert store.states[archive] == states[key]
    assert store.states[boundary] == states[boundary]
    assert store.states['unrelated-evidence'] == states['unrelated-evidence']
    assert store.states[key]['bars'] == revised
    assert metadata['SPY']['scope'] == 'retrospective_revised_history_only'
    assert len(archive) <= 120 and len(broker.calls) == 2
    # The identical next vendor update should not create another archive.
    hourly_history(Broker({'SPY': revised[5:]}, {}), store, ['SPY'])
    assert sum(k.startswith('hourly-archive:') for k in store.states) == 1


@pytest.mark.parametrize('damage', ['missing_first', 'missing_middle', 'recent_mismatch', 'invalid_close'])
def test_invalid_refresh_leaves_all_states_unchanged(damage):
    _, _, states, _, revised = fixtures()
    store = Store(states)
    full = deepcopy(revised)
    if damage == 'missing_first':
        full.pop(0)
    elif damage == 'missing_middle':
        full.pop(2)
    elif damage == 'recent_mismatch':
        full[-1]['c'] += 1.
    else:
        full[2]['c'] = 0.
    with pytest.raises(AlpacaError):
        hourly_history(Broker({'SPY': revised[5:]}, {'SPY': full}), store, ['SPY'])
    assert store.states == states


def test_archive_failure_never_changes_active_cache():
    _, _, states, _, revised = fixtures()
    store = Store(states, reject_archive=True)
    with pytest.raises(AlpacaError, match='archive readback'):
        hourly_history(Broker({'SPY': revised[5:]}, {'SPY': revised}), store, ['SPY'])
    assert store.states == states
