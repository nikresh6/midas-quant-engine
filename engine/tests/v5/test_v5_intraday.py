from datetime import datetime, timedelta, timezone
import pytest
from midas.v5 import intraday as m

NY = m.NY


def weekdays(n, end=datetime(2026, 10, 20)):
    out, d = [], end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.date())
        d -= timedelta(days=1)
    return out[::-1]


DAYS = weekdays(20)


def price(day, minute, breakout):
    if day != DAYS[-1]:
        return 100*(1+.002*((minute-570)/390)*(1 if day.day % 2 else -1))
    return 100*(1+breakout*min(1, (minute-570)/60))


class Broker:
    def __init__(self, breakout=.02):
        self.breakout, self.calls = breakout, 0

    def get(self, path, data=False, params=None):
        self.calls += 1
        step = 5 if params['timeframe'] == '5Min' else 30
        a, b = datetime.fromisoformat(params['start']), datetime.fromisoformat(params['end'])
        rows = []
        for d in DAYS:
            for minute in range(570, 960, step):
                t = datetime(d.year, d.month, d.day, minute//60, minute % 60, tzinfo=NY)
                if a <= t and t+timedelta(minutes=step) <= b:
                    o, c = price(d, minute, self.breakout), price(d, minute+step, self.breakout)
                    rows.append({'t': t.astimezone(timezone.utc).isoformat(), 'o': o, 'h': max(o, c), 'l': min(o, c), 'c': c, 'v': 1000})
        return {'bars': {s: rows for s in m.SYMBOLS}}


CAL = [{'date': d.isoformat(), 'open': '09:30', 'close': '16:00'} for d in DAYS]


def at(h, mi, day=DAYS[-1]):
    return datetime(day.year, day.month, day.day, h, mi, tzinfo=NY).astimezone(timezone.utc)


def test_mark_is_never_judged_before_data_is_public(store):
    assert m.run_step(store, Broker(), CAL, at(10, 10))['status'] == 'before_first_mark'
    assert m.run_step(store, Broker(), CAL, at(10, 17))['mark'] == 600


def test_breakout_enters_after_decision_and_is_flat_at_close(store):
    b = Broker(.02)
    m.run_step(store, b, CAL, at(10, 17))
    s = store.get_state(m.STATE)
    assert len(s['orders']) == 2 and not s['positions']
    m.run_step(store, b, CAL, at(10, 42))
    s = store.get_state(m.STATE)
    assert set(s['positions']) == set(m.SYMBOLS) and all(p['minute'] == 10*60+20 for p in s['positions'].values())
    assert m.run_step(store, b, CAL, at(16, 20))['final']
    s = store.get_state(m.STATE)
    assert not s['positions'] and len(s['trades']) == 2 and s['equity'] == pytest.approx(s['cash'])
    assert s['trades'][0]['exit'] == pytest.approx(102)


def test_quiet_day_makes_no_trade_and_no_repeat_requests(store):
    b = Broker(.0)
    m.run_step(store, b, CAL, at(10, 17))
    n = b.calls
    assert m.run_step(store, b, CAL, at(10, 22))['status'] == 'already_running_or_complete' and b.calls == n
    m.run_step(store, b, CAL, at(16, 20))
    s = store.get_state(m.STATE)
    assert s['equity'] == m.CAPITAL and s['history'][-1]['session'] == DAYS[-1].isoformat()


def test_outcome_does_not_depend_on_later_bars():
    rows = Broker().get('', params={'timeframe': '30Min', 'start': at(0, 0, DAYS[0]).isoformat(), 'end': at(16, 0).isoformat()})['bars']['SPY']
    days = m.by_session(rows, 30)
    full = m.judge(days, DAYS[-1].isoformat(), 660, False)
    cut = {d: {k: v for k, v in b.items() if d != DAYS[-1].isoformat() or k < 660} for d, b in days.items()}
    assert m.judge(cut, DAYS[-1].isoformat(), 660, False) == full
