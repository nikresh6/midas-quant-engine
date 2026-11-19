"""Research dashboard counters never represent paper qualification."""
from datetime import date
from midas.progress import research_progress, save_quality_snapshot, SNAPSHOT_PREFIX


class Store:
    def __init__(self):
        self.states = {}
        self.qualities = {}
    def get_state(self, key):
        return self.states.get(key)
    def state_once(self, key, value):
        if key in self.states:
            return False
        self.states[key] = value
        return True
    def quality_summaries(self):
        return self.qualities


def test_daily_snapshot_is_immutable():
    store = Store()
    store.qualities = {'SPY:trend:20:80': {'score': 34.5, 'paper_qualified': False}}
    assert save_quality_snapshot(store, date(2026, 11, 17))
    store.qualities['SPY:trend:20:80']['score'] = 90.0
    assert not save_quality_snapshot(store, date(2026, 11, 17))
    assert store.states[SNAPSHOT_PREFIX+'2026-11-17']['scores'] == {'SPY:trend:20:80': 34.5}


def test_registrations_and_changes_are_independent_of_qualification():
    store = Store()
    key = 'SPY:trend:20:80'
    store.states[SNAPSHOT_PREFIX+'2026-11-17'] = {
        'date': '2026-11-17', 'scores': {key: 33.2}}
    store.states['adaptive:decision:2026-11-18:v1'] = {
        'proposals_screened': 4, 'accepted': None}
    rows = [{'symbol': 'SPY', 'key': key, 'family': 'trend', 'fast': 20, 'slow': 80,
             'research_quality': {'score': 34.5, 'status': 'Evaluating'},
             'forward': {'observations': 10, 'return': 0.0125,
                         'excess_total_return': 0.0046}, 'evaluations': {}}]
    pulse = research_progress(store, rows, date(2026, 11, 18))
    assert pulse['registered_ideas_7d'] >= 1
    assert pulse['latest_ideas'][0]['family'] == 'wealth_consensus'
    assert pulse['latest_ideas'][0]['research_only'] is True
    assert pulse['historical_score_comparison_day'] == '2026-11-17'
    assert pulse['leaders'][0]['score_delta'] == 1.3
    assert pulse['leaders'][0]['forward_sessions'] == 10
    assert pulse['leaders'][0]['forward_return'] == 0.0125
    assert pulse['leaders'][0]['forward_excess_etf'] == 0.0046
    assert pulse['leaders'][0]['forward_required'] == 60
    assert pulse['adaptive_7d']['proposals_screened'] == 4


def test_no_previous_snapshot_means_unavailable_not_zero():
    store = Store()
    rows = [{'symbol': 'SPY', 'key': 'SPY:trend:20:80', 'family': 'trend',
             'fast': 20, 'slow': 80, 'research_quality': {'score': 34.5},
             'forward': None, 'evaluations': {}}]
    pulse = research_progress(store, rows, date(2026, 11, 18))
    assert pulse['historical_score_comparison_day'] is None
    assert pulse['leaders'][0]['score_delta'] is None
    assert pulse['leaders'][0]['forward_sessions'] == 0
    assert pulse['leaders'][0]['forward_return'] is None
