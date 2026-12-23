from datetime import date, datetime, timedelta, timezone
import pytest
from midas import alternative_ingestion as a, experimental_funds as funds

NOW = datetime(2026, 12, 23, 14, 5, tzinfo=timezone.utc)


class Store:
    def __init__(self):
        self.d, self.jobs = {}, set()

    def get_state(self, k):
        return self.d.get(k)

    def set_state(self, k, v):
        self.d[k] = v

    def claim_job(self, k):
        if k in self.jobs:
            return False
        self.jobs.add(k)
        return True

    def complete_job(self, *x):
        pass


def test_real_daily_index_format_is_read():
    text = """Description:           Daily Index of EDGAR Dissemination Feed
CIK|Company Name|Form Type|Date Filed|File Name
--------------------------------------------------------------------------------
936468|LOCKHEED MARTIN CORP|8-K|20261221|edgar/data/936468/0000936468-26-000101.txt
936468|LOCKHEED MARTIN CORP|8-K|20261220|edgar/data/936468/0000936468-26-000100.txt
"""
    issuers = {'LMT': {'cik': 936468, 'name': 'LOCKHEED MARTIN CORP'}}
    out = a.parse_index(text.encode(), date(2026, 12, 21), issuers)
    assert out['index_8k'] == 1 and [r['form'] for r in out['rows']] == ['8-K']
    with pytest.raises(ValueError):
        a.parse_index(b'<html>blocked</html>', date(2026, 12, 21), issuers)


def test_contract_age_is_recent_or_newly_public_never_between():
    today = date(2026, 12, 23)
    ok = lambda days, agency: a.contract_age_allowed(today-timedelta(days=days), agency, today)
    assert ok(5, 'NASA') and ok(5, 'Department of Defense') and ok(90, 'Department of Defense')
    assert not ok(90, 'NASA') and not ok(60, 'Department of Defense') and not ok(120, 'Department of Defense') and not ok(-1, 'NASA')


def award(day, name='THE BOEING COMPANY', amount=5e7, uid='X1'):
    return {'Recipient Name': name, 'Mod': 'P1', 'Action Date': str(day), 'Transaction Amount': amount, 'Awarding Agency': a.DEFENCE_AGENCY, 'generated_internal_id': uid, 'Award ID': uid}


def test_defence_awards_are_matched_once_and_read_twice(monkeypatch):
    calls = []
    class R:
        status_code = 200
        def __init__(self, rows):
            self.rows = rows
        def raise_for_status(self):
            pass
        def json(self):
            return {'results': self.rows, 'page_metadata': {'hasNext': False}}
    def post(url, json=None, timeout=None):
        d = json['filters']['time_period'][0]['start_date']
        calls.append(d)
        return R([award(d, uid='U'+d), award(d, 'UNKNOWN LLC', uid='V'+d)])
    monkeypatch.setattr(a.requests, 'post', post)
    store, names = Store(), {a.normalized(n): t for n, t in a.DEFENCE_NAMES.items()}
    for k in range(4):
        events, info = a.defence_contracts(store, names, {}, funds.COMPANIES, NOW+timedelta(minutes=k))
    assert len(calls) == 8 == len(set(calls)) and len(events) == 8 and {e['symbol'] for e in events} == {'BA'}
    assert info['defence_days_read'] == 8 and events[0]['observed_at'][:10] == '2026-12-23' and '90 days' in events[0]['caveat']
    first = {e['id']: e['observed_at'] for e in events}
    events, _ = a.defence_contracts(store, names, {}, funds.COMPANIES, NOW+timedelta(days=1, minutes=5))
    again = {e['id']: e['observed_at'] for e in events}
    assert all(again[k] == v for k, v in first.items() if k in again)


def test_defence_failure_is_visible(monkeypatch):
    def post(*x, **k):
        raise a.requests.Timeout('slow')
    monkeypatch.setattr(a.requests, 'post', post)
    events, info = a.defence_contracts(Store(), {}, {}, {}, NOW)
    assert events == [] and info['defence_errors'] and info['defence_days_read'] == 0


CAL = [{'date': d, 'open': '09:30', 'close': '16:00'} for d in ('2026-12-21', '2026-12-22', '2026-12-23')]


def test_overnight_window():
    at = lambda h, m=0: datetime(2026, 12, 23, h, m, tzinfo=timezone.utc)
    assert funds.preopen_window(CAL, at(11)) == ('2026-12-22', '2026-12-23')
    assert funds.preopen_window(CAL, at(10, 59)) is None and funds.preopen_window(CAL, at(14, 30)) is None
    assert funds.preopen_window(CAL[:-1], at(12)) is None


def test_overnight_reads_only_new_events_and_changes_no_fund(monkeypatch):
    store = Store()
    alt = {'last_session': '2026-12-22', 'seen': ['old'], 'positions': {}, 'cash': 1.}
    events = [{'id': i, 'symbol': 'LMT', 'source': 'SEC Form 4', 'observed_at': NOW.isoformat(), 'amount': 1e6, 'title': i} for i in ('old', 'new')]
    store.d[funds.SCAN_KEY] = {'events': events, 'checked_at': NOW.isoformat()}
    monkeypatch.setattr(funds, 'discovery', lambda s, n: {'status': 'discovery_completed'})
    monkeypatch.setattr(funds, 'read_funds', lambda s: {'alternative': alt, 'events': []})
    from midas import event_scoring, alternative_alpha
    def moves(broker, symbols, day, now, context):
        context['LMT'] = {'liquidity_proxy_passed': True}
        return {'LMT': .03, 'SPY': .01}
    monkeypatch.setattr(event_scoring, 'recent_moves', moves)
    monkeypatch.setattr(a, 'fundamentals', lambda *x: ({}, {}))
    monkeypatch.setattr(alternative_alpha, 'assessment', lambda *x: {'context': {}})
    assert funds.overnight(store, None, CAL, NOW-timedelta(minutes=10))['status'] == 'discovery_completed'
    before = dict(alt)
    assert funds.overnight(store, None, CAL, NOW)['status'] == 'completed'
    saved = store.d[funds.OVERNIGHT]
    assert [s['signal_id'] for s in saved['signals']] == ['new'] and saved['signals'][0]['market_context']['relative_five_session_move'] == pytest.approx(.02)
    assert alt == before and saved['session'] == '2026-12-22'
    assert funds.overnight(store, None, CAL, NOW+timedelta(minutes=5))['status'] == 'already_saved'
