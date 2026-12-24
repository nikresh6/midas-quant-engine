from datetime import datetime, timedelta, timezone
import re
import numpy as np
import pytest
from midas.v5 import thesis as m, thesis_runtime as rt, ledger as book

UTC = timezone.utc
DAY = '2026-10-20'
NOW = datetime(2026, 10, 20, 22, tzinfo=UTC)


def insider(amount=2_000_000, move=.0, vol=.25, others=2, **extra):
    return {'signal_id': 'e1', 'symbol': 'LMT', 'source': 'SEC Form 4', 'amount': amount, 'publication_date': DAY,
            'transaction_dates': ['2026-10-19'], 'observed_at': '2026-10-20T20:00:00+00:00',
            'reporting_owners': [{'owner_cik': '1', 'officer': True, 'officer_title': 'Chief Executive Officer'}],
            'source_assessment': {'context': {'distinct_other_owners': others}},
            'market_context': {'relative_five_session_move': move, 'annualized_volatility_20': vol, 'liquidity_proxy_passed': True}, **extra}


def judge(signal, beliefs=None, **k):
    return m.build(signal, DAY, NOW, beliefs or m.initial_beliefs(), **k)


def test_strong_cluster_qualifies_and_numbers_add_up():
    t = judge(insider())
    a = t['assessment']
    assert t['verdict'] == 'candidate' and 0 < a['size'] <= m.MAX_POSITION
    assert sum(c['contribution_bp'] for c in a['contributions']) == pytest.approx(a['edge_bp'])
    assert t['invalidation'][0]['threshold'] == pytest.approx(-2*.25*np.sqrt(20/252))


def lone(amount, **extra):
    return {**insider(amount=amount, others=0, **extra), 'reporting_owners': [{'owner_cik': '1', 'director': True}]}


def test_small_lone_purchase_gets_a_small_test_at_most():
    a = judge(lone(62_000))['assessment']
    assert a['track'] == 'explore' and a['size'] <= m.EXPLORE_SIZE < judge(insider())['assessment']['size']


@pytest.mark.with_history
def test_large_purchases_are_tested_even_when_past_events_are_not_convincing():
    small, large = judge(lone(62_000)), judge(lone(600_000))
    assert small['verdict'] == 'rejected' and small['assessment']['track'] is None
    assert large['verdict'] == 'candidate' and large['assessment']['track'] == 'large_insider' and large['assessment']['probability'] < .5
    assert large['assessment']['size'] == pytest.approx(m.EXPLORE_SIZE)
    # The written exit starts below where it was bought, so it is not sold for the doubt it was bought with.
    assert next(r for r in large['invalidation'] if r['key'] == 'reasoning')['threshold'] < large['assessment']['probability']-.1


def test_test_positions_have_their_own_limits():
    def idea(n, source, track, size=.02):
        return {'id': str(n), 'symbol': f'S{n}', 'source': source, 'verdict': 'candidate', 'assessment': {'probability': .6, 'size': size, 'track': track}}
    ledger = {**book.empty('x'), 'last_session': DAY}
    import midas.portfolio_risk as risk
    groups = {f'S{n}': f'G{n}' for n in range(60)}
    with pytest.MonkeyPatch.context() as p:
        p.setattr(risk, 'SECTORS', groups)
        ideas = [idea(n, 'SEC Form 4' if n < 20 else 'USAspending', 'explore') for n in range(40)]
        picks = rt.choose({'open': {}}, ideas, ledger, {})
        assert len(picks) == m.MAX_EXPLORING and sum(t['source'] == 'SEC Form 4' for t in picks.values()) == m.MAX_PER_SOURCE
        assert {t['decision'] for t in ideas} == {'buy_planned', 'source_limit', 'position_limit'}
        # Test positions never use up a place meant for a full one.
        both = rt.choose({'open': {}}, [*ideas, *(idea(n, 'USAspending', 'full', .03) for n in range(40, 52))], ledger, {})
        assert sum(t['assessment']['track'] == 'full' for t in both.values()) == m.MAX_POSITIONS and len(both) == m.MAX_POSITIONS+m.MAX_EXPLORING


def test_what_v6_learned_carries_over_but_its_book_does_not(store):
    old = {**rt.initial(), 'version': 'thesis-v6', 'last_session': DAY, 'created_at': 'then', 'tallies': {'all': {}}, 'recent': [{'id': 'a', 'status': 'open'}],
           'open': {'LMT': {}}, 'ledgers': {'thesis-v6': {**book.empty('thesis-v6'), 'equity': 9_000.}}}
    store.set_state(rt.BEFORE, old)
    new = rt.begin(store)
    assert new['last_session'] == DAY and new['beliefs'] == old['beliefs'] and new['open'] == {} and new['recent'][0]['status'] == 'watching'
    assert new['ledgers'][rt.BOOK]['equity'] == book.CAPITAL and new['carried']['book']['equity'] == 9_000.
    assert store.get_state(rt.BEFORE) == old


def test_timeline_keeps_the_real_order_within_a_day():
    labels = [t['label'] for t in judge(insider())['timeline']]
    assert labels == ['Trade or action', 'Made public', 'MiDAS saw it', 'Decision']


def test_priced_in_move_lowers_the_edge_and_can_block():
    calm, moved = judge(insider()), judge(insider(move=.09))
    assert moved['assessment']['edge_bp'] < calm['assessment']['edge_bp']
    assert 'may be in the price' in moved['story']


def test_sharp_fall_contradicts_a_positive_thesis():
    t = judge(insider(move=-.10))
    assert t['verdict'] == 'rejected' and any('contradicts' in w for w in t['why_not'])


def test_missing_reaction_is_unknown_not_neutral():
    s = insider()
    s['market_context'] = {'liquidity_proxy_passed': True}
    t = judge(s)
    assert t['verdict'] == 'rejected' and 'nothing can be said' in t['pricing']


def test_contract_needs_revenue_and_materiality():
    base = {'signal_id': 'c', 'symbol': 'LMT', 'source': 'USAspending', 'amount': 5e8, 'event_date': '2026-10-18',
            'observed_at': '2026-10-20T20:00:00+00:00', 'market_context': insider()['market_context']}
    assert judge(base)['verdict'] == 'rejected'
    small = judge({**base, 'fundamentals': {'facts': {'revenue': {'value': 7e10}}}})
    large = judge({**base, 'fundamentals': {'facts': {'revenue': {'value': 5e9}}}})
    assert large['assessment']['edge_bp'] > small['assessment']['edge_bp']


def test_research_sources_never_qualify():
    for source in ('Congressional disclosures', 'SEC 8-K'):
        assert judge({**insider(), 'source': source})['verdict'] == 'watching'


def test_stale_or_historical_observation_cannot_trade():
    assert judge(insider(observed_at='2026-10-10T20:00:00+00:00'))['verdict'] != 'candidate'
    assert judge(insider(), historical=True)['verdict'] != 'candidate'


def test_learning_recovers_a_planted_effect_and_ignores_acceptance():
    rng = np.random.default_rng(0)
    rows = []
    for i in range(6000):
        size = rng.random()
        rows.append({'source': 'USAspending', 'decision_session': str(i), 'noise_bp': 900,
                     'factors': {'base': 1., 'materiality': size, 'delay': 0., 'priced_in': 0.},
                     'excess_return': (200*size+rng.normal(0, 900))/1e4})
    b = m.learn(m.initial_beliefs(), rows)
    f = {x['key']: x for x in m.belief_table(b)['USAspending']['factors']}
    assert f['materiality']['belief_bp'] == pytest.approx(170, abs=70)
    assert f['materiality']['learned_share'] > .3 and f['materiality']['tier'] in ('possible', 'supported')


def test_few_events_barely_move_beliefs():
    rows = [{'source': 'SEC Form 4', 'decision_session': str(i), 'noise_bp': 900, 'factors': {'base': 1.}, 'excess_return': .10} for i in range(5)]
    before = m.belief_table(m.initial_beliefs())['SEC Form 4']['factors'][0]['belief_bp']
    after = m.belief_table(m.learn(m.initial_beliefs(), rows))['SEC Form 4']['factors'][0]
    assert 0 < after['belief_bp']-before < 25


def test_same_day_crowd_says_little_about_the_level_but_still_teaches_differences():
    def fitted(rows):
        t = m.belief_table(m.learn(m.initial_beliefs(), rows))['SEC Form 4']['factors']
        return {f['key']: f['learned_share'] for f in t}
    row = {'source': 'SEC Form 4', 'noise_bp': 900, 'excess_return': .05}
    make = lambda i, day: {**row, 'symbol': f'S{i}', 'decision_session': day, 'factors': {'base': 1., 'size': float(i % 2)}}
    crowd, spread = fitted([make(i, 'x') for i in range(200)]), fitted([make(i, str(i)) for i in range(200)])
    assert crowd['base'] < .02 < spread['base']
    assert crowd['size'] > spread['size'] > 0


def test_overlapping_filings_on_one_company_are_mostly_one_piece_of_evidence():
    def count(symbols, gap):
        rows = [{'source': 'SEC Form 4', 'symbol': s, 'noise_bp': 900, 'factors': {'base': 1.}, 'excess_return': .05,
                 'decision_session': DATES[i*gap]} for i, s in enumerate(symbols)]
        return m.learn(m.initial_beliefs(), rows)['effective']
    assert count('AAAAA', 0) == pytest.approx(1)
    assert count('AAAAA', 1) == pytest.approx(1.2)
    assert count('ABCDE', 1) == pytest.approx(5)
    assert count('AAA', 20) == pytest.approx(3)


def test_overlap_is_remembered_between_updates_and_stays_small():
    b, row = m.initial_beliefs(), {'source': 'SEC Form 4', 'noise_bp': 900, 'factors': {'base': 1.}, 'excess_return': .05}
    for i in range(45):
        m.learn(b, [{**row, 'symbol': 'A', 'decision_session': DATES[i]}, {**row, 'symbol': f'S{i}', 'decision_session': DATES[i]}])
    # Same company daily: one window plus 44 new days out of 20. The others are new each time.
    assert b['effective'] == pytest.approx(1+44/20+45)
    assert len(b['last']) <= 21


# ---------- runtime ----------

def sessions(n=60):
    out, d = [], datetime(2026, 9, 1)
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.date().isoformat())
        d += timedelta(days=1)
    return out


DATES = sessions()


class Broker:
    def __init__(self, path):
        self.path = path

    def daily_bars(self, symbols, start=None, now=None, feed=None):
        limit = now.date().isoformat()
        return {s: [{'t': d+'T04:00:00Z', 'o': self.path(s, i), 'h': self.path(s, i)*1.01, 'l': self.path(s, i)*.99, 'c': self.path(s, i), 'v': 1e6}
                    for i, d in enumerate(DATES) if d <= limit] for s in symbols}


def source_journal(store, session, signals=(), resolved=()):
    store.state_once(rt.SOURCE_JOURNAL+session, {'session': session, 'signals': list(signals), 'forward_evidence_delta': {'resolved': list(resolved)}})


def at(session):
    return datetime.fromisoformat(session).replace(hour=22, tzinfo=UTC)


def cal(i):
    return [{'date': d, 'open': '09:30', 'close': '16:00'} for d in DATES[max(0, i-9):i+1]]


def live(i, **k):
    s = insider(**k)
    s.update(observed_at=at(DATES[i]).replace(hour=20).isoformat(), publication_date=DATES[i], transaction_dates=[DATES[i-1]])
    return s


def test_full_lifecycle_entry_then_time_exit(store):
    broker = Broker(lambda s, i: 100+i*.1 if s == 'SPY' else 50+i*.1)
    for i in range(5, 30):
        source_journal(store, DATES[i], [live(i)] if i == 5 else [])
        assert rt.run_step(store, broker, cal(i), at(DATES[i]))['status'] == 'completed'
    s = store.get_state(rt.STATE)
    fills = s['ledgers'][rt.BOOK]['fills']
    assert [f['side'] for f in fills] == ['buy', 'sell']
    assert fills[0]['session'] == DATES[6] and fills[1]['reason']['rule'] == 'time'
    assert DATES.index(fills[1]['session'])-DATES.index(fills[0]['session']) == m.HORIZON
    c = next(c for c in s['recent'] if c['id'] == 'e1')
    assert c['status'] == 'closed' and not s['open']
    assert store.get_state(rt.RECORD+'e1')['title'].startswith('Insider bought $2.0 million')


def test_many_records_for_one_company_on_one_day_do_not_stop_the_close(store):
    # 34 Lockheed contracts arrived on 2026-12-23. The company memory keeps 20, and the one to buy was not among them.
    rows = [{**live(5), 'signal_id': 'e1'}, *({**live(5, amount=30_000), 'signal_id': f'late{n}', 'market_context': None} for n in range(34))]
    source_journal(store, DATES[5], rows)
    assert rt.run_step(store, Broker(lambda s, i: 100.), cal(5), at(DATES[5]))['status'] == 'completed'
    s = store.get_state(rt.STATE)
    assert 'e1' not in {x['id'] for x in s['companies']['LMT']} and len(s['companies']['LMT']) == 20
    frozen = s['open']['LMT']['entry_case']['record']
    assert s['open']['LMT']['id'] == 'e1' and frozen == rt.clean(m.event_record(rows[0], DATES[5]))
    # It is still judged again on later days.
    source_journal(store, DATES[6])
    assert rt.run_step(store, Broker(lambda s, i: 100.), cal(6), at(DATES[6]))['status'] == 'completed'
    assert store.get_state(rt.STATE)['open']['LMT']['now']['session'] == DATES[6]


def test_invalidation_by_underperformance(store):
    broker = Broker(lambda s, i: 100. if s == 'SPY' else (50. if i < 9 else 38.))
    for i in range(5, 12):
        source_journal(store, DATES[i], [live(i)] if i == 5 else [])
        rt.run_step(store, broker, cal(i), at(DATES[i]))
    fills = store.get_state(rt.STATE)['ledgers'][rt.BOOK]['fills']
    assert fills[-1]['side'] == 'sell' and fills[-1]['reason']['rule'] == 'lag'


def test_missed_sessions_are_replayed_for_learning_without_trades(store):
    broker = Broker(lambda s, i: 100.)
    source_journal(store, DATES[5], [live(5)])
    source_journal(store, DATES[6], [])
    r = rt.run_step(store, broker, cal(6), at(DATES[6]))
    s = store.get_state(rt.STATE)
    assert r['status'] == 'completed' and not s['open'] and s['gaps']
    assert 'e1' in s['pending_outcomes']


def test_rejected_events_are_scored_and_learned(store):
    broker = Broker(lambda s, i: 100.)
    source_journal(store, DATES[5], [live(5, move=-.2)])
    rt.run_step(store, broker, cal(5), at(DATES[5]))
    row = {'event_id': 'e1', 'horizon': 20, 'excess_return': .06, 'decision_session': DATES[5]}
    source_journal(store, DATES[27], [], [row])
    rt.run_step(store, broker, cal(27), at(DATES[27]))
    s = store.get_state(rt.STATE)
    view = m.tally_view(s['tallies'])
    assert view['verdict:rejected']['20']['events'] == 1 and view['blocked:market_agrees']['20']['mean_excess'] == pytest.approx(.06)
    assert s['beliefs']['by_source']['SEC Form 4']['events'] == 1 and s['learning'][-1]['scores']['days'] == 1
    assert rt.run_step(store, broker, cal(27), at(DATES[27]))['status'] == 'waiting_for_source_session'


def test_held_thesis_is_judged_again_when_something_new_arrives(store):
    broker = Broker(lambda s, i: 100.)
    lawmaker = {'signal_id': 'g1', 'symbol': 'LMT', 'source': 'Congressional disclosures', 'amount': 15001., 'transaction_dates': [DATES[2]],
                'publication_date': DATES[8], 'observed_at': at(DATES[8]).isoformat(), 'research_only': True, 'market_context': insider()['market_context']}
    trouble = {**lawmaker, 'signal_id': 'k1', 'source': 'SEC 8-K', 'items': ['2.04'], 'transaction_dates': [], 'event_date': DATES[10], 'publication_date': DATES[10]}
    for i in range(5, 13):
        source_journal(store, DATES[i], [live(i)] if i == 5 else [lawmaker] if i == 8 else [trouble] if i == 10 else [])
        rt.run_step(store, broker, cal(i), at(DATES[i]))
        s = store.get_state(rt.STATE)
        if i == 8:
            item = s['open']['LMT']
            # A second positive record adds no conviction by itself.
            assert item['now']['probability'] <= item['probability']+1e-6 and abs(item['now']['from_developments']) < .03
            assert item['updates'][-1]['new'][0]['source'] == 'Congressional disclosures' and 'cannot yet say' in item['updates'][-1]['new'][0]['effect']
        if i == 10:
            assert s['open']['LMT']['now']['from_developments'] < -.2
    assert not s['open'] and s['ledgers'][rt.BOOK]['fills'][-1]['reason']['rule'] in ('distress', 'reasoning')
    closed = next(c for c in s['recent'] if c['id'] == 'e1')
    assert [n['other'] for u in closed['updates'] for n in u['new']] == ['g1', 'k1']


def test_turbulence_needs_history_and_uses_nothing_later():
    from midas.v5.thesis_runtime import turbulence
    days = sessions(300)
    calm = {d: {'close': 100*(1+.001*(-1)**i)} for i, d in enumerate(days)}
    wild = {**calm, **{d: {'close': 100*(1+.03*(-1)**i)} for i, d in enumerate(days) if i >= 280}}
    assert turbulence({d: calm[d] for d in days[:60]}, days[59]) is None
    assert turbulence(wild, days[-1]) > .9
    assert turbulence(wild, days[270]) == turbulence(calm, days[270])


def test_long_event_ids_stay_distinct_and_fit_the_key_column():
    from midas.v5 import thesis
    from midas.v5.thesis_runtime import RECORD
    award = 'transaction:CONT_AWD_'+'N0001923C0012_9700_'*5
    ids = [thesis.public_id(award+m) for m in (':P00001:2026-10-01', ':P00002:2026-10-01', ' odd/id?')]
    assert len(set(ids)) == 3
    assert all(re.fullmatch(r'[A-Za-z0-9:._-]{1,120}', RECORD+i) for i in ids)
    assert thesis.public_id('form4:0001-26-000123') == 'form4:0001-26-000123'


def test_the_site_shows_what_was_learned_before_the_new_model_first_runs(store):
    """Between a release and the next close only the old state exists, or a new state that has not run yet."""
    import json
    from midas.v5 import presentation, views
    assert presentation.overview(store)['thesis'] is None, 'with neither, nothing is claimed'
    store.set_state(rt.BEFORE, {**rt.initial(), 'version': 'thesis-v6', 'last_session': DAY, 'created_at': 'then', 'updated_at': 'then', 'ledgers': {'thesis-v6': book.empty('thesis-v6')}})
    for _ in range(2):
        x = presentation.overview(store)
        assert x['thesis']['last_session'] == DAY and x['thesis']['portfolio']['equity'] == book.CAPITAL
        json.dumps([x, views.signals(store), presentation.laboratory(store)], allow_nan=False)
        store.state_once(rt.STATE, rt.begin(store))
