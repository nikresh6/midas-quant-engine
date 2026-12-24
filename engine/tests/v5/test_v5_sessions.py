"""Short days, holidays and weekends: orders fill at the right day's opening price, and the page can name that day."""
from datetime import date, datetime, timedelta, timezone
import numpy as np
import pytest
from fastapi.testclient import TestClient
from midas.market_freshness import completed_session
from midas.v5 import adaptive, etf_runtime as etf, funds, jobs, quant, sessions
from midas.v5.etf_runtime import NY, next_open_deadline

CLOSED = {'2025-12-25', '2026-01-01', '2026-11-26', '2026-12-25', '2027-01-01'}
SHORT = {'2026-11-27', '2026-12-24'}
DAYS = [d.isoformat() for d in (date(2015, 12, 28)+timedelta(n) for n in range(4030)) if d.weekday() < 5 and d.isoformat() not in CLOSED and d <= date(2027, 1, 8)]


def rows(a, b):
    return [{'date': d, 'open': '09:30', 'close': '13:00' if d in SHORT else '16:00'} for d in DAYS if a <= d <= b]


def at(day, clock):
    return datetime.fromisoformat(f'{day}T{clock}').replace(tzinfo=NY).astimezone(timezone.utc)


class Exchange:
    """Prices as the provider gives them: a bar for today exists at once and is wrong until the session ends."""
    def __init__(self):
        rng, self.bars, self.asked = np.random.default_rng(4), {}, 0
        for i, s in enumerate(quant.UNIVERSE):
            close = 80*np.exp(np.cumsum(rng.normal(.0004, .004+.001*i, len(DAYS))))
            self.bars[s] = (np.r_[80., close[:-1]]*np.exp(rng.normal(0, .004, len(DAYS))), close)

    def get(self, path, data=False, params=None):
        assert path == '/v2/calendar'
        self.asked += 1
        return rows(params['start'], params['end'])

    def daily_bars(self, symbols, start=None, now=None, feed=None, **_):
        out = {}
        for s in symbols:
            o, c = self.bars[s]
            out[s] = []
            for i, d in enumerate(DAYS):
                if d < start[:10] or at(d, '09:30') > now:
                    continue
                ended = now >= at(d, '13:00' if d in SHORT else '16:00')
                last = c[i] if ended else c[i]*1.5
                out[s].append({'t': d+'T05:00:00Z', 'o': float(o[i]), 'c': float(last), 'h': float(max(o[i], last)*1.01), 'l': float(min(o[i], last)*.99), 'v': 1e6})
        return out


@pytest.fixture(scope='module')
def exchange():
    return Exchange()


def evening(store, broker, day, clock='17:00'):
    now = at(day, clock)
    calendar = rows((now.date()-timedelta(days=14)).isoformat(), day)
    return [run(store, broker, calendar, now)['status'] for run in (etf.run_step, adaptive.run_step)]


def test_a_short_day_a_holiday_and_new_year_fill_at_the_right_open(store, exchange):
    assert evening(store, exchange, '2026-12-23') == ['completed', 'completed']
    decided = store.get_state(adaptive.STATE)['ledgers'][adaptive.SPY]['pending']
    assert decided['session'] == '2026-12-23' and decided['targets']
    # During the short session, and after its 1 PM close, nothing is recorded from unfinished prices.
    for clock in ('09:35', '12:45', '13:05', '16:25'):
        assert 'completed' not in evening(store, exchange, '2026-12-24', clock)
    assert evening(store, exchange, '2026-12-24', '16:35') == ['completed', 'completed']
    for quiet in ('2026-12-25', '2026-12-26', '2026-12-27'):
        assert 'completed' not in evening(store, exchange, quiet)
    for day in [d for d in DAYS if '2026-12-28' <= d <= '2027-01-06']:
        assert evening(store, exchange, day) == ['completed', 'completed'], day
    books = {**store.get_state(etf.STATE)['ledgers'], **store.get_state(adaptive.STATE)['ledgers']}
    checked = set()
    for name, ledger in books.items():
        assert [r['session'] for r in ledger['history']] == [d for d in DAYS if '2026-12-23' <= d <= '2027-01-06'], name
        for f in ledger['fills']:
            i = DAYS.index(f['session'])
            assert f['decided'] == DAYS[i-1], (name, f['symbol'])
            assert f['price'] == pytest.approx(exchange.bars[f['symbol']][0][i], rel=1e-9), (name, f['symbol'], f['session'])
            checked.add(f['session'])
    assert '2026-12-24' in checked and store.get_state(etf.STATE)['gaps'] == store.get_state(adaptive.STATE)['gaps'] == []


def test_a_plan_made_on_christmas_eve_waits_for_monday():
    calendar = rows('2026-12-14', '2026-12-28')
    for day, clock, ahead in (('2026-12-24', '17:00', True), ('2026-12-25', '10:00', True), ('2026-12-27', '23:00', True), ('2026-12-28', '09:29', True), ('2026-12-28', '09:30', False)):
        assert next_open_deadline(calendar, '2026-12-24', at(day, clock)) is ahead, (day, clock)
    assert completed_session(rows('2026-12-14', '2026-12-24'), at('2026-12-24', '13:35')) == '2026-12-23'
    assert completed_session(rows('2026-12-14', '2026-12-24'), at('2026-12-24', '16:30')) == '2026-12-24'
    assert completed_session(rows('2026-12-14', '2026-12-24'), at('2026-12-27', '12:00')) == '2026-12-24'


def test_the_calendar_is_asked_once_a_day_and_covers_the_holidays(store, exchange):
    before = exchange.asked
    assert sessions.run_step(store, exchange, [], at('2026-12-24', '00:05'))['status'] == 'completed'
    for clock in ('00:10', '09:30', '16:35', '23:55'):
        assert sessions.run_step(store, exchange, [], at('2026-12-24', clock))['status'] == 'already_saved'
    assert exchange.asked == before+1
    saved = sessions.view(store)
    assert next(r for r in saved if r['date'] == '2026-12-24') == {'date': '2026-12-24', 'open': '09:30', 'close': '13:00'}
    assert [r['date'] for r in saved if '2026-12-23' < r['date'] < '2026-12-30'] == ['2026-12-24', '2026-12-28', '2026-12-29']
    assert sessions.run_step(store, exchange, [], at('2026-12-25', '00:05'))['status'] == 'completed'


def test_a_failed_calendar_keeps_the_last_one_and_never_stops_the_funds(store, exchange):
    sessions.run_step(store, exchange, [], at('2026-12-23', '00:05'))
    kept = sessions.view(store)

    class Down:
        def get(self, *a, **k):
            raise TimeoutError()
    with pytest.raises(TimeoutError):
        sessions.run_step(store, Down(), [], at('2026-12-24', '00:05'))
    assert sessions.view(store) == kept and any(r['date'] == '2027-01-04' for r in kept)
    out = jobs.tick(store, Down(), [], at('2026-12-24', '01:05'))
    assert {'job': 'v5:sessions', 'status': 'failed', 'error_type': 'TimeoutError'} in out
    assert not [x for x in out if x['job'].startswith('v5:fund') and x['status'] == 'failed']


@pytest.mark.parametrize('bad', [None, [], [{'date': 'soon', 'open': '09:30', 'close': '16:00'}], [{'date': '2026-12-24', 'open': '13:00', 'close': '09:30'}],
                                 [{'date': '2026-12-24', 'open': '9:30', 'close': '16:00'}], [{'date': '2026-12-24', 'open': '09:30', 'close': '16:00'}]*2, [{'date': '2026-12-24'}]])
def test_a_malformed_calendar_is_refused(bad):
    with pytest.raises((ValueError, KeyError, TypeError)):
        sessions.clean(bad)


def test_the_page_receives_the_calendar(store, exchange, monkeypatch):
    monkeypatch.setenv('MIDAS_API_TOKEN', 'secret')
    monkeypatch.setenv('MIDAS_LOCAL_VALIDATION', 'true')
    from midas.api import app
    head = {'x-midas-token': 'secret'}
    assert TestClient(app).get('/v1/v5/overview', headers=head).json()['sessions'] == []
    sessions.run_step(store, exchange, [], at('2026-12-24', '00:05'))
    assert TestClient(app).get('/v1/v5/overview', headers=head).json()['sessions'] == sessions.view(store)


def test_the_overnight_pass_knows_a_short_day_from_a_holiday():
    from midas.experimental_funds import preopen_window
    assert preopen_window(rows('2026-12-14', '2026-12-24'), at('2026-12-24', '09:05')) == ('2026-12-23', '2026-12-24')
    assert preopen_window(rows('2026-12-14', '2026-12-28'), at('2026-12-28', '09:05')) == ('2026-12-24', '2026-12-28')
    assert not preopen_window(rows('2026-12-14', '2026-12-24'), at('2026-12-25', '09:05'))
