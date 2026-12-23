"""The historical study must see only what was public, and must fill nothing in."""
from datetime import date, timedelta
import importlib.util
import json
from pathlib import Path
import numpy as np
import pytest
from midas.v5 import relations

spec = importlib.util.spec_from_file_location('study', Path(__file__).parents[2]/'scripts/build_relationship_history.py')
study = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study)


@pytest.fixture
def cache(tmp_path):
    days, d = [], date(2014, 1, 1)
    while d < date(2016, 12, 31):
        if d.weekday() < 5:
            days.append(d.isoformat())
        d += timedelta(1)
    rng = np.random.default_rng(3)
    for symbol in ('SPY', 'LMT', 'ZZZ'):
        c = 100*np.exp(np.cumsum(rng.normal(0, .01, len(days))))
        np.savez(tmp_path/f'bars-{symbol}.npz', d=np.array(days), o=c*1.001, c=c, v=np.full(len(days), 5e7 if symbol != 'ZZZ' else 1e4))
    study.save(tmp_path/'tickers.json', {'0': {'cik_str': 1, 'ticker': 'LMT', 'title': 'LOCKHEED MARTIN CORP'}, '1': {'cik_str': 2, 'ticker': 'ZZZ', 'title': 'Zed Inc'}})
    owner = lambda n: [{'owner_cik': str(n), 'name': f'P{n}', 'officer': True, 'director': False, 'officer_title': 'CEO'}]
    filings = [{'id': f'f{n}', 'cik': c, 'filed': f, 'amount': 500_000., 'dates': [t], 'owners': owner(n)} for n, c, f, t in
               ((7, 1, '2015-06-10', '2015-06-08'), (8, 1, '2015-06-12', '2015-06-11'), (9, 2, '2015-06-10', '2015-06-08'))]
    for y, q in study.QUARTERS:
        study.save(tmp_path/f'insider-{y}q{q}.json', filings if (y, q) == (2015, 2) else [])
        study.save(tmp_path/f'revenue-{y}q{q}.json', [{'cik': 1, 'filed': '2015-02-10', 'period': '2014-12-31', 'value': 1e9}, {'cik': 1, 'filed': '2015-06-09', 'period': '2015-03-31', 'value': 9e9}] if (y, q) == (2015, 1) else [])
    study.save(tmp_path/'contract-LMT.json', [{'id': 'a', 'award': 'A', 'acted': '2015-03-02', 'amount': 5e7, 'defence': True}, {'id': 'b', 'award': 'B', 'acted': '2015-05-01', 'amount': 9e7, 'defence': False}])
    return tmp_path


def test_events_are_used_only_after_they_were_public(cache):
    rows, dropped = study.cases(cache)
    seen = {(r['source'], r['decision_session']) for r in rows}
    # Defence waits 90 days (31 May, a Sunday), others 30 days (31 May), filings until the next session.
    assert seen == {('USAspending', '2015-06-01'), ('SEC Form 4', '2015-06-11'), ('SEC Form 4', '2015-06-15')}
    assert dropped == {'too thinly traded': 1}
    contract = next(r for r in rows if r['source'] == 'USAspending')
    # The later annual report was not filed yet, so the larger award is judged against the older revenue.
    assert contract['columns']['signal:contract:materiality'] == pytest.approx(np.log10(.09/.001)/2)
    assert not any(k.startswith('pair') for k in contract['columns'])
    first, second = sorted((r for r in rows if r['source'] == 'SEC Form 4'), key=lambda r: r['decision_session'])
    assert first['columns']['pair:contract+insider'] == 1
    assert 'signal:insider:cluster' not in first['columns'] and second['columns']['signal:insider:cluster'] == pytest.approx(1/3)


def test_outcome_starts_at_the_next_open_and_never_fills_a_gap(cache):
    sessions = np.load(cache/'bars-SPY.npz')['d'].tolist()
    p, spy = study.Prices(cache, 'LMT', sessions), study.Prices(cache, 'SPY', sessions)
    cost = .999/1.001
    assert study.outcome(p, spy, 50) == pytest.approx((p.c[70]/p.o[51]-spy.c[70]/spy.o[51])*cost)
    p.c[60] = np.nan
    assert study.outcome(p, spy, 50) is None and study.outcome(p, spy, len(sessions)-5) is None


def test_company_names_match_in_full():
    assert study.core('LOCKHEED MARTIN CORP') == study.core('Lockheed Martin Corporation') and study.core('NORTHROP GRUMMAN CORP /DE/') == 'NORTHROP GRUMMAN'
    assert study.core('The Boeing Company') == 'BOEING' and study.core('CACI, INC. - FEDERAL') != study.core('CACI INTERNATIONAL INC /DE/')


def test_study_is_learned_from_the_priors_and_written_apart(cache, monkeypatch, capsys):
    target = cache/'out.json'
    monkeypatch.setattr(relations, 'HISTORY_FILE', target)
    monkeypatch.setattr(study, 'ProcessPoolExecutor', study.ThreadPoolExecutor)
    study.build(cache, True)
    saved = json.loads(target.read_text())
    assert saved['design'] == relations.design()['id'] and saved['events'] == 3 and saved['passed'] == []
    assert 'Placebo' in capsys.readouterr().out
    relations.history.cache_clear()


@pytest.mark.with_history
def test_shipped_study_matches_the_model_and_claims_nothing_it_did_not_find():
    from midas.v5 import thesis as model
    h = relations.history()
    assert h['design'] == relations.design()['id'] and h['events'] == 74303 and h['passed'] == []
    assert relations.SHARED_BP == pytest.approx(h['shared_shock_bp'], rel=.05)
    table = relations.table(model.initial_beliefs())
    assert not [k for k, r in table.items() if r['tier'] in ('supported', 'possible')]
    pair = table['pair:contract+insider']
    assert pair['historical']['effective'] > 500 and pair['forward']['cases'] == 0
    # A large contract leaned positive, but so did the same companies six months later.
    assert table['signal:contract:materiality']['historical']['echo']
    # Lawmakers' trades have no reliable bulk record, so nothing may be claimed about them.
    assert table['pair:congress+contract']['historical']['cases'] == 0


@pytest.mark.with_history
def test_history_lowers_confidence_but_is_never_counted_as_live_evidence():
    from midas.v5 import thesis as model
    b = model.initial_beliefs()
    now = relations.estimates(b, True)['signal:insider:base']['effect_bp']
    alone = relations.estimates(b, False)['signal:insider:base']['effect_bp']
    assert now < alone and b['events'] == 0 and b['scores']['cases'] == 0
