"""Build an isolated, clearly marked SYNTHETIC database for interface work.

Prices and events are invented. The engines, ledgers, theses, learning and API
that process them are the real ones, driven one session at a time exactly as the
scheduler drives them. The dashboard shows a permanent banner for this data.
Refuses production, credentials and existing files.
"""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import os
import numpy as np
from midas.storage import Storage
from midas import early_contracts, experimental_funds as funds, matching, simulation as sim
from midas.v5 import adaptive, etf_runtime, funds as main_funds, ownership, sessions, thesis_runtime, thesis, intraday, feed

UTC = timezone.utc
ETFS = ('SPY', 'QQQ', 'IWM', 'TLT', 'GLD')
MORE = {'EFA': (.85, .005, 80), 'EEM': (.9, .008, 44), 'XLK': (1.2, .005, 190), 'XLE': (.8, .011, 88), 'XLF': (1.05, .006, 42)}
COMPANIES = ('LMT', 'RTX', 'PLTR', 'CACI', 'KBR', 'OSK', 'HII', 'TXT', 'J', 'BAH')
SESSIONS, LIVE = 1150, int(os.getenv('MIDAS_DEMO_SESSIONS', '75'))
# The main funds change strategy partway, so the demo shows an old record, a handover and a new one.
ADAPTIVE = int(os.getenv('MIDAS_DEMO_ADAPTIVE', '60'))
HANDOVER = SESSIONS-int(os.getenv('MIDAS_DEMO_HANDOVER', '30'))


def calendar_days(n, end):
    out, d = [], end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= timedelta(days=1)
    return out[::-1]


def bars(days, r, start, rng, spread=.006):
    close = start*np.exp(np.cumsum(r))
    opening = np.r_[start, close[:-1]]*np.exp(rng.normal(0, .0025, len(r)))
    top = np.maximum(opening, close)*(1+np.abs(rng.normal(0, spread, len(r))))
    low = np.minimum(opening, close)*(1-np.abs(rng.normal(0, spread, len(r))))
    return [{'t': d+'T05:00:00Z', 'o': float(o), 'h': float(h), 'l': float(l), 'c': float(c), 'v': float(v)}
            for d, o, h, l, c, v in zip(days, opening, top, low, close, rng.lognormal(17, .3, len(r)))]


class Tape:
    def __init__(self, days, rng):
        n = len(days)
        vol = np.full(n, .008)
        drift = np.full(n, .0006)
        for a, b, m, s in ((250, 370, -.0016, .016), (560, 610, -.002, .014), (n-55, n-22, -.0014, .013)):
            drift[a:b], vol[a:b] = m, s
        market = drift+rng.standard_t(6, n)*vol*.8
        self.days, self.rows, self.market = days, {}, market
        for s, beta, own, start in (('SPY', 1, .001, 410), ('QQQ', 1.25, .004, 330), ('IWM', 1.1, .005, 190), ('TLT', -.15, .007, 118), ('GLD', .05, .008, 172)):
            self.rows[s] = bars(days, beta*market+rng.normal(.0001, own, n), start, rng)
        # Their own dice, so the older parts of this demo do not change.
        extra = np.random.default_rng(51)
        for s, (beta, own, start) in MORE.items():
            self.rows[s] = bars(days, beta*market+extra.normal(.0001, own, n), start, extra)
        for s in COMPANIES:
            self.rows[s] = bars(days, .9*market+rng.normal(.0002, .013, n), float(rng.uniform(60, 420)), rng, .009)

    def cut(self, symbols, i):
        return {s: self.rows[s][:i+1] for s in symbols}

    def daily_bars(self, symbols, start=None, now=None, feed=None):
        limit = now.date().isoformat()
        return {s: [b for b in self.rows[s] if start[:10] <= b['t'][:10] <= limit] for s in symbols}


def event(tape, rng, i, k):
    s = COMPANIES[int(rng.integers(len(COMPANIES)))]
    source = ('SEC Form 4', 'SEC Form 4', 'USAspending', 'SEC 8-K', 'Congressional disclosures')[int(rng.integers(5))]
    day = tape.days[i]
    c = [b['c'] for b in tape.rows[s][i-20:i+1]]
    spy = [b['c'] for b in tape.rows['SPY'][i-20:i+1]]
    vol = float(np.std(np.diff(np.log(c)))*np.sqrt(252))
    out = {'signal_id': f'demo-{day}-{k}', 'symbol': s, 'source': source, 'title': f'Synthetic {source} record', 'observed_at': day+'T20:00:00+00:00',
           'publication_date': day, 'research_only': source in ('SEC 8-K', 'Congressional disclosures'),
           'market_context': {'asof': day, 'relative_five_session_move': float(c[-1]/c[-6]-spy[-1]/spy[-6]), 'annualized_volatility_20': vol, 'liquidity_proxy_passed': True, 'sessions': 20,
                              'median_dollar_volume': float(rng.uniform(4e7, 9e8))},
           'source_assessment': {'version': 'alternative-alpha-v2', 'context': {'distinct_other_owners': int(rng.integers(0, 4))}}}
    if source == 'SEC Form 4':
        out.update(amount=float(np.exp(rng.uniform(np.log(4e4), np.log(6e6)))), transaction_dates=[tape.days[i-int(rng.integers(1, 5))]],
                   reporting_owners=[{'owner_cik': str(100+int(rng.integers(5))), 'officer': bool(rng.random() < .6), 'officer_title': 'Chief Financial Officer' if rng.random() < .4 else 'EVP', 'director': True}])
    elif source == 'USAspending':
        out.update(amount=float(np.exp(rng.uniform(np.log(5e6), np.log(9e8)))), event_date=tape.days[i-int(rng.integers(1, 12))], publication_date=None,
                   fundamentals={'facts': {'revenue': {'value': float(rng.uniform(4e9, 4e10)), 'filed': tape.days[i-60]}}})
    elif source == 'SEC 8-K':
        out['items'] = [('8.01', '5.02', '1.01', '2.02')[int(rng.integers(4))]] if rng.random() < .93 else ['4.02']
    else:
        out.update(amount=15001., transaction_dates=[tape.days[i-20]])
    return out


def matching_decisions(store, tape, models, i, now):
    """The real similar-markets model, fitted once on the first part of the invented prices."""
    out = {}
    for s in ETFS:
        rows = tape.rows[s][:i+1]
        p, dates = matching.prices_and_dates(rows)
        if s not in models:
            models[s] = matching.fit(rows)
        d = matching.choose(models[s], p, dates, i)
        d['rule_condition'] = matching.rule_condition(d['selected_rule'], p)
        if i == SESSIONS-1:
            report = matching.evaluate(rows, simulations=200, model=models[s])
            report['latest'] = d
        else:
            report = {'model_id': models[s]['id'], 'latest': d}
        store.set_state('analog-latest:'+s, report)
        out[s] = d
    return out


def main_fund_buys(state, signals, day):
    """The main fund's own published policy: 5% a position, ten at most, out after 28 days."""
    fund = state['primary']
    for s, p in fund['positions'].items():
        if (date.fromisoformat(day)-date.fromisoformat(p['entry_session'])).days >= 28:
            fund['pending'][s] = {'side': 'sell', 'session': day, 'reason': {'title': 'Sold after the 28-day holding period', 'source': 'Fund policy'}}
    for e in signals:
        big = e['source'] == 'SEC Form 4' and e['amount'] > 8e5 or e['source'] == 'USAspending' and e['amount'] > 2e8
        if big and e['symbol'] not in fund['positions'] and e['symbol'] not in fund['pending'] and len(fund['positions']) < 10:
            fund['pending'][e['symbol']] = {'side': 'buy', 'session': day, 'budget': min(funds.CAPITAL, fund['equity'])*.05,
                                            'reason': {**e, 'id': e['signal_id'], 'assessment': {'score': 70, 'decision': 'buy'}}}


def main():
    path = Path(os.environ.get('MIDAS_SQLITE_PATH', '')).resolve()
    if os.environ.get('MIDAS_ENV') != 'development' or os.getenv('TIDB_HOST') or not path.name.startswith('v5-demo-') or path.exists():
        raise RuntimeError('Require a new isolated v5-demo-*.db file and the development environment')
    if any(os.getenv(k) for k in ('APCA_API_KEY_ID', 'APCA_API_SECRET_KEY')):
        raise RuntimeError('No broker credentials allowed')
    rng = np.random.default_rng(114)
    store = Storage()
    days = calendar_days(SESSIONS, date(2026, 12, 18))
    tape = Tape(days, rng)
    store.set_state('v5:fixture', {'synthetic': True, 'note': 'Synthetic prices and events for interface testing. Not market evidence.'})
    funds.initialize(store)
    states = {f: funds.initialize_family(store, f) for f in funds.FAMILY_KEYS}
    waiting, models = [], {}
    owners, nights = np.random.default_rng(29), np.random.default_rng(31)
    for i in range(SESSIONS-LIVE, SESSIONS):
        day, previous = days[i], days[i-1]
        now = datetime.fromisoformat(day).replace(hour=22, tzinfo=UTC)
        calendar = [{'date': d, 'open': '09:30', 'close': '16:00'} for d in days[i-9:i+1]]
        signals = [event(tape, rng, i, k) for k in range(int(rng.integers(0, 4)))]
        resolved = []
        for e, j in waiting:
            for h in (1, 5, 10, 20, 60):
                if i-j == h:
                    a, b = tape.rows[e['symbol']], tape.rows['SPY']
                    resolved.append({'event_id': e['signal_id'], 'horizon': h, 'source': e['source'], 'symbol': e['symbol'], 'decision_session': days[j],
                                     'excess_return': a[i]['c']/a[j+1]['o']-b[i]['c']/b[j+1]['o']})
        waiting += [(e, i) for e in signals]
        matched = matching_decisions(store, tape, models, i, now)
        for family, state in states.items():
            expected = state['last_session']
            marks = {s: {'open': tape.rows[s][i]['o'], 'close': tape.rows[s][i]['c']} for s in (*ETFS, *COMPANIES)}
            for ledger in (state['primary'], *state['shadows'].values()):
                sim.advance(ledger, day, marks, now, previous)
            sim.advance_benchmark(state['benchmark'], family, day, marks, now, previous)
            if family == 'quant':
                for s, d in matched.items():
                    held = s in state['primary']['positions']
                    if held != bool(d['signal']):
                        evidence = matching.explain_decision(d)
                        sim.plan_binary(state['primary'], s, day, {'title': f"{s}: {'buy' if d['signal'] else 'cash'} | "+evidence['summary'], 'source': 'MiDAS quantitative research', 'math_evidence': evidence}, d['signal'])
            else:
                main_fund_buys(state, signals, day)
            state.update(last_session=day, updated_at=now.isoformat())
            state['signals'] = [{**e, 'decisions': {'alternative-primary': 'score_or_evidence_gate'}} for e in signals] if family == 'alternative' else []
            state['comparisons'] = {k: sim.compare(v, state['benchmark']) for k, v in {state['primary']['strategy_id']: state['primary'], **state['shadows']}.items()}
            if family == 'alternative':
                state['sources'] = {k: {'status': v, 'count': n, 'checked_at': now.isoformat()} for k, v, n in (('SEC Form 4', 'ok', 3), ('USAspending', 'partial', 1), ('SEC 8-K', 'ok', 5), ('Congressional disclosures', 'unavailable', 0))}
            assert store.commit_fund_session(family, expected, state, {'family': family, 'session': day, 'signals': state['signals'], 'forward_evidence_delta': {'resolved': resolved} if family == 'alternative' else {}, 'ledgers': {'alternative-primary': {k: state['primary'][k] for k in ('positions', 'pending')}} if family == 'alternative' else {}})
        # The weekly report is only useful once, at the end; skip rebuilding it for each old session.
        if i < SESSIONS-1:
            store.set_state(etf_runtime.REPORT, {'model_id': etf_runtime.engine.config_id(), 'generated_at': now.isoformat()})
        else:
            store.set_state(etf_runtime.REPORT, {})
        found = []
        if owners.random() < .3:
            s, stake = COMPANIES[int(owners.integers(len(COMPANIES)))], round(float(owners.uniform(5.1, 14)), 1)
            found = [{'signal_id': f'13d:demo-{previous}', 'symbol': s, 'source': ownership.SOURCE, 'title': f'New owner of {s} above 5%', 'stake_percent': stake,
                      'owners': ['Synthetic Capital LP'], 'excerpt': 'Synthetic text. The owner may speak with the board about strategy and capital allocation.',
                      'transaction_dates': [days[i-4]], 'publication_date': previous, 'observed_at': day+'T14:30:00+00:00', 'research_only': True}]
        store.state_once(ownership.DAY+previous, {'day': previous, 'version': ownership.VERSION, 'recorded_at': now.isoformat(), 'initial_filings': 4+len(found),
                                                 'amendments_not_read': 9, 'listed_filings': len(found), 'events': found, 'skipped': {}})
        store.set_state(ownership.STATE, {'status': 'ok', 'checked_at': now.isoformat(), 'day': previous, 'finished': True})
        for name, result in (('etf', etf_runtime.run_step(store, tape, calendar, now, tape.cut(ETFS, i))), ('thesis', thesis_runtime.run_step(store, tape, calendar, now))):
            if result['status'] != 'completed':
                raise RuntimeError(f'{name} {day}: {result}')
        # The new fund starts partway too. The demo clock says the open is still ahead.
        if i >= SESSIONS-ADAPTIVE:
            result = adaptive.run_step(store, tape, calendar, now, data=tape.cut(adaptive.q.UNIVERSE, i))
            if result['status'] != 'completed':
                raise RuntimeError(f'adaptive {day}: {result}')
        if i < HANDOVER:
            continue
        for run in (main_funds.run_quant, main_funds.run_alternative):
            result = run(store, tape, calendar, now)
            if result['status'] != 'completed':
                raise RuntimeError(f'{run.__name__} {day}: {result}')
        # The last evening's news is judged too, so the demo has orders waiting for an open that never comes.
        tomorrow = days[i+1] if i+1 < SESSIONS else (date.fromisoformat(day)+timedelta(days=3)).isoformat()
        morning = datetime.fromisoformat(tomorrow).replace(hour=14, tzinfo=UTC)
        news = [{**event(tape, nights, i, 100+k), 'observed_at': (morning-timedelta(hours=1)).isoformat()} for k in range(int(nights.integers(1, 5)))]
        store.set_state(funds.OVERNIGHT, {'session': day, 'today': tomorrow, 'recorded_at': morning.isoformat(), 'signals': news})
        result = main_funds.run_preopen(store, tape, [*calendar, {'date': tomorrow, 'open': '09:30', 'close': '16:00'}], morning)
        if result['status'] != 'completed':
            raise RuntimeError(f'overnight {day}: {result}')
    book = intraday.initial()
    for d in days[-30:]:
        for s in intraday.SYMBOLS:
            if rng.random() < .35:
                r = float(rng.normal(.0002, .004))
                book['positions'][s] = {'shares': book['equity']*.5/100, 'entry': 100., 'session': d, 'minute': 620, 'cost': 1.}
                book['cash'] -= book['equity']*.5
                intraday.execute(book, s, 'sell', 100*(1+r), d, 960, 'Flat at the close')
        book['equity'] = book['cash']
        book['history'].append({'session': d, 'equity': book['equity']})
        book['session'] = d
    store.set_state(intraday.STATE, book)
    # The real exchange calendar after the last invented day, with a short day, a holiday and a weekend in it.
    ahead = [d for d in calendar_days(24, date(2027, 1, 8)) if d not in ('2026-12-25', '2027-01-01')]
    at = now.isoformat()
    store.set_state(early_contracts.KEY, {'observations': [], 'sources': {
        early_contracts.DOD: {'status': 'unavailable', 'http_status': 403, 'checked_at': at, 'count': 0, 'latest_list': days[-1], 'note': '10 official article links, 0 parsed. Article failure: access forbidden (HTTP 403).'},
        early_contracts.SAM: {'status': 'unavailable', 'checked_at': at, 'count': 0, 'note': 'Source unavailable: server response timed out.'},
        early_contracts.SAM_FILE: {'status': 'partial', 'checked_at': at, 'last_success_at': at, 'count': 2, 'newest_notice': days[-1], 'note': '436 award notices, 2 exact issuer matches.'},
        **{early_contracts.IR+' '+s: {'status': 'partial', 'checked_at': at, 'last_success_at': at, 'count': 0} for s in early_contracts.IR_FEEDS}}})
    store.set_state(sessions.KEY, {'checked': days[-1], 'saved_at': now.isoformat(), 'rows': [{'date': d, 'open': '09:30', 'close': '13:00' if d == '2026-12-24' else '16:00'} for d in ahead]})
    store.set_state('scheduler_heartbeat', {'started_at': datetime.now(UTC).isoformat(), 'finished_at': datetime.now(UTC).isoformat()})
    print('Synthetic v5 demo database created at', path)


if __name__ == '__main__':
    main()
