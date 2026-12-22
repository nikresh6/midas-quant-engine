import pytest
from midas.v5 import ledger as book

DAYS = ['2026-01-05', '2026-01-06', '2026-01-07', '2026-01-08']


def bars(*rows):
    return {'AAA': {d: {'open': float(o), 'close': float(c)} for d, (o, c) in zip(DAYS, rows)}}


def opened(prices, target=.5):
    x = book.advance(book.empty('t'), DAYS[:1], prices, 'n')
    book.plan(x, DAYS[0], {'AAA': target}, 'n')
    return x


def test_round_trip_reconciles_to_the_cent():
    p = bars((100, 100), (100, 110), (110, 110), (120, 120))
    x = book.advance(opened(p), DAYS[:3], p, 'n')
    assert x['holdings']['AAA']['value'] == pytest.approx(5500)
    assert x['equity'] == pytest.approx(10000+500-5)
    book.plan(x, DAYS[2], {'AAA': 0.}, 'n')
    y = book.advance(x, DAYS, p, 'n')
    assert not y['holdings'] and y['equity'] == pytest.approx(10000-5+1000-6)
    assert y['realized'] == pytest.approx(989) and y['costs'] == pytest.approx(11)


def test_split_or_dividend_revision_does_not_change_value():
    p = bars((100, 100), (100, 110), (110, 110), (110, 121))
    x = book.advance(opened(p), DAYS[:3], p, 'n')
    halved = {'AAA': {d: {k: v/2 for k, v in r.items()} for d, r in p['AAA'].items()}}
    assert book.advance(x, DAYS, halved, 'n')['equity'] == pytest.approx(book.advance(x, DAYS, p, 'n')['equity'])


def test_late_job_fills_only_the_commitment_made_in_advance():
    p = bars((100, 100), (100, 110), (110, 110), (110, 121))
    late = book.advance(opened(p), DAYS, p, 'late')
    daily = opened(p)
    for i in range(2, 5):
        daily = book.advance(daily, DAYS[:i], p, 'n')
    assert late['equity'] == pytest.approx(daily['equity'])
    assert len(late['fills']) == 1 and late['fills'][0]['session'] == DAYS[1]


def test_missing_price_keeps_value_then_bridges_the_gap():
    p = bars((100, 100), (100, 100), (100, 100), (125, 130))
    x = book.advance(opened(p), DAYS[:2], p, 'n')
    del p['AAA'][DAYS[2]]
    y = book.advance(x, DAYS[:3], p, 'n')
    assert y['unpriced'] == ['AAA'] and y['history'][-1]['incomplete'] and y['equity'] == pytest.approx(x['equity'])
    z = book.advance(y, DAYS, p, 'n')
    assert z['holdings']['AAA']['value'] == pytest.approx(5000*1.3)


def test_cannot_lever_short_or_plan_out_of_order():
    x = book.advance(book.empty('t'), DAYS[:1], bars((1, 1)), 'n')
    for bad in ({'AAA': 1.2}, {'AAA': -.1}):
        with pytest.raises(ValueError):
            book.plan(x, DAYS[0], bad, 'n')
    with pytest.raises(ValueError):
        book.plan(x, DAYS[1], {'AAA': .1}, 'n')


def test_small_drift_does_not_trade_but_exit_does():
    p = bars((100, 100), (100, 100), (100, 100), (100, 100))
    x = book.advance(opened(p, .10), DAYS[:2], p, 'n')
    assert book.plan(x, DAYS[1], {'AAA': .11}, 'n') == {}
    assert book.plan(x, DAYS[1], {'AAA': 0.}, 'n') == {'AAA': 0.}


def test_input_ledger_is_never_mutated():
    p = bars((100, 100), (100, 110))
    x = opened(p)
    before = repr(x)
    book.advance(x, DAYS[:2], p, 'n')
    assert repr(x) == before


def test_rounded_full_investment_is_accepted_but_leverage_is_not():
    import pytest
    from midas.v5 import ledger as book
    l = {**book.empty('x'), 'last_session': '2026-01-02'}
    chosen = book.plan(l, '2026-01-02', {'A': .333334, 'B': .333334, 'C': .333334}, 'now')
    assert sum(chosen.values()) <= 1+1e-12
    with pytest.raises(ValueError):
        book.plan(l, '2026-01-02', {'A': .51, 'B': .5}, 'now')
