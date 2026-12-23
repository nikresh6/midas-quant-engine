from datetime import datetime, timedelta
import pytest
from midas.v5 import intraday as live, intraday_study as study
from test_v5_intraday import DAYS


def bars(path):
    """{symbol: {session: {minute: bar}}} for every regular 5-minute bar."""
    out = {}
    for d in DAYS:
        for m in range(570, 960, 5):
            o, c = path(d, m), path(d, m+5)
            t = datetime(d.year, d.month, d.day, m//60, m % 60, tzinfo=live.NY)
            out.setdefault(d.isoformat(), {})[m] = {'t': t.isoformat(), 'o': o, 'h': max(o, c), 'l': min(o, c), 'c': c, 'v': 1000}
    return {s: out for s in live.SYMBOLS}


CAL = [{'date': d.isoformat(), 'open': '09:30', 'close': '16:00'} for d in DAYS]


def path(breakout):
    return lambda d, m: 100*(1+.002*((m-570)/390)*(1 if d.day % 2 else -1)) if d != DAYS[-1] else 100*(1+breakout*(m-570)/390)


def test_replay_fills_when_the_live_job_would_have(monkeypatch):
    seen = []
    real = live.execute
    monkeypatch.setattr(live, 'execute', lambda s, sym, side, price, session, minute, why: (seen.append((side, session, minute)), real(s, sym, side, price, session, minute, why)))
    s = study.advance(study.initial(), bars(path(.03)), CAL)
    buys = [m for side, d, m in seen if side == 'buy' and d == DAYS[-1].isoformat()]
    # Judged at 10:00, public by 10:16, stored at 10:20, first bar starting afterwards is 10:25.
    assert buys and buys[0] == 625
    assert s['net'][-1] > 0 and 0 < s['share'][-1] <= 1 and len(s['net']) == len(DAYS)-live.LOOKBACK
    assert not s['book']['positions'] and not s['book']['orders']


def test_replay_never_reads_ahead():
    whole = study.advance(study.initial(), bars(path(.03)), CAL)
    parts = study.initial()
    b = bars(path(.03))
    for a in range(0, len(DAYS), 7):
        keep = {d.isoformat() for d in DAYS[a:a+7]}
        parts = study.advance(parts, {s: {d: v for d, v in x.items() if d in keep} for s, x in b.items()}, CAL[a:a+7])
    assert parts['net'] == whole['net'] and parts['control'] == whole['control']


def test_missing_day_is_counted_not_filled():
    b = bars(path(0.))
    gone = DAYS[16].isoformat()
    b = {s: {d: v for d, v in x.items() if d != gone} for s, x in b.items()}
    s = study.advance(study.initial(), b, CAL)
    assert s['missing'] == 1 and len(s['net']) == len(DAYS)-live.LOOKBACK-1


def test_pass_mark_is_strict():
    import numpy as np
    rng = np.random.default_rng(1)
    s = {**study.initial(), 'first': 'a', 'last': 'b', 'share': [.2]*1500, 'control': [0.]*1500}
    luck = study.judge({**s, 'net': list(rng.normal(.0001, .004, 1500))}, datetime(2026, 12, 23))
    skill = study.judge({**s, 'net': list(rng.normal(.001, .004, 1500))}, datetime(2026, 12, 23))
    assert not luck['passed'] and skill['passed'] and skill['label'] == 'Historical simulation'


class Broker:
    def __init__(self):
        self.b = bars(path(.0))

    def get(self, p, data=False, params=None):
        if p == '/v2/calendar':
            return [r for r in CAL if params['start'] <= r['date'] <= params['end']]
        return {'bars': {s: [r for d in x.values() for r in d.values() if params['start'] <= r['t'] < params['end']] for s, x in self.b.items()}}


def test_runs_only_at_night_and_resumes(store, monkeypatch):
    monkeypatch.setattr(study, 'FIRST', DAYS[0].isoformat())
    monkeypatch.setattr(study, 'LAST', DAYS[-1].isoformat())
    monkeypatch.setattr(study, 'CHUNK_DAYS', 9)
    noon, night = datetime(2026, 12, 22, 17, tzinfo=live.timezone.utc), datetime(2026, 12, 23, 3, tzinfo=live.timezone.utc)
    assert study.run_step(store, Broker(), [], noon)['status'] == 'waiting_for_close'
    n = 0
    while study.run_step(store, Broker(), [], night+timedelta(minutes=5*n))['status'] == 'completed':
        n += 1
        assert n < 20
    assert study.progress(store)['done'] == 1. and store.get_state(study.RESULT)['passed'] is False
    assert study.run_step(store, Broker(), [], night+timedelta(hours=2))['status'] == 'already_saved'
