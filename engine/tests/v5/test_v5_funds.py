import importlib.util
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest
from midas import simulation as sim
from midas.v5 import etf_runtime as etf, funds, ledger as book, thesis as model, thesis_runtime as alt
from midas.v5.presentation import main_fund, main_trade, market as chart, overview

UTC = timezone.utc


def old_fund(session, positions, cash, history=(), **extra):
    f = {**sim.empty(), 'cash': cash, 'positions': positions, 'last_session': session, 'valuation_complete': True, 'strategy_id': 'x', **extra}
    f['equity'] = cash+sum(p['qty']*p['mark'] for p in positions.values())
    f['history'] = [*history, {'session': session, 'equity': f['equity'], 'complete': True}]
    return f


def held(qty, entry, mark, since, title='Old reason'):
    return {'qty': qty, 'entry': entry, 'mark': mark, 'entry_session': since, 'reason': {'title': title, 'id': 'old-event'}}


class Broker:
    def __init__(self, market):
        self.market, self.calls = market, []

    def daily_bars(self, symbols, start=None, now=None, feed=None):
        self.calls.append(list(symbols))
        return {s: [b for b in self.market[s] if start[:10] <= b['t'][:10] <= now.date().isoformat()] for s in symbols if s in self.market}


def prepare(store, market, n=701, quarantine=False):
    d = market['SPY'][n-1]['t'][:10]
    price = lambda s: market[s][n-1]['c']
    p = {'SPY': held(4., price('SPY')*.9, price('SPY'), market['SPY'][n-9]['t'][:10])}
    if quarantine:
        p['SPY']['price_quarantine'] = {'reason': 'split'}
    earlier = [{'session': market['SPY'][n-3]['t'][:10], 'equity': 10400., 'complete': True}, {'session': market['SPY'][n-2]['t'][:10], 'equity': 9900., 'complete': True}]
    quant = old_fund(d, p, 9000., earlier, pending={'QQQ': {'side': 'buy', 'session': d, 'budget': 2000., 'reason': {}}}, peak_complete_equity=10400.)
    spy = old_fund(d, {'SPY': held(20., price('SPY'), price('SPY'), d)}, 10.)
    store.set_state(funds.OLD['quant'], {'last_session': d, 'primary': quant, 'shadows': {}, 'benchmark': spy})
    store.set_state(funds.OLD['alternative'], {'last_session': d, 'primary': old_fund(d, {}, 10_000.), 'shadows': {}, 'benchmark': spy})
    return d, quant


def close(market, store, n, broker=None):
    d = market['SPY'][n-1]['t'][:10]
    now = datetime.fromisoformat(d).replace(hour=22, tzinfo=UTC)
    cal = [{'date': r['t'][:10], 'open': '09:30', 'close': '16:00'} for r in market['SPY'][n-10:n]]
    etf.run_step(store, None, cal, now, {s: r[:n] for s, r in market.items()})
    return funds.run_quant(store, broker or Broker(market), cal, now)


def test_handover_is_exact_and_leaves_the_old_record_alone(store, market):
    d, old = prepare(store, market)
    before = store.get_state(funds.OLD['quant'])
    r = close(market, store, 701)
    assert r['status'] == 'completed' and r['handover']
    s = store.get_state(funds.STATE+'quant')
    assert s['ledger']['equity'] == pytest.approx(old['equity'], abs=1e-6) and s['ledger']['cash'] == 9000.
    assert s['ledger']['holdings']['SPY']['basis'] == pytest.approx(4*old['positions']['SPY']['entry'])
    assert s['ledger']['peak'] == pytest.approx(10400.) and s['ledger']['deepest'] <= 9900/10400-1
    assert store.get_state(funds.OLD['quant']) == before
    # The old rules' own waiting order stays with the old rules.
    assert all(x['strategy'] == 'adaptive-etf-v5' for x in s['ledger']['pending']['reasons'].values())
    assert store.get_state(f'{funds.JOURNAL}quant:{d}')['handover']['primary']['history'] == old['history']


def test_orders_fill_at_the_next_open_and_history_never_changes(store, market):
    prepare(store, market)
    close(market, store, 701)
    first = main_fund(store, 'quant')
    close(market, store, 702)
    s, x = store.get_state(funds.STATE+'quant'), main_fund(store, 'quant')
    assert {f['session'] for f in s['ledger']['fills']} == {market['SPY'][701]['t'][:10]}
    assert all(f['price'] == pytest.approx(market[f['symbol']][701]['o']) for f in s['ledger']['fills'])
    assert x['history'][:len(first['history'])] == first['history'] and len(x['history']) == len(first['history'])+1
    assert [h['equity'] for h in x['history'][:2]] == [10400., 9900.] and x['strategies'][1]['decided_by'] == 'Approved by the owner'
    book.check(s['ledger'])
    assert close(market, store, 702)['status'] == 'already_saved'
    assert {m['portfolio'] for m in chart(store, 'SPY')['markers']} >= {'quant-primary'}


def test_handover_waits_for_a_clean_close(store, market):
    prepare(store, market, quarantine=True)
    assert close(market, store, 701)['status'] == 'waiting_for_complete_prices'
    state = store.get_state(funds.OLD['quant'])
    state['primary']['last_session'] = '2020-01-01'
    store.set_state(funds.OLD['quant'], state)
    assert close(market, store, 701)['status'] == 'waiting_for_old_fund'
    assert main_fund(store, 'quant') is None and overview(store)['funds']['quant'] is None


def test_handover_never_happens_after_the_next_open(store, market):
    prepare(store, market)
    n = 701
    d = market['SPY'][n-1]['t'][:10]
    cal = [{'date': r['t'][:10], 'open': '09:30', 'close': '16:00'} for r in market['SPY'][n-9:n+1]]
    close_ = datetime.fromisoformat(d).replace(hour=22, tzinfo=UTC)
    etf.run_step(store, None, cal[:-1], close_, {s: r[:n] for s, r in market.items()})
    late = datetime.fromisoformat(cal[-1]['date']).replace(hour=16, tzinfo=UTC)
    assert funds.run_quant(store, Broker(market), cal, late)['status'] == 'waiting_for_close'


def test_a_missed_day_is_a_gap_not_an_invented_trade(store, market):
    prepare(store, market)
    close(market, store, 701)
    assert close(market, store, 704)['status'] == 'completed'
    s = store.get_state(funds.STATE+'quant')
    assert len(s['gaps'][0]['sessions']) == 2 and len(s['ledger']['history']) == 4
    assert {f['decided'] for f in s['ledger']['fills']} == {market['SPY'][700]['t'][:10]}


def test_failure_keeps_the_last_state_and_can_retry(store, market):
    prepare(store, market)
    class Down(Broker):
        def daily_bars(self, *a, **k):
            raise RuntimeError('Alpaca is unavailable')
    assert close(market, store, 701, Down(market))['status'] == 'failed'
    assert store.get_state(funds.STATE+'quant')['last_session'] is None
    d = market['SPY'][700]['t'][:10]
    cal = [{'date': r['t'][:10], 'open': '09:30', 'close': '16:00'} for r in market['SPY'][691:701]]
    assert funds.run_quant(store, Broker(market), cal, datetime.fromisoformat(d).replace(hour=23, tzinfo=UTC))['status'] == 'completed'


def test_loss_limit_engages_once_and_always_lets_go():
    g = funds.guard('alternative', None, 10_000.)
    g = funds.guard('alternative', g, 8_990.)
    assert g['on']
    assert funds.guard('alternative', g, 9_400.)['on'] is False
    for _ in range(funds.PATIENCE):
        g = funds.guard('alternative', g, 8_900.)
    assert not g['on'] and g['reference'] == 8_900.
    assert not funds.guard('quant', None, 100.)['on']


def curve(steps):
    out, e = [{'session': 's0000', 'equity': 1e4, 'invested': 1.}], 1e4
    for i, r in enumerate(steps, 1):
        e *= 1+r
        out.append({'session': f's{i:04}', 'equity': e, 'invested': 1.})
    return {'history': out}


def test_strategy_steps_down_only_when_clearly_behind_and_returns():
    flat = curve([0.]*80)
    worse = curve([-.0004+.0002*(-1)**i for i in range(80)])
    assert funds.standing(worse, flat)['trailing'] and not funds.standing(curve([-.001]*59), curve([0.]*59))['trailing']
    assert not funds.standing(curve([.01*(-1)**i-.0002 for i in range(80)]), flat)['trailing']
    state = {'strategy': 'adaptive-etf-v5', 'strategies': [], 'ledger': {'equity': 1.}}
    funds.choose_strategy('quant', state, funds.standing(worse, flat), 'now', 's1')
    assert state['strategy'] == 'risk-balanced-v5' and state['strategies'][-1]['decided_by'] == 'Automatic rule'
    funds.choose_strategy('quant', state, funds.standing(flat, flat), 'now', 's2')
    assert state['strategy'] == 'adaptive-etf-v5'
    paused = {'strategy': 'thesis-v6'}
    funds.choose_strategy('alternative', paused, funds.standing(worse, flat), 'now', 's1')
    assert paused['paused'] and funds.blocked(paused) == 'paused'


def test_learning_only_source_trades_only_after_live_proof():
    row = {'tier': 'supported', 'basis': ['forward'], 'effect_bp': 40.}
    view = lambda **k: {'table': {'signal:owner:base': {**row, **k}}}
    s = {'source': 'SEC 13D', 'research_only': True}
    assert model.may_trade(s, view())
    assert not model.may_trade(s, view(basis=['historical'])) and not model.may_trade(s, view(tier='possible')) and not model.may_trade(s, view(effect_bp=-4.))
    assert not model.may_trade({**s, 'revision_detected': True}, view())
    assert not model.may_trade({'source': 'SEC Form 4', 'research_only': True}, view())


def test_one_refused_symbol_does_not_hide_the_others(market):
    class Picky(Broker):
        def daily_bars(self, symbols, **k):
            if 'BAD' in symbols:
                raise RuntimeError('Alpaca HTTP 400: invalid symbol')
            return super().daily_bars(symbols, **k)
    now = datetime.fromisoformat(market['SPY'][-1]['t'][:10]).replace(hour=22, tzinfo=UTC)
    b = Picky({**market, 'BRK.B': market['QQQ']})
    out = alt.fetch_bars(b, {'BAD', 'BRK-B', 'QQQ'}, ['2020-01-01'], now)
    assert set(out) == {'SPY', 'QQQ', 'BRK-B'}


# ---------- both funds through the real engines, one session at a time ----------

@pytest.fixture(scope='module')
def demo(tmp_path_factory):
    path = tmp_path_factory.mktemp('demo')/'v5-demo-funds.db'
    patch = pytest.MonkeyPatch()
    for k, v in {'MIDAS_ENV': 'development', 'MIDAS_SQLITE_PATH': str(path), 'MIDAS_DEMO_SESSIONS': '34', 'MIDAS_DEMO_HANDOVER': '14'}.items():
        patch.setenv(k, v)
    for k in ('TIDB_HOST', 'APCA_API_KEY_ID', 'APCA_API_SECRET_KEY'):
        patch.delenv(k, raising=False)
    spec = importlib.util.spec_from_file_location('seed_v5_demo_test', Path(__file__).parents[2]/'scripts'/'seed_v5_demo.py')
    seed = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(seed)
    seed.main()
    from midas.storage import Storage
    yield Storage()
    patch.undo()


def test_full_run_keeps_every_promise(demo):
    for family in funds.OLD:
        s, x = demo.get_state(funds.STATE+family), main_fund(demo, family)
        old, moved = demo.get_state(funds.OLD[family])['primary'], s['handover']
        then = next(r for r in old['history'] if r['session'] == moved)
        assert s['ledger']['history'][0]['equity'] == pytest.approx(then['equity'], abs=1e-6)
        assert [r['session'] for r in x['history']] == [r['session'] for r in old['history']]
        assert [r['equity'] for r in x['history'] if r['session'] <= moved] == [round(r['equity'], 2) for r in old['history'] if r['session'] <= moved]
        for f in s['ledger']['fills']:
            assert f['decided'] < f['session'] and f['reason']['strategy'] in funds.STRATEGIES and f['session'] > moved
            assert datetime.fromisoformat(f['decision_recorded_at']) < datetime.fromisoformat(f['session']).replace(hour=14, minute=30, tzinfo=UTC)
        book.check(s['ledger'])
        assert x['since_handover']['old_rules'] is not None and len(x['spy']['history']) == len(x['history'])
    a = demo.get_state(funds.STATE+'alternative')
    assert all(w <= .0801 for w in book.weights(a['ledger']).values()) and len(a['ledger']['holdings']) <= model.MAX_POSITIONS+model.MAX_EXPLORING
    closed = [c for c in a['closed'] if c.get('inherited')]
    assert all(c['because'] for c in closed) and {s for s, i in a['open'].items() if i['status'] != 'ordered'} == set(a['ledger']['holdings'])
    tests = [s for s, i in a['open'].items() if i.get('track') in ('explore', 'large_insider') and s in a['ledger']['holdings']]
    assert sum(book.weights(a['ledger'])[s] for s in tests) <= model.MAX_EXPLORE+.03


def test_buys_keep_their_story_across_the_handover(demo):
    x = main_fund(demo, 'alternative')
    for t in [t for t in x['trades'] if t['side'] == 'buy']:
        identity = t['reason'].get('thesis_id') or model.public_id(t['reason']['id'])
        assert main_trade(demo, identity, t['symbol'])['entry_session'] == t['session']


def test_switching_v5_off_shows_the_old_funds_again(demo, monkeypatch):
    assert overview(demo)['funds']['quant']['strategy']['id'] == 'adaptive-etf-v5'
    monkeypatch.setenv('MIDAS_V5_ENABLED', 'false')
    x = overview(demo)
    assert x['funds'] == {'quant': None, 'alternative': None, 'adaptive': None} and x['waiting'] == {}


def test_dated_keys_fit_the_database(demo):
    import sqlite3, os
    keys = [k for (k,) in sqlite3.connect(os.environ['MIDAS_SQLITE_PATH']).execute('SELECT state_key FROM engine_state')]
    assert max(map(len, keys)) <= 120


# ---------- overnight ----------

def signal(symbol, session, k, **extra):
    return {'signal_id': f'n-{k}', 'symbol': symbol, 'source': 'SEC Form 4', 'title': 't', 'publication_date': session, 'transaction_dates': [session], 'amount': 9e6, 'research_only': False,
            'reporting_owners': [{'officer': True, 'officer_title': 'Chief Executive Officer'}], 'source_assessment': {'context': {'distinct_other_owners': 4}},
            'market_context': {'relative_five_session_move': 0., 'annualized_volatility_20': .3, 'liquidity_proxy_passed': True}, **extra}


def overnight_state(session):
    lab = {**alt.initial(), 'last_session': session}
    l = book.empty('main-alternative')
    l.update(last_session=session, history=[{'session': session, 'equity': 1e4, 'invested': 0.}])
    return {**funds.initial('alternative'), 'last_session': session, 'ledger': l, 'open': {}, 'strategy': 'thesis-v6', 'guard': None}, lab


def test_overnight_uses_the_same_tests_and_limits(monkeypatch, market):
    state, lab = overnight_state('2026-12-21')
    now = datetime(2026, 12, 22, 14, 5, tzinfo=UTC)
    monkeypatch.setattr(model, 'MIN_PROBABILITY', .5)
    rows = [signal(s, '2026-12-21', i, observed_at=(now-timedelta(hours=9)).isoformat()) for i, s in enumerate(('LMT', 'NOC', 'GD', 'RTX', 'BA', 'LHX', 'LDOS'))]
    before = deepcopy(lab)
    r = funds.judge_overnight(state, lab, rows, {}, '2026-12-21', '2026-12-22', now)
    assert r['read'] == 7 and lab == before
    # Seven good ideas in one industry: the 15% limit still binds.
    assert 0 < sum(o['size'] for o in r['orders'].values()) <= model.MAX_GROUP+1e-9
    assert {x['result'] for x in r['seen']} >= {'buy_planned', 'group_limit'}
    state['guard'] = {'on': True}
    stopped = funds.judge_overnight(state, lab, rows, {}, '2026-12-21', '2026-12-22', now)
    assert not stopped['orders'] and {x['result'] for x in stopped['seen']} == {'loss_limit'}


def test_overnight_survives_a_company_with_dozens_of_new_records(market):
    state, lab = overnight_state('2026-12-21')
    now = datetime(2026, 12, 22, 14, 5, tzinfo=UTC)
    seen = (now-timedelta(hours=9)).isoformat()
    rows = [signal('LMT', '2026-12-21', 0, observed_at=seen), *(signal('LMT', '2026-12-21', k, observed_at=seen, amount=30_000, market_context=None) for k in range(1, 35))]
    r = funds.judge_overnight(state, lab, rows, {}, '2026-12-21', '2026-12-22', now)
    assert r['orders']['LMT']['item']['entry_case']['record']['id'] == 'n-0'


def test_overnight_distress_sells_what_is_held(market):
    state, lab = overnight_state('2026-12-21')
    state['ledger']['holdings'] = {'LMT': {'value': 500.}}
    state['open'] = {'LMT': {'id': 'a', 'symbol': 'LMT'}}
    now = datetime(2026, 12, 22, 14, 5, tzinfo=UTC)
    r = funds.judge_overnight(state, lab, [signal('LMT', '2026-12-21', 1, source='SEC 8-K', items=['1.03'], research_only=True, observed_at=now.isoformat())], {}, '2026-12-21', '2026-12-22', now)
    assert r['exits']['LMT']['rule'] == 'distress' and r['exits']['LMT']['strategy'] == 'thesis-v6'


def test_overnight_window_closes_before_the_bell():
    cal = [{'date': d, 'open': '09:30', 'close': '16:00'} for d in ('2026-12-18', '2026-12-21', '2026-12-22')]
    at = lambda h, m: datetime(2026, 12, 22, h, m, tzinfo=UTC)
    assert funds.before_open(cal, '2026-12-21', at(14, 0)) == (True, '2026-12-22')
    assert not funds.before_open(cal, '2026-12-21', at(14, 28))[0] and not funds.before_open(cal, '2026-12-21', at(12, 0))[0]
    # A skipped close means the morning order would not follow the last decision, so nothing is ordered.
    assert not funds.before_open(cal, '2026-12-18', at(14, 0))[0]


def test_late_morning_record_is_ignored_and_a_good_one_joins(store):
    state, _ = overnight_state('2026-12-21')
    early = {'session': '2026-12-18', 'recorded_at': 'x', 'orders': {'LMT': {'size': .03, 'reason': {}, 'item': {'id': 'a'}}}, 'exits': {}}
    funds.merge_early(state, early)
    assert state['ledger']['pending'] is None
    funds.merge_early(state, {**early, 'session': '2026-12-21'})
    assert state['ledger']['pending']['targets'] == {'LMT': .03} and state['open']['LMT']['id'] == 'a'


# ---------- closes missed while MiDAS was away ----------

def away(store, market, n=701):
    """Alternative Data, last decided at close n, holding SPY and waiting to buy QQQ."""
    days = [b['t'][:10] for b in market['SPY']]
    last = days[n-1]
    l = book.empty('main-alternative')
    l = book.advance(l, days[n-3:n-2], {}, 'x')
    book.plan(l, days[n-3], {'SPY': .3}, 'x', {})
    l = book.advance(l, days[n-3:n], etf.bar_maps({s: r[:n] for s, r in market.items()}), 'x')
    book.plan(l, last, {'QQQ': .2}, 'x', {'QQQ': {'title': 'Written before the outage'}})
    spy = {**book.empty('spy'), 'last_session': last, 'history': [{'session': last, 'equity': 1e4, 'invested': 0.}]}
    state = {**funds.initial('alternative'), 'created_at': 'x', 'updated_at': 'x', 'last_session': last, 'ledger': l, 'spy': spy, 'open': {}, 'strategy': 'thesis-v7', 'strategies': [], 'guard': None, 'handover': days[n-3], 'gaps': []}
    store.set_state(funds.STATE+'alternative', state)
    store.set_state(f'{funds.JOURNAL}alternative:{days[n-3]}', {'handover': {'primary': {'trades': [], 'history': []}, 'spy': {'history': []}}})
    return state, days


def test_missed_closes_are_valued_exactly_as_the_next_close_will_record_them(store, market):
    state, days = away(store, market)
    cal = [{'date': d, 'open': '09:30', 'close': '16:00'} for d in days[693:704]]
    morning = datetime.fromisoformat(days[703]).replace(hour=23, tzinfo=UTC)+timedelta(hours=8)
    broker = Broker(market)
    assert funds.run_valued(store, broker, cal, morning)['through'] == days[703]
    assert store.get_state(funds.STATE+'alternative') == state, 'the fund itself is not touched'
    x = main_fund(store, 'alternative')
    assert x['last_session'] == days[703] and x['valued'] == {'decided': days[700], 'sessions': days[701:704]}
    assert set(x['positions']) == {'SPY', 'QQQ'} and x['pending'] == {} and [t['session'] for t in x['trades']][-1] == days[701]
    # The fund's own catch-up at the next close gives the same value for every one of those days.
    later = deepcopy(state)
    funds.grow(later, days[690:705], etf.bar_maps({s: r[:705] for s, r in market.items()}), 'x')
    assert [r['equity'] for r in later['ledger']['history'][:-1]] == pytest.approx([r['equity'] for r in store.get_state(funds.VALUED)['ledger']['history']])
    # Asked again, it does nothing. Once the fund decides again, its own record is shown.
    assert funds.run_valued(store, broker, cal, morning)['status'] == 'already_saved' and len(broker.calls) == 1
    store.set_state(funds.STATE+'alternative', {**later, 'last_session': days[704]})
    shown = main_fund(store, 'alternative')
    assert shown['valued'] is None and shown['last_session'] == days[704]


def test_nothing_is_valued_early_or_from_missing_prices(store, market):
    state, days = away(store, market)
    cal = [{'date': d, 'open': '09:30', 'close': '16:00'} for d in days[693:702]]
    same_evening = datetime.fromisoformat(days[701]).replace(hour=23, tzinfo=UTC)
    assert funds.run_valued(store, Broker(market), cal, same_evening)['status'] == 'already_saved', 'that evening belongs to the real close'
    assert funds.run_valued(store, Broker(market), [], same_evening)['status'] == 'already_saved'
    short = Broker({s: r[:701] for s, r in market.items()})
    assert funds.run_valued(store, short, cal, same_evening+timedelta(hours=8))['status'] == 'failed'
    assert store.get_state(funds.VALUED) is None and main_fund(store, 'alternative')['last_session'] == days[700]
