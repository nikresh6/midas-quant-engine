"""Historical, point-in-time study of insider purchases and federal contracts.

THE DESIGN BELOW WAS COMMITTED BEFORE ANY OUTCOME WAS COMPUTED. Changing it after
seeing results is a new trial and must be logged in ``midas/v5/research_log.py``.

Question     When do an insider purchase, a federal contract, their context and
             their combination say anything about the next 20 sessions against SPY?
Insider      SEC insider data sets. Original Form 4, direct open-market purchase
             (code P, acquired), no equity swap, at least $25,000 in one filing.
             Decided at the close of the first session AFTER the filing date.
Contract     USAspending transactions of at least $1 million for the live engine's
             own target list, found through the parent company recorded with each award.
             The parent's legal name must match in full, ignoring only suffixes such as
             Corp. The largest award per company and session is kept.
             The site hides defence records for 90 days, so they count as public 90 days
             after the action. Others count as public after 30.
Revenue      SEC financial statement data sets, latest annual figure FILED by then.
Prices       Yahoo daily bars adjusted for splits and dividends. Next open to the
             close 20 sessions later, 10 bp a side, minus the same trade in SPY.
Companies    Every target, plus the first 2,500 others with a qualifying purchase in
             the order of SHA-256 of their SEC number. No result can affect the choice.
Tradeable    Median daily volume of at least $1 million over the prior 20 sessions.
             Split-adjusted price is not screened, because later splits would leak in.
Model        ``midas.v5`` unchanged: same factors, links, priors, shared shock, tests.
Placebo      The same events moved 126 sessions later. It should find nothing.

Known limits: only companies still listed today have prices, so failures are missing
and results lean optimistic. No reliable official bulk record of lawmakers' trades
exists, and 13D and 8-K details are not in bulk form, so 56 relationships stay untested.

    MIDAS_SEC_USER_AGENT="name contact" PYTHONPATH=engine python engine/scripts/build_relationship_history.py CACHE fetch
    PYTHONPATH=engine MIDAS_ENV=development python engine/scripts/build_relationship_history.py CACHE build [--write]
"""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
import csv
import io
import json
import os
import re
import sys
import time
import zipfile
import numpy as np
import requests
from midas import alternative_history as old, alternative_ingestion as live
from midas.v5 import relations, thesis as model, thesis_runtime as runtime

FIRST, LAST = '2010-01-04', '2026-09-30'
QUARTERS = [(y, q) for y in range(2009, 2027) for q in range(1, 5) if (2009, 4) <= (y, q) <= (2026, 3)]
OTHERS, MIN_DOLLARS, HORIZON, PLACEBO = 2500, 1_000_000, model.HORIZON, 126
SEC = 'https://www.sec.gov/files/'
TAGS = ('RevenueFromContractWithCustomerExcludingAssessedTax', 'Revenues', 'SalesRevenueNet')
SUFFIX = {'CORP', 'CORPORATION', 'INC', 'INCORPORATED', 'CO', 'COMPANY', 'LLC', 'LTD', 'PLC', 'LP', 'THE'}
# The Raytheon name belonged to a different listed company until this merger closed.
NAME_FROM = {'RAYTHEON': '2020-04-03'}


def core(name):
    words = re.sub(r'[^A-Z0-9 ]', '', re.sub(r'/[A-Z]+/?', ' ', str(name).upper()).replace('-', ' ').replace(',', ' ')).split()
    while words and words[-1] in SUFFIX:
        words.pop()
    return ' '.join(words[1:] if words[:1] == ['THE'] else words)


def save(path, value):
    path.with_suffix('.tmp').write_text(json.dumps(value))
    path.with_suffix('.tmp').rename(path)


def get(url, tries=5, **kw):
    for n in range(tries):
        try:
            r = requests.request('POST' if 'json' in kw else 'GET', url, timeout=90, **kw)
            if r.status_code == 404:
                return None
            if r.status_code < 400:
                return r
        except requests.RequestException:
            pass
        time.sleep(2**n)
    raise RuntimeError(f'No answer from {url.split("?")[0]}')


# ---------- fetch: raw public records only, no outcome is read here ----------

def rows_of(z, name):
    return csv.DictReader(io.TextIOWrapper(z.open(name), 'utf-8', errors='replace'), delimiter='\t', quoting=csv.QUOTE_NONE)


def iso(value):
    return datetime.strptime(value, '%d-%b-%Y').date().isoformat() if value else None


def insiders(cache, year, quarter, agent):
    path = cache/f'insider-{year}q{quarter}.json'
    if path.exists():
        return
    base = 'datastandardsinnovation' if (year, quarter) >= (2026, 1) else 'structureddata'
    r = None
    for folder in dict.fromkeys((base, 'structureddata', 'datastandardsinnovation')):
        r = r or get(f'{SEC}{folder}/data/insider-transactions-data-sets/{year}q{quarter}_form345.zip', headers=agent)
    z = zipfile.ZipFile(io.BytesIO(r.content))
    filings = {x['ACCESSION_NUMBER']: x for x in rows_of(z, 'SUBMISSION.tsv') if x['DOCUMENT_TYPE'] == '4'}
    bought = defaultdict(lambda: [0., set()])
    for t in rows_of(z, 'NONDERIV_TRANS.tsv'):
        if t['ACCESSION_NUMBER'] in filings and t['TRANS_CODE'] == 'P' and t['TRANS_ACQUIRED_DISP_CD'] == 'A' and t['DIRECT_INDIRECT_OWNERSHIP'] == 'D' and t['EQUITY_SWAP_INVOLVED'] not in ('1', 'true'):
            amount = live.positive(t['TRANS_SHARES'])*live.positive(t['TRANS_PRICEPERSHARE'])
            if amount:
                bought[t['ACCESSION_NUMBER']][0] += amount
                bought[t['ACCESSION_NUMBER']][1].add(iso(t['TRANS_DATE']))
    owners = defaultdict(list)
    for o in rows_of(z, 'REPORTINGOWNER.tsv'):
        if o['ACCESSION_NUMBER'] in bought:
            kind = o['RPTOWNER_RELATIONSHIP'].lower()
            owners[o['ACCESSION_NUMBER']].append({'owner_cik': o['RPTOWNERCIK'].lstrip('0'), 'name': o['RPTOWNERNAME'], 'officer': 'officer' in kind,
                                                  'director': 'director' in kind, 'officer_title': o['RPTOWNER_TITLE']})
    save(path, [{'id': a, 'cik': int(filings[a]['ISSUERCIK']), 'filed': iso(filings[a]['FILING_DATE']), 'amount': v, 'dates': sorted(d for d in ds if d), 'owners': owners[a]}
                for a, (v, ds) in sorted(bought.items()) if v >= live.MIN_PURCHASE])


def revenues(cache, year, quarter, agent, ciks):
    path = cache/f'revenue-{year}q{quarter}.json'
    if path.exists():
        return
    r = get(f'{SEC}dera/data/financial-statement-data-sets/{year}q{quarter}.zip', headers=agent)
    z = zipfile.ZipFile(io.BytesIO(r.content))
    reports = {x['adsh']: x for x in rows_of(z, 'sub.txt') if x['form'] in ('10-K', '10-K/A') and int(x['cik']) in ciks}
    found = {}
    for n in rows_of(z, 'num.txt'):
        x = reports.get(n['adsh'])
        if x and n['tag'] in TAGS and n['qtrs'] == '4' and n['uom'] == 'USD' and n['ddate'] == x['period'] and not n.get('coreg') and not n.get('segments') and live.positive(n['value']):
            found.setdefault(n['adsh'], {})[n['tag']] = float(n['value'])
    day = lambda v: f'{v[:4]}-{v[4:6]}-{v[6:8]}'
    save(path, [{'cik': int(reports[a]['cik']), 'filed': day(reports[a]['filed']), 'period': day(reports[a]['period']), 'value': next(v[t] for t in TAGS if t in v)} for a, v in found.items()])


def contracts(cache, symbol, names):
    path = cache/f'contract-{symbol}.json'
    if path.exists():
        return
    fields = ['Award ID', 'Mod', 'Recipient Name', 'Action Date', 'Transaction Amount', 'Awarding Agency', 'generated_internal_id']
    groups, out = defaultdict(set), {}
    for name in sorted(names):
        body = {'keyword': name, 'award_type': 'contracts', 'limit': 100, 'page': 1, 'sort': 'amount', 'order': 'desc'}
        for x in get(live.USA_URL.split('search/')[0]+'recipient/', json=body).json()['results']:
            if x['uei'] and x['recipient_level'] == 'P' and core(x['name']) in names:
                groups[NAME_FROM.get(core(x['name']), '2009-07-01')].add(x['uei'])
    def ask(ids, start, end, pages):
        for page in range(1, pages+1):
            body = {'filters': {'award_type_codes': ['A', 'B', 'C', 'D'], 'time_period': [{'start_date': start, 'end_date': end}], 'recipient_search_text': sorted(ids),
                                'award_amounts': [{'lower_bound': live.MIN_CONTRACT}]}, 'fields': fields, 'limit': 100, 'page': page, 'sort': 'Transaction Amount', 'order': 'desc'}
            data = get(live.USA_URL, json=body).json()
            for x in data['results']:
                if live.positive(x['Transaction Amount']) >= live.MIN_CONTRACT and x['Action Date']:
                    key = f"{x['generated_internal_id']}:{x['Mod']}:{x['Action Date']}"
                    out[key] = {'id': key, 'award': x['generated_internal_id'], 'acted': x['Action Date'], 'amount': x['Transaction Amount'], 'defence': 'Defense' in (x['Awarding Agency'] or '')}
            if not data['page_metadata']['hasNext'] or not data['results'] or live.positive(data['results'][-1]['Transaction Amount']) < live.MIN_CONTRACT:
                return False
        return True
    for since, ids in groups.items():
        if ask(ids, since, LAST, 1):
            for year in range(int(since[:4]), 2027):
                ask(ids, max(since, f'{year}-01-01'), min(f'{year}-12-31', LAST), 3)
    save(path, sorted(out.values(), key=lambda x: x['id']))


def bars(cache, symbol):
    path = cache/f'bars-{symbol}.npz'
    if path.exists():
        return True
    r = get(f'https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1=1230768000&period2=1798700400&interval=1d&events=div%2Csplits', headers={'User-Agent': 'Mozilla/5.0'})
    data = r and (r.json()['chart']['result'] or [None])[0]
    if not data or 'timestamp' not in data:
        np.savez_compressed(path, d=np.array([], dtype='U10'), o=[], c=[], v=[])
        return False
    q, adjusted = data['indicators']['quote'][0], data['indicators']['adjclose'][0]['adjclose']
    offset = data['meta'].get('gmtoffset', 0)
    table = [(datetime.utcfromtimestamp(t+offset).date().isoformat(), o*a/c, a, c*v) for t, o, c, v, a in zip(data['timestamp'], q['open'], q['close'], q['volume'], adjusted)
             if None not in (o, c, v, a) and min(o, c, a) > 0]
    # Column v is dollars traded, which a split does not change.
    np.savez_compressed(path, d=np.array([x[0] for x in table], dtype='U10'), o=np.array([x[1] for x in table]), c=np.array([x[2] for x in table]), v=np.array([x[3] for x in table]))
    return True


def listed(cache, agent=None):
    path = cache/'tickers.json'
    if not path.exists():
        save(path, get(SEC+'company_tickers.json', headers=agent).json())
    companies, titles = {}, {}
    for v in json.loads(path.read_text()).values():
        # The first ticker listed for a company is its main share class.
        companies.setdefault(int(v['cik_str']), v['ticker'].replace('.', '-'))
        titles[v['ticker'].replace('.', '-')] = (int(v['cik_str']), v['title'])
    return companies, titles


def purchases(cache):
    return [x for y, q in QUARTERS for x in json.loads((cache/f'insider-{y}q{q}.json').read_text())]


def chosen(cache):
    companies, titles = listed(cache)
    targets = {titles[s][0]: s for s in live.CONTRACT_TARGETS if s in titles}
    others = sorted({x['cik'] for x in purchases(cache)} & set(companies)-set(targets), key=lambda c: sha256(str(c).encode()).hexdigest())[:OTHERS]
    return targets, {**{c: companies[c] for c in others}, **targets}


def names_for(symbol, title):
    return {core(title)} | {core(n) for n, s in live.ALIASES.items() if s == symbol}


def fetch(cache):
    agent = {'User-Agent': os.environ['MIDAS_SEC_USER_AGENT']}
    companies, titles = listed(cache, agent)
    targets = {titles[s][0]: s for s in live.CONTRACT_TARGETS if s in titles}
    started = time.time()
    with ThreadPoolExecutor(3) as sec, ThreadPoolExecutor(6) as usa:
        # The SEC allows ten requests a second. Three slow downloads at a time stays far below it.
        a = [sec.submit(insiders, cache, y, q, agent) for y, q in QUARTERS]
        b = [usa.submit(contracts, cache, s, names_for(s, titles[s][1])) for s in targets.values()]
        c = [sec.submit(revenues, cache, y, q, agent, set(targets)) for y, q in QUARTERS]
        for name, jobs in (('insider quarters', a), ('contract companies', b), ('revenue quarters', c)):
            for j in jobs:
                j.result()
            print(f'{len(jobs)} {name} ready after {time.time()-started:.0f}s', flush=True)
    universe = chosen(cache)[1]
    with ThreadPoolExecutor(4) as pool:
        ok = list(pool.map(lambda s: bars(cache, s), ['SPY', *universe.values()]))
    print(f'{sum(ok)} of {len(ok)} price histories after {time.time()-started:.0f}s', flush=True)


# ---------- build ----------

class Prices:
    """Bars of one company, aligned to exchange sessions."""
    def __init__(self, cache, symbol, sessions):
        z = np.load(cache/f'bars-{symbol}.npz')
        at = {d: i for i, d in enumerate(sessions)}
        self.o, self.c, self.v = (np.full(len(sessions), np.nan) for _ in range(3))
        for d, o, c, v in zip(z['d'].tolist(), z['o'], z['c'], z['v']):
            if d in at:
                self.o[at[d]], self.c[at[d]], self.v[at[d]] = o, c, v


def context(p, spy, i):
    """Same measurements as the live engine, from closes up to the decision."""
    c, b = p.c[i-19:i+1], spy.c[i-19:i+1]
    if i < 20 or np.isnan(c).any():
        return None
    return {'annualized_volatility_20': float((c[1:]/c[:-1]-1).std(ddof=1)*np.sqrt(252)), 'median_daily_dollar_volume_20': float(np.median(p.v[i-19:i+1])),
            'relative_five_session_move': float(c[-1]/c[-6]-b[-1]/b[-6]), 'feed': 'Consolidated'}


def outcome(p, spy, i):
    span = slice(i+1, i+1+HORIZON)
    if i+HORIZON >= len(p.c) or np.isnan(p.c[span]).any() or np.isnan(p.o[i+1]):
        return None
    cost = (1-old.COST)/(1+old.COST)
    return float((p.c[i+HORIZON]/p.o[i+1]-spy.c[i+HORIZON]/spy.o[i+1])*cost)


def cases(cache, shift=0):
    z = np.load(cache/'bars-SPY.npz')
    sessions = z['d'].tolist()
    spy = Prices(cache, 'SPY', sessions)
    closes = {d: {'close': float(c)} for d, c in zip(sessions, spy.c)}
    after = lambda d: int(np.searchsorted(sessions, d, side='right'))
    targets, universe = chosen(cache)
    revenue = defaultdict(list)
    for y, q in QUARTERS:
        for r in json.loads((cache/f'revenue-{y}q{q}.json').read_text()):
            revenue[r['cik']].append(r)
    mine = defaultdict(list)
    for x in purchases(cache):
        if x['cik'] in universe:
            mine[x['cik']].append(x)
    turbulent, out, dropped = {}, [], Counter()
    for cik, symbol in sorted(universe.items(), key=lambda x: x[1]):
        p, signals = Prices(cache, symbol, sessions), []
        for x in mine[cik]:
            i = after(x['filed'])
            signals.append((i, {'signal_id': x['id'], 'source': 'SEC Form 4', 'symbol': symbol, 'amount': x['amount'], 'publication_date': x['filed'],
                                'transaction_dates': x['dates'], 'reporting_owners': x['owners']}))
        if cik in targets:
            best = {}
            for x in json.loads((cache/f'contract-{symbol}.json').read_text()):
                public = (date.fromisoformat(x['acted'])+timedelta(days=90 if x['defence'] else 30)).isoformat()
                i = after(public)
                if i not in best or x['amount'] > best[i][1]['amount']:
                    best[i] = (public, x)
            for i, (public, x) in best.items():
                if i < len(sessions):
                    known = [r for r in revenue[cik] if r['filed'] <= sessions[i]]
                    facts = {'revenue': {'value': max(known, key=lambda r: (r['period'], r['filed']))['value']}} if known else {}
                    # Live records carry no publication date, so age is measured from the action date.
                    signals.append((i, {'signal_id': x['id'], 'source': 'USAspending', 'symbol': symbol, 'amount': x['amount'], 'event_date': x['acted'], 'observed_at': public,
                                        'fundamentals': {'facts': facts}, 'provenance': {'award_id': x['award']}}))
        signals = [(i, s) for i, s in signals if i < len(sessions)]
        records = []
        for i, s in signals:
            if s['source'] == 'SEC Form 4':
                own = {o['owner_cik'] for o in s['reporting_owners']}
                start = (date.fromisoformat(sessions[i])-timedelta(days=14)).isoformat()
                near = [{o['owner_cik'] for o in t['reporting_owners']} for _, t in signals if t['source'] == 'SEC Form 4' and t is not s and start <= t['publication_date'] < sessions[i]]
                s['source_assessment'] = {'context': {'distinct_other_owners': len(set().union(*[n for n in near if n and not n & own]))}}
            records.append(model.event_record(s, sessions[i]))
        # Same answer as searching every record, without sorting thousands for each event.
        by_public = sorted(records, key=lambda r: r['public'])
        publics = [r['public'] for r in by_public]
        for (i, s), record in zip(signals, records):
            j = i+shift
            if not FIRST <= sessions[i] <= LAST or j >= len(sessions):
                continue
            s['market_context'] = m = context(p, spy, j)
            if not m or not m['median_daily_dollar_volume_20'] >= MIN_DOLLARS:
                dropped['no price history' if not m else 'too thinly traded'] += 1
                continue
            r = outcome(p, spy, j)
            if r is None:
                dropped['no complete outcome'] += 1
                continue
            session = sessions[j]
            if session not in turbulent:
                turbulent[session] = runtime.turbulence({d: closes[d] for d in sessions[max(0, j-272):j+1]}, session)
            values = model.factors(s, sessions[i])
            move = model.reaction(s)
            if 'priced_in' in values:
                values['priced_in'] = model.clip(move['z']/2) if move else None
            oldest = (date.fromisoformat(record['session'])-timedelta(days=relations.WINDOW_DAYS+1)).isoformat()
            found = relations.links(record, by_public[bisect_left(publics, oldest):bisect_right(publics, record['session'])])
            out.append({'symbol': symbol, 'source': s['source'], 'decision_session': session, 'noise_bp': m['annualized_volatility_20']*np.sqrt(HORIZON/252)*1e4,
                        'columns': relations.columns(s['source'], values, model.setting(s, {'turbulent': turbulent[session]}), found), 'excess_return': r})
    return out, dropped


def shared_shock(rows):
    """Common move per decision day, by the method of moments, on the scale of ``relations.SHARED_BP``. None without crowded days."""
    days = defaultdict(list)
    for r in rows:
        days[r['decision_session']].append(r['excess_return']*1e4)
    crowded = [np.array(d) for d in days.values() if len(d) > 2]
    if not crowded:
        return None
    common = sum((d.sum()**2-(d*d).sum())/(len(d)-1) for d in crowded)/sum(len(d) for d in crowded)
    return float(np.sign(common)*np.sqrt(abs(common)*HORIZON))


def averages(rows):
    """Plain average results, as a description. Overlapping events count once and the range treats each 20 sessions as one draw."""
    last, groups, order = {}, defaultdict(list), sorted({r['decision_session'] for r in rows})
    block = {d: i//HORIZON for i, d in enumerate(order)}
    by_case = defaultdict(list)
    for r in rows:
        by_case[r['decision_session'], r['symbol']].append(r)
    for (day, symbol), found in sorted(by_case.items()):
        weight = model.fresh_share(last.get(symbol), day)
        last[symbol] = day
        both = any(k == 'pair:contract+insider' for r in found for k in r['columns']) or len({r['source'] for r in found}) > 1
        groups['both' if both else relations.SHORT[found[0]['source']]].append((weight, found[0]['excess_return'], block[day]))
    out = {}
    for name, g in groups.items():
        w, y, b = (np.array(x, dtype=float) for x in zip(*g))
        mean = float((w*y).sum()/w.sum())
        se = float(np.sqrt(sum((w[b == k]*(y[b == k]-mean)).sum()**2 for k in np.unique(b)))/w.sum())
        out[name] = {'cases': float(w.sum()), 'mean_excess': mean, 'low': mean-1.96*se, 'high': mean+1.96*se}
    return out


def report(name, evidence, rows):
    table = relations.estimates({'precision': evidence['precision'], 'shift': evidence['shift']}, past=False)
    passed = relations.accepted({k: v['e'] for k, v in table.items()})
    s = evidence['scores']
    print(f"\n{name}: {len(rows)} events, {evidence['effective']:.0f} effective, {s['days']} days, {len({r['symbol'] for r in rows})} companies, {Counter(r['source'] for r in rows)}")
    print(f"  shared shock from the data {shared_shock(rows) or float('nan'):.0f} bp against {relations.SHARED_BP:.0f} assumed")
    print(f"  log score against no effect: signals {s['signals']-s['nothing']:+.2f}, with relationships {s['full']-s['nothing']:+.2f}")
    for key, v in sorted(table.items(), key=lambda x: -x[1]['e']):
        n = evidence['seen'].get(key)
        if n:
            print(f"  {'PASS' if key in passed and relations.enough(n) else '    '} {key:38}{v['effect_bp']:8.1f} ± {v['sd_bp']:5.1f} bp  e={v['e']:<10.3g} cases {n['effective']:7.1f} days {n['days']:5} companies {len(n['companies'])}")
    return sorted(k for k in passed if relations.enough(evidence['seen'].get(k))), {k: [round(v['effect_bp'], 2), round(v['sd_bp'], 2)] for k, v in table.items() if k in evidence['seen']}


def build(cache, write):
    # Learn from the priors alone, never on top of an earlier version of this study.
    target, relations.HISTORY_FILE = relations.HISTORY_FILE, cache/'none.json'
    relations.history.cache_clear()
    with ProcessPoolExecutor(2) as pool:
        placebo = pool.submit(cases, cache, PLACEBO)
        rows, dropped = cases(cache)
        fake = placebo.result()[0]
    print('Left out:', dict(dropped))
    evidence = model.learn(model.initial_beliefs(), rows)
    passed, _ = report('Study', evidence, rows)
    _, echo = report('Placebo, 126 sessions later', model.learn(model.initial_beliefs(), fake), fake)
    plain, chance = averages(rows), averages(fake)
    for name in plain:
        print(f"  {name:10}", *(f"{x['mean_excess']:+.2%} ({x['low']:+.2%} to {x['high']:+.2%}, {x['cases']:.0f} cases)" for x in (plain[name], chance[name])))
    if write:
        seen = {k: {**v, 'companies': v['companies'][:40]} for k, v in evidence['seen'].items()}
        target.write_text(json.dumps({'design': evidence['design'], 'built': date.today().isoformat(), 'first': FIRST, 'last': LAST, 'events': evidence['events'], 'effective': evidence['effective'],
                                      'companies': len({r['symbol'] for r in rows}), 'by_source': evidence['by_source'], 'left_out': dict(dropped), 'scores': evidence['scores'], 'passed': passed,
                                      'shared_shock_bp': shared_shock(rows), 'averages': plain, 'placebo_averages': chance, 'placebo': echo, 'seen': seen, 'precision': evidence['precision'], 'shift': evidence['shift']}, separators=(',', ':'), sort_keys=True))
        print('Wrote', target, target.stat().st_size//1024, 'KB')


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    fetch(folder) if sys.argv[2] == 'fetch' else build(folder, '--write' in sys.argv)
