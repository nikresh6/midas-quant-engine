from datetime import datetime, timezone
import numpy as np
import pytest
from midas.v5 import adaptive as a, intraday, intraday_study, ledger as book, quant as q, sleeve

N = 700


def calendar(data, i):
    return [{'date': r['t'][:10], 'open': '09:30', 'close': '16:00'} for r in data['SPY'][max(0, i-8):i+2]]


def night(data, i):
    return datetime.fromisoformat(data['SPY'][i]['t'][:10]).replace(hour=22, tzinfo=timezone.utc)


def close(store, data, i, now=None, skip=()):
    return a.run_step(store, None, calendar(data, i), now or night(data, i), {s: r[:i+1] for s, r in data.items() if s not in skip})


def test_rules_never_see_the_future(ten):
    whole, early = a.markets(ten), a.markets({s: r[:N] for s, r in ten.items()})
    for s in q.UNIVERSE:
        for k in q.KEYS:
            for n in (0, 1):
                np.testing.assert_array_equal(whole[s].rules[k][n][:N], early[s].rules[k][n])
        np.testing.assert_array_equal(whole[s].g[:N], early[s].g)
        np.testing.assert_allclose(whole[s].x[:N], early[s].x)


def test_live_trades_match_the_historical_replay(ten):
    ms, checked = a.markets(ten), 0
    for s, m in ms.items():
        for k in q.KEYS:
            for t in q.replay(m.i, *m.rules[k], m.open, q.STRATEGIES[k]['limit']):
                live = q.follow({'strategy': k, 'day': m.dates[t['t']], 'unit': t['unit']}, m.dates, m.open, m.close, m.rules[k][1])
                assert live['status'] == 'closed' and live['closed'] == m.dates[t['end']] and live['why'] == t['why'] and live['r'] == pytest.approx(t['r'])
                checked += 1
    assert checked > 50


def test_shown_conditions_agree_with_the_trigger(ten):
    for s, m in a.markets(ten).items():
        for k in q.KEYS:
            for t in np.flatnonzero(m.rules[k][0]):
                rows = q.conditions(k, m.i, m.place[t], t)
                assert all(r['passed'] and r['gap'] == 0 for r in rows), (s, k, t, rows)


def test_a_season_reconciles_learns_and_never_repeats(store, ten):
    for i in range(N, N+70):
        r = close(store, ten, i)
        assert r['status'] == 'completed', r
        assert close(store, ten, i)['status'] == 'already_saved'
    s = store.get_state(a.STATE)
    for l in s['ledgers'].values():
        book.check(l)
    assert s['live']['trades'] == len(s['closed']) > 10 and len(s['ledgers'][a.FUND]['history']) == 70
    assert any(c['refused'] for c in s['closed']) and any(c['size'] for c in s['closed'])
    bought = [f for f in s['ledgers'][a.FUND]['fills'] if f['side'] == 'buy']
    assert bought and all(f['decided'] < f['session'] for f in bought)
    assert set(s['open']) == {x for x in s['ledgers'][a.FUND]['holdings']} | set(s['open'])
    for h in s['ledgers'][a.FUND]['history']:
        assert h['invested'] <= 1-sleeve.START+.06
    # A bought trade ends when the same setup, followed on its own, ends.
    sold = {(f['symbol'], f['session']) for f in s['ledgers'][a.FUND]['fills'] if f['side'] == 'sell'}
    assert all((c['symbol'], c['closed']) in sold for c in s['closed'] if c['size'])
    j = store.get_state(a.JOURNAL+s['last_session'])
    assert len(j['cells']) == 60 and s['check']['n'] > 0
    look = store.get_state(a.SIMILAR+'SPY')
    assert len(look['matches']) == a.MATCHES and all(m['date'] < '2022' for m in look['matches']) and look['strategies'].keys() == q.STRATEGIES.keys()
    assert store.get_state(a.CHART+'GLD')['lines']['a200'][-1]


def test_an_outage_invents_nothing(store, ten):
    for i in range(N, N+30):
        close(store, ten, i)
    before = store.get_state(a.STATE)
    r = close(store, ten, N+40)
    s = store.get_state(a.STATE)
    assert r['status'] == 'completed' and len(s['gaps'][0]['sessions']) == 10
    lost = set(s['gaps'][0]['sessions'])
    everything = [*s['closed'], *s['shadows'].values()]
    assert not lost & {t['day'] for t in everything}
    # Everything still held after a missed exit is on its way out at the next real open.
    for symbol, item in s['open'].items():
        t = s['shadows'].get(item['cell'])
        if not t or t['id'] != item['id']:
            assert s['ledgers'][a.FUND]['pending']['targets'][symbol] == 0
    assert before['last_session'] < s['last_session']


def test_a_late_run_records_prices_but_decides_nothing(store, ten):
    close(store, ten, N)
    day = datetime.fromisoformat(ten['SPY'][N+2]['t'][:10]).replace(hour=15, tzinfo=timezone.utc)
    r = a.run_step(store, None, calendar(ten, N+2), day, {s: v[:N+2] for s, v in ten.items()})
    assert r['status'] == 'completed' and r['setups'] == 0 and r['planned'] == 0


def test_it_only_starts_when_it_can_still_act(store, ten):
    day = datetime.fromisoformat(ten['SPY'][N+1]['t'][:10]).replace(hour=15, tzinfo=timezone.utc)
    assert a.run_step(store, None, calendar(ten, N+1), day, {s: v[:N+1] for s, v in ten.items()})['status'] == 'waiting_for_close'


def test_a_missing_price_never_trades(store, ten):
    for i in range(N, N+12):
        close(store, ten, i, skip=('XLE',))
    s = store.get_state(a.STATE)
    assert 'XLE' not in s['regimes'] and not any(t['symbol'] == 'XLE' for t in [*s['closed'], *s['shadows'].values()])


def test_limits_and_refusals():
    ideas = [{'symbol': s, 'strategy': 'trend', 'probability': p, 'unit': .02} for s, p in (('SPY', .9), ('QQQ', .8), ('XLK', .7), ('IWM', .6), ('TLT', .4), ('GLD', .55))]
    taken = {x['symbol']: x['size'] for x in q.choose(ideas, {})}
    assert sum(v for s, v in taken.items() if s in q.STOCKS) <= .75+1e-9 and sum(taken.values()) <= 1+1e-9 and max(taken.values()) <= .25
    why = {x['symbol']: x['refused'] for x in ideas}
    assert why['TLT'] == 'evidence' and why['IWM'] == 'room'
    assert not q.choose([{**ideas[0]}], {}, 0.)
    assert q.choose([x := {**ideas[0]}], {'SPY': .1}) == [] and x['refused'] == 'held'
    # A trade that reaches its stop costs at most one percent of the fund.
    for p in (.5, .7, 1.):
        for unit in (.02, .06, .2):
            assert q.size(p, unit)*unit <= .01+1e-12


def test_a_second_book_never_inherits_sizes_from_the_first():
    ideas = [{'id': s, 'symbol': s, 'strategy': 'trend', 'probability': p, 'unit': .03} for s, p in zip(q.UNIVERSE, (.9, .85, .8, .75, .7, .65, .4, .4, .4, .4))]
    q.choose(ideas, {})
    again = [{**x, 'probability': .8+.01*n} for n, x in enumerate(ideas)]
    q.choose(again, {})
    sized = [x for x in again if x.get('size')]
    assert all(x['refused'] is None for x in sized) and len(sized) <= q.LIMITS['count'] and sum(x['size'] for x in sized) <= 1+1e-9


def test_a_crowded_day_is_still_recorded(store):
    # Ten markets that rise together set off many strategies at once. Both books must stay inside their limits.
    from conftest import make_market
    data = make_market(N+30, 5, q.UNIVERSE)
    for i in range(N, N+25):
        assert close(store, data, i)['status'] == 'completed'
    for l in store.get_state(a.STATE)['ledgers'].values():
        book.check(l)


def test_loss_limits_step_down_and_recover():
    s = {'high': 10_000.}
    assert a.loss_scale(s, 9_500.)[1] == 1. and a.loss_scale(s, 8_700.)[1] == .5 and a.loss_scale(s, 7_900.)[1] == 0.
    n = 0
    while a.loss_scale(s, 7_900.)[1] == 0.:
        n += 1
    assert 0 < n < 60


def test_weights_do_not_depend_on_who_finished_first():
    assert q.shared_weight(0, 1) == 1 and q.shared_weight(0, 4)*4 == pytest.approx(sum(q.shared_weight(k, 1) for k in range(4)))
    assert q.shared_weight(5, 1) < q.shared_weight(0, 1)


def test_live_results_can_change_its_mind(store, ten):
    state, past = a.initial(), a.history()
    ms = a.markets({s: r[:N] for s, r in ten.items()})
    with a.library() as lib:
        first = a.Memory(state, lib, past).judge('trend', 'SPY', 0, ms['SPY'].x[-1])
        for _ in range(120):
            a.learn(state, {'strategy': 'trend', 'symbol': 'SPY', 'regime': 0, 'x': list(ms['SPY'].x[-1]), 'weight': 1., 'opinions': first['opinions']}, {'r': -.6})
        after = a.Memory(state, lib, past).judge('trend', 'SPY', 0, ms['SPY'].x[-1])
    assert after['probability'] < .5 < first['probability']


def trades(store, returns):
    equity, rows = intraday.CAPITAL, []
    for n, r in enumerate(returns):
        equity *= 1+r
        rows.append({'session': f'2027-{1+n//28:02d}-{1+n%28:02d}', 'equity': equity})
    store.set_state(intraday.STATE, {**intraday.initial(), 'history': rows})
    return rows[-1]['session']


def test_same_day_trading_starts_small_and_must_keep_its_place(store):
    side = sleeve.begin('2026-12-31')
    assert side['share'] == .05
    last = trades(store, [.001, -.0005]*35)
    assert sleeve.decide(store, side, last)['stage'] == 'trial'
    study = {'passed': True, 'strategy': {'total_return': .2}}
    store.set_state(intraday_study.RESULT, study)
    assert sleeve.decide(store, side, last)['share'] == .10
    store.set_state(intraday_study.RESULT, {'passed': False, 'strategy': {'total_return': -.1}})
    gone = sleeve.decide(store, side, last)
    assert gone['share'] == 0 and gone['stage'] == 'stopped'
    store.set_state(intraday_study.RESULT, study)
    assert sleeve.decide(store, gone, last)['stage'] == 'stopped'


def test_same_day_profit_is_added_once_even_if_it_arrives_late():
    ledger, side = book.empty('x'), sleeve.begin('2027-01-04')
    ledger['history'] = [{'session': '2027-01-05', 'equity': 10_000., 'invested': 0.}]
    assert sleeve.settle(ledger, side, {'2027-01-04': .5}, '2027-01-05') == 0
    assert sleeve.settle(ledger, side, {'2027-01-05': .01}, '2027-01-06') == pytest.approx(5)
    assert sleeve.settle(ledger, side, {'2027-01-05': .01}, '2027-01-06') == 0 and ledger['equity'] == pytest.approx(10_005)


# ---------- what the site reads ----------

def test_fund_pages_read_only_what_was_saved(store, ten, monkeypatch):
    from fastapi.testclient import TestClient
    from midas.api import app
    from midas.v5 import views
    monkeypatch.setenv('MIDAS_API_TOKEN', 'secret')
    client, head = TestClient(app), {'x-midas-token': 'secret'}
    assert views.adaptive_fund(store) is None and client.get('/v1/v5/quant/SPY', headers=head).status_code == 404, 'nothing is invented before the first close'
    for i in range(N, N+25):
        close(store, ten, i)
    saved = store.get_state(a.STATE)
    fund = views.adaptive_fund(store)
    ledger = saved['ledgers'][a.FUND]
    assert fund['equity'] == ledger['equity'] and len(fund['history']) == 25 and [x['symbol'] for x in fund['assets']] == list(q.UNIVERSE)
    assert sum(p['weight'] for p in fund['positions'].values()) == pytest.approx(1-ledger['cash']/ledger['equity'], abs=1e-6)
    one = client.get('/v1/v5/quant/GLD', headers=head).json()
    assert set(one['cells']) == set(q.KEYS) and one['regime_now'] and one['series'][-1]['name'] == 'The ETF itself'
    assert client.get('/v1/v5/quant/TSLA', headers=head).status_code == 400
    assert client.get('/v1/v5/quant', headers=head).json()['fund']['no_choice'], 'the study always shows its control'
    assert store.get_state(a.STATE) == saved, 'reading changes nothing'
