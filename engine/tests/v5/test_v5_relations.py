"""Each promise the relationship learner makes, as a test."""
from datetime import datetime, timezone
import numpy as np
import pytest
from midas.v5 import relations as r, thesis as m

NOW, DAY = datetime(2026, 10, 20, 21, tzinfo=timezone.utc), '2026-10-20'
CONTEXT = {'relative_five_session_move': 0., 'annualized_volatility_20': .25, 'liquidity_proxy_passed': True, 'median_daily_dollar_volume_20': 2e9}


def insider(**k):
    return {'signal_id': 'i1', 'symbol': 'LMT', 'source': 'SEC Form 4', 'amount': 2e6, 'transaction_dates': ['2026-10-16'], 'publication_date': '2026-10-19',
            'observed_at': '2026-10-20T20:00:00+00:00', 'reporting_owners': [{'owner_cik': '7', 'officer': True, 'officer_title': 'CFO'}],
            'source_assessment': {'context': {'distinct_other_owners': 2}}, 'market_context': CONTEXT, **k}


def contract(**k):
    return {'signal_id': 'c1', 'symbol': 'LMT', 'source': 'USAspending', 'amount': 3e8, 'event_date': '2026-10-18', 'observed_at': '2026-10-20T20:00:00+00:00',
            'fundamentals': {'facts': {'revenue': {'value': 5e9}}}, 'market_context': CONTEXT, **k}


def lawmaker(**k):
    return {'signal_id': 'g1', 'symbol': 'LMT', 'source': 'Congressional disclosures', 'amount': 15001., 'transaction_dates': ['2026-09-25'],
            'publication_date': '2026-10-15', 'observed_at': '2026-10-15T20:00:00+00:00', 'research_only': True, 'market_context': CONTEXT, **k}


def judge(signal, company=(), beliefs=None):
    return m.build(signal, DAY, NOW, beliefs or m.initial_beliefs(), company=[m.event_record(s, DAY) for s in company])


def planted(effect, n=1500, seed=1, pair='contract+insider'):
    """Alternating days: insider purchase alone, then with a contract that is worth `effect`."""
    rng, rows = np.random.default_rng(seed), []
    for i in range(n):
        found = [{'kind': 'separate', 'source': 'USAspending', 'pair': pair, 'distress': False, 'conditions': {}}] if i % 2 else []
        rows.append({'source': 'SEC Form 4', 'symbol': f'S{i % 400}', 'decision_session': str(np.busday_offset('2010-01-04', i//4)), 'noise_bp': 900,
                     'columns': r.columns('SEC Form 4', {'base': 1.}, None, found), 'excess_return': (25+effect*(i % 2)+rng.normal(0, 900))/1e4})
    return m.learn(m.initial_beliefs(), rows)


def test_a_second_positive_event_adds_nothing_until_it_is_studied():
    alone, both = judge(insider()), judge(insider(), [contract(), lawmaker()])
    assert both['assessment']['edge_bp'] == pytest.approx(alone['assessment']['edge_bp'])
    assert both['assessment']['uncertainty_bp'] > alone['assessment']['uncertainty_bp']
    assert both['assessment']['probability'] < alone['assessment']['probability']
    assert 'does not yet know' in both['story']


def test_a_promising_but_unproven_relationship_is_shown_and_not_counted():
    b = planted(150, n=700)
    row = r.table(b)['pair:contract+insider']
    assert row['tier'] != 'supported' and row['effect_bp'] > 10
    a = judge(insider(), [contract()], b)['assessment']
    part = next(p for p in a['relations'] if p['key'] == 'pair:contract+insider')
    assert part['held_back'] and part['counted_bp'] == 0 and a['held_back_bp'] > 10


def test_an_unproven_negative_relationship_counts_at_once():
    b = planted(-200, n=600)
    a = judge(insider(), [contract()], b)['assessment']
    part = next(p for p in a['relations'] if p['key'] == 'pair:contract+insider')
    assert part['counted_bp'] < -10 and not part['held_back']


def test_a_strong_repeated_relationship_becomes_supported_and_then_counts():
    b = planted(400, n=2400)
    row = r.table(b)['pair:contract+insider']
    assert row['tier'] == 'supported' and row['basis'] == ['forward'] and row['forward']['companies'] >= r.MIN_COMPANIES
    t = judge(insider(), [contract()], b)
    assert any(x['key'] == 'pair:contract+insider' for x in t['evidence']['supported'])
    assert t['assessment']['edge_bp'] > judge(insider(), (), b)['assessment']['edge_bp']+100


def test_a_few_spectacular_cases_prove_nothing():
    rows = [{'source': 'SEC Form 4', 'symbol': f'S{i}', 'decision_session': str(np.busday_offset('2020-01-01', i*3)), 'noise_bp': 900, 'excess_return': .25,
             'columns': r.columns('SEC Form 4', {'base': 1.}, None, [{'kind': 'separate', 'source': 'USAspending', 'pair': 'contract+insider', 'distress': False, 'conditions': {}}])}
            for i in range(8)]
    row = r.table(m.learn(m.initial_beliefs(), rows))['pair:contract+insider']
    assert row['tier'] == 'unproven' and row['forward']['cases'] == 8 and row['effect_bp'] < 40


def test_narrow_combinations_borrow_from_broad_ones():
    t = r.table(planted(400, n=2400))
    # Never observed, but its family was, so it moves a little and stays uncertain and unproven.
    other = t['pair:congress+contract']
    assert 0 < other['effect_bp'] < t['pair:contract+insider']['effect_bp']/2 and other['tier'] == 'unproven' and other['forward']['cases'] == 0


def test_same_person_or_same_news_counts_once():
    owner = {'signal_id': 'o1', 'symbol': 'LMT', 'source': 'SEC 13D', 'stake_percent': 8., 'owners': ['Jane Q. Doe'], 'publication_date': '2026-10-18', 'market_context': CONTEXT}
    buyer = insider(reporting_owners=[{'owner_cik': '7', 'name': 'JANE Q DOE'}])
    x = r.link(m.event_record(buyer, DAY), m.event_record(owner, DAY))
    assert x['kind'] == 'same_information'
    report = {'signal_id': 'k1', 'symbol': 'LMT', 'source': 'SEC 8-K', 'items': ['1.01'], 'event_date': '2026-10-20', 'publication_date': '2026-10-20', 'market_context': CONTEXT}
    t = judge(contract(), [report])
    assert t['links'][0]['kind'] == 'same_information' and 'pair:any' not in t['assessment']['columns'] and t['assessment']['columns']['repeat:any'] == 1
    assert 'counts once' in t['story']


def test_order_decides_whether_someone_could_be_copying():
    award = m.event_record(contract(publication_date='2026-10-10', event_date='2026-10-08'), DAY)
    after, before = m.event_record(insider(), DAY), m.event_record(insider(transaction_dates=['2026-10-09']), DAY)
    assert r.link(after, award)['conditions']['unaware'] == 0 and r.link(before, award)['conditions']['unaware'] == 1
    unknown = r.link(m.event_record(insider(transaction_dates=[]), DAY), award)
    assert unknown['conditions']['unaware'] is None and 'unknown' in unknown['why']


def test_an_unmeasured_condition_is_neutral():
    found = [{'kind': 'separate', 'source': 'USAspending', 'pair': 'contract+insider', 'distress': False, 'conditions': {'close': None, 'material': .5, 'unaware': 1.}}]
    row = r.columns('SEC Form 4', {'base': 1.}, {'turbulent': None, 'small': 1.}, found)
    assert not any(k.endswith((':close', ':material', ':turbulent')) for k in row)
    assert row['when:contract+insider:unaware'] == .5 and row['context:insider:small'] == .5


def test_later_records_never_reach_an_earlier_decision():
    later = m.event_record(contract(event_date='2026-10-25', observed_at='2026-10-27T20:00:00+00:00'), '2026-10-27')
    assert r.links(m.event_record(insider(), DAY), [later]) == []


def test_nearby_distress_lowers_a_positive_case():
    trouble = {'signal_id': 'k9', 'symbol': 'LMT', 'source': 'SEC 8-K', 'items': ['2.04'], 'event_date': '2026-10-12', 'publication_date': '2026-10-12', 'market_context': CONTEXT}
    alone, both = judge(insider()), judge(insider(), [trouble])
    assert both['assessment']['edge_bp'] < alone['assessment']['edge_bp']-50 and both['verdict'] == 'rejected'


def test_e_values_and_false_discovery_control():
    assert r.e_value(0., 30., 0., 30.) == pytest.approx(1)
    assert r.e_value(0., 3., 0., 30.) == pytest.approx(.1)
    # One in ten tests needs 100 to pass alone, but two together need only 50 each.
    base = {str(i): 1. for i in range(8)}
    assert r.accepted({**base, 'a': 60., 'b': 1.}) == set()
    assert r.accepted({**base, 'a': 60., 'b': 55.}) == {'a', 'b'}


def test_same_answer_in_one_batch_or_many():
    rows = [{'source': 'USAspending', 'symbol': f'S{i}', 'decision_session': str(np.busday_offset('2020-01-01', i)), 'noise_bp': 900, 'factors': {'base': 1., 'materiality': i/40}, 'excess_return': .01*(i % 5)} for i in range(40)]
    a, b = m.learn(m.initial_beliefs(), rows), m.initial_beliefs()
    for x in rows:
        m.learn(b, [x])
    x, y = r.table(a), r.table(b)
    assert all(x[k]['effect_bp'] == pytest.approx(y[k]['effect_bp'], abs=1e-4) for k in x)
    assert a['scores']['full'] == pytest.approx(b['scores']['full'], abs=1e-5)


def test_saved_beliefs_refuse_a_changed_design():
    b = m.initial_beliefs()
    b['design'] = 'something-else'
    with pytest.raises(ValueError):
        m.learn(b, [{'source': 'SEC Form 4', 'decision_session': 'x', 'factors': {'base': 1.}, 'excess_return': 0.}])


def test_evidence_groups_never_present_a_guess_as_support():
    e = judge(insider(), [contract(), lawmaker()])['evidence']
    assert set(e) == {'facts', 'supported', 'possible', 'against', 'unproven'} and e['supported'] == []
    assert len(e['facts']) >= 4 and any(x['key'] == 'pair:contract+insider' for x in e['unproven'])
    assert all(x['tier'] != 'supported' for x in e['possible'] if x.get('tier'))
