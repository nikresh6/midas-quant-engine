from datetime import datetime, timedelta, timezone
import pytest
import requests
from midas import alternative_ingestion as sec
from midas.v5 import jobs, ownership as own, thesis as m, thesis_runtime as rt
from test_v5_thesis import DATES, Broker, at, cal, live, source_journal

UTC = timezone.utc
ISSUERS = {'ABC': {'cik': 111, 'name': 'ABC Co', 'exchange': 'NYSE'}, 'TWO': {'cik': 222, 'name': 'Two', 'exchange': 'NYSE'},
           'TWOB': {'cik': 222, 'name': 'Two', 'exchange': 'NYSE'}}


def acc(n):
    return f'0000000001-26-{n:06d}'


def line(cik, form, n, day):
    # The real daily file, checked against EDGAR on 2026-12-23, writes dates without dashes.
    return f'{cik}|Name|{form}|{day.replace("-", "")}|edgar/data/{cik}/{acc(n)}.txt'


def index(day, rows):
    return '\n'.join(['CIK|Company Name|Form Type|Date Filed|File Name', '---', *rows]).encode()


def filing(cik=111, stakes=(9.9, 9.9), event='09/03/2026', purpose='Seeks board changes.'):
    people = ''.join(f'<reportingPersonInfo><reportingPersonName>Fund {i}</reportingPersonName><percentOfClass>{p}</percentOfClass></reportingPersonInfo>' for i, p in enumerate(stakes))
    return f'''<SEC-DOCUMENT><TYPE>SCHEDULE 13D<XML>
<edgarSubmission xmlns="http://www.sec.gov/edgar/schedule13D"><formData><coverPageHeader><dateOfEvent>{event}</dateOfEvent>
<issuerInfo><issuerCIK>{cik:010d}</issuerCIK></issuerInfo></coverPageHeader><reportingPersons>{people}</reportingPersons>
<items1To7><item4><transactionPurpose>{purpose}</transactionPurpose></item4></items1To7></formData></edgarSubmission></XML>'''.encode()


ROW = {'accession': acc(1), 'path': f'edgar/data/111/{acc(1)}.txt'}
NOW = datetime(2026, 9, 9, 15, tzinfo=UTC)


def test_index_counts_a_filing_once_and_leaves_amendments_out():
    d = '2026-09-08'
    raw = index(d, [line(111, 'SCHEDULE 13D', 1, d), line(999, 'SCHEDULE 13D', 1, d), line(888, 'SCHEDULE 13D', 2, d),
                    line(111, 'SCHEDULE 13D/A', 3, d), line(111, 'SCHEDULE 13G', 4, d), line(111, '8-K', 5, d)])
    x = own.parse_index(raw, d, ISSUERS)
    assert [r['accession'] for r in x['rows']] == [acc(1)] and x['initial'] == 2 and x['amendments'] == 1
    with pytest.raises(ValueError):
        own.parse_index(b'<html>blocked</html>', d, ISSUERS)


def test_joint_filers_are_not_added_together():
    e, why = own.parse_filing(filing(), ROW, '2026-09-08', ISSUERS, NOW)
    assert why is None and e['stake_percent'] == 9.9 and e['symbol'] == 'ABC' and e['research_only']
    assert e['transaction_dates'] == ['2026-09-03'] and e['excerpt'] == 'Seeks board changes.'


@pytest.mark.parametrize('raw,reason', [
    (b'no xml here', 'no_structured_data'), (filing(cik=5), 'issuer_not_listed'), (filing(cik=222), 'several_share_classes'),
    (filing().replace(b'</formData>', b''), 'unreadable_xml'),
    (filing().replace(b'<formData>', b'<!DOCTYPE x [<!ENTITY a "b">]><formData>'), 'unsafe_xml')])
def test_unusable_filings_give_a_reason_not_an_event(raw, reason):
    assert own.parse_filing(raw, ROW, '2026-09-08', ISSUERS, NOW) == (None, reason)


def test_warrants_are_not_a_second_share_class_and_preferred_stock_is_refused():
    listed = {**ISSUERS, 'ABCW': ISSUERS['ABC'], 'ABC-U': ISSUERS['ABC']}
    e, _ = own.parse_filing(filing(), ROW, '2026-09-08', listed, NOW)
    assert e['symbol'] == 'ABC'
    titled = lambda t: filing().replace(b'<issuerInfo>', f'<securitiesClassTitle>{t}</securitiesClassTitle><issuerInfo>'.encode())
    assert own.parse_filing(titled('Series B Preferred Stock'), ROW, '2026-09-08', ISSUERS, NOW) == (None, 'not_common_shares')
    assert own.parse_filing(titled('Class A Common Stock'), ROW, '2026-09-08', ISSUERS, NOW)[0]['symbol'] == 'ABC'


def test_missing_stake_and_impossible_date_stay_unknown():
    e, _ = own.parse_filing(filing(stakes=('n/a',), event='12/31/2026'), ROW, '2026-09-08', ISSUERS, NOW)
    assert e['stake_percent'] is None and e['transaction_dates'] == []
    values = m.factors({**e, 'market_context': None}, '2026-09-09')
    assert values['stake'] is None and values['delay'] is None and values['priced_in'] is None


class Client:
    """Stands in for the shared SEC client; no network."""
    pages, calls, fail = {}, [], set()

    def __init__(self, agent, store, now):
        self.blocked = False

    def get(self, url, cap):
        Client.calls.append(url)
        if url in Client.fail:
            raise requests.ConnectionError('down')
        return Client.pages[url]

    def close(self):
        pass


@pytest.fixture
def edgar(store, monkeypatch):
    monkeypatch.setenv('MIDAS_SEC_USER_AGENT', 'test test@example.com')
    monkeypatch.setattr(sec, 'SECClient', Client)
    Client.pages, Client.calls, Client.fail = {}, [], set()
    store.set_state(sec.MAP_KEY, {'issuers': ISSUERS, 'checked_at': at(DATES[5]).isoformat()})

    def publish(day, count, seen=True):
        rows = [line(111, 'SCHEDULE 13D', n, day) for n in range(1, count+1)]
        y, mo = day[:4], int(day[5:7])
        Client.pages[f"{sec.SEC_ROOT}edgar/daily-index/{y}/QTR{(mo-1)//3+1}/master.{day.replace('-', '')}.idx"] = index(day, rows)
        for n in range(1, count+1):
            Client.pages[f'{sec.SEC_ROOT}edgar/data/111/{acc(n)}.txt'] = filing()
        if seen:
            store.set_state(sec.PREFIX+'index:'+day, {'parsed': {'rows': []}, 'checked_at': (datetime.fromisoformat(day)+timedelta(days=1)).isoformat()})
    return publish


def test_never_asks_for_an_index_the_live_fund_has_not_fetched(store, edgar):
    edgar(DATES[5], 1, seen=False)
    assert own.run_step(store, None, cal(6), at(DATES[6]))['status'] == 'waiting_for_index'
    assert Client.calls == [] and own.status(store) is None


def test_a_file_the_live_fund_reached_but_could_not_read_is_enough(store, edgar):
    edgar(DATES[5], 1, seen=False)
    key, tried = sec.PREFIX+'index:'+DATES[5], at(DATES[6]).isoformat()
    store.set_state(key, {'attempted_at': tried, 'last_error': {'error': 'HTTPError', 'http_status': 403}})
    assert own.run_step(store, None, cal(6), at(DATES[6]))['status'] == 'waiting_for_index' and Client.calls == []
    store.set_state(key, {'attempted_at': tried, 'last_error': sec.error(ValueError('invalid EDGAR master index'))})
    assert own.run_step(store, None, cal(6), at(DATES[6]))['status'] == 'completed'


def test_batches_resume_and_a_day_is_written_once(store, edgar):
    edgar(DATES[5], own.BATCH+2)
    Client.fail = {f'{sec.SEC_ROOT}edgar/data/111/{acc(2)}.txt'}
    first = own.run_step(store, None, cal(6), at(DATES[6]))
    assert first['status'] == 'partial' and store.get_state(own.DAY+DATES[5]) is None
    assert own.run_step(store, None, cal(6), at(DATES[6]))['status'] == 'completed'
    day = store.get_state(own.DAY+DATES[5])
    assert len(day['events']) == own.BATCH+1 and day['skipped'] == {'download_failed': 1}
    calls = len(Client.calls)
    assert own.run_step(store, None, cal(6), at(DATES[6]))['status'] == 'waiting_for_index' and len(Client.calls) == calls


def test_stale_progress_cannot_repeat_a_finished_batch(store, edgar):
    edgar(DATES[5], own.BATCH+2)
    own.run_step(store, None, cal(6), at(DATES[6]))
    store.set_state(own.WORK+DATES[5], {})
    assert own.run_step(store, None, cal(6), at(DATES[6]))['status'] == 'already_running_or_complete'


def test_index_failure_is_reported_and_isolated(store, edgar, monkeypatch):
    edgar(DATES[5], 1)
    Client.fail = set(Client.pages)
    assert own.run_step(store, None, cal(6), at(DATES[6]))['status'] == 'failed'
    assert own.status(store)['status'] == 'failing' and store.get_state(own.DAY+DATES[5]) is None


def test_event_is_watched_measured_and_learned_without_a_trade(store, edgar):
    edgar(DATES[25], 1)
    assert own.run_step(store, None, cal(26), at(DATES[26]))['status'] == 'completed'
    broker = Broker(lambda s, i: 100. if s == 'SPY' else 50+i*.5)
    for i in range(26, 26+m.HORIZON+1):
        source_journal(store, DATES[i])
        assert rt.run_step(store, broker, cal(i), at(DATES[i]))['status'] == 'completed'
    s, saved = store.get_state(rt.STATE), store.get_state(rt.RECORD+'13d:'+acc(1))
    assert saved['verdict'] == 'watching' and saved['title'] == 'New owner disclosed 9.9% of ABC' and saved['market']['liquidity_proxy_passed']
    assert not s['ledgers'][rt.BOOK]['fills'] and s['beliefs']['by_source'][own.SOURCE]['events'] == 1
    done = s['pending_outcomes']['13d:'+acc(1)]['resolved']
    assert set(done) == {'1', '5', '10', '20'}
    # Bought at the next open and sold at the 20th close, with the live fund's costs on both legs.
    entry, last = 50+27*.5, 50+46*.5
    assert done['20'] == pytest.approx((last*.999/(entry*1.001)-1)-(.999/1.001-1), abs=1e-6)
    # One committed journal holds the evidence, and the live fund's own journal is untouched.
    assert store.get_state(rt.JOURNAL+DATES[46])['ownership_resolved'][0]['horizon'] == 20
    assert store.get_state(rt.SOURCE_JOURNAL+DATES[26])['signals'] == []


def test_missing_ownership_prices_never_stop_the_thesis_step(store, edgar):
    edgar(DATES[25], 1)
    own.run_step(store, None, cal(26), at(DATES[26]))
    class Partial(Broker):
        def daily_bars(self, symbols, **k):
            if 'ABC' in symbols and 'SPY' not in symbols:
                raise requests.HTTPError('invalid symbol')
            return super().daily_bars(symbols, **k)
    source_journal(store, DATES[26])
    assert rt.run_step(store, Partial(lambda s, i: 100.), cal(26), at(DATES[26]))['status'] == 'completed'
    assert store.get_state(rt.RECORD+'13d:'+acc(1))['assessment']['factors']['priced_in'] is None


def test_long_event_ids_are_learned_from(store):
    """The source journal reports the raw id; the thesis is stored under its hash."""
    broker, raw = Broker(lambda s, i: 100.), 'usaspending:'+'x'*120
    source_journal(store, DATES[5], [{**live(5, move=-.2), 'signal_id': raw}])
    rt.run_step(store, broker, cal(5), at(DATES[5]))
    source_journal(store, DATES[27], [], [{'event_id': raw, 'horizon': 20, 'excess_return': .06, 'decision_session': DATES[5]}])
    rt.run_step(store, broker, cal(27), at(DATES[27]))
    assert store.get_state(rt.STATE)['beliefs']['by_source']['SEC Form 4']['events'] == 1


def test_unresolvable_events_expire_and_are_counted(store):
    state = rt.initial()
    state['pending_outcomes'] = {'old': {'source': own.SOURCE, 'symbol': 'ABC', 'session': '2026-01-05', 'resolved': {}, 'factors': {}, 'noise_bp': None, 'gates': [], 'verdict': 'watching'}}
    raw = Broker(lambda s, i: 100.).daily_bars(['SPY'], now=at(DATES[5]))
    fresh, record, _, _ = rt.step(state, [{'session': DATES[5], 'signals': []}], raw, at(DATES[5]), cal(5))
    assert not fresh['pending_outcomes'] and fresh['expired'] == 1 and record['expired_events'] == ['old']


def test_scheduler_runs_it_and_stays_quiet_when_idle(store, monkeypatch):
    seen = []
    monkeypatch.setattr(own, 'run_step', lambda *a: seen.append(1) or {'status': 'waiting_for_index'})
    out = jobs.tick(store, None, [], at(DATES[6]))
    assert seen and not any(o['job'] == 'v5:ownership' for o in out)
