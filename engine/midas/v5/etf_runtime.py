"""Daily close transition for the v5 ETF shadow portfolios.

Isolated from the v2 fund families: separate lease, separate keys, separate
ledgers. A failure here cannot delay or change an existing fund.
"""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import logging
import numpy as np
from . import engine, ledger as book, research_log
from .feed import publish

NY = ZoneInfo('America/New_York')
STATE = 'v5:etf:state'
JOURNAL = 'v5:etf:session:'
DECISION = 'v5:etf:decision:'
REPORT = 'v5:etf:report'
MARKET = 'v5:market:'
CHART_SESSIONS = 520
REPORT_DAYS = 7
PORTFOLIOS = {
    'adaptive-etf-v5': {'label': 'Adaptive', 'role': 'challenger',
                        'policy': 'Risk-balanced base, cut only where timing rules have earned trust.'},
    'risk-balanced-v5': {'label': 'Risk balanced', 'role': 'control',
                         'policy': 'The same base weights with no timing at all. The adaptive book must beat this.'},
    'equal-hold-v5': {'label': 'Equal-weight hold', 'role': 'benchmark',
                      'policy': 'One fifth in each ETF at the first open, then never traded.'},
}
log = logging.getLogger(__name__)


def initial():
    return {'version': engine.VERSION, 'model_id': engine.config_id(), 'last_session': None,
            'created_at': None, 'ledgers': {k: book.empty(k) for k in PORTFOLIOS}, 'regimes': {}, 'gaps': []}


def bar_maps(data):
    return {s: {r['t'][:10]: {'open': float(r['o']), 'close': float(r['c'])} for r in rows} for s, rows in data.items()}


def next_open_deadline(calendar, session, now):
    """True while the first open after `session` has not happened yet."""
    local = now.astimezone(NY)
    for row in sorted(calendar, key=lambda r: r['date']):
        if row['date'] <= session:
            continue
        hour, minute = map(int, row['open'][:5].split(':'))
        opening = datetime.fromisoformat(row['date']).replace(hour=hour, minute=minute, tzinfo=NY)
        return local < opening
    # No later exchange session is listed yet, so the next open is still ahead.
    return local.date().isoformat() >= session


def lease(key, now):
    """Three attempts an hour, so a long outage cannot use up the night. Saved sessions never rerun."""
    return f'{key}:{now.astimezone(NY):%d%H}'


def last_session(store, key):
    """The last close saved under a key, without loading the state. Most ticks have nothing new to do."""
    return (store.state_fields(key, 'last_session') or {}).get('last_session')


def clean(x, digits=6):
    if isinstance(x, dict):
        return {k: clean(v, digits) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v, digits) for v in x]
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return round(float(x), digits) if np.isfinite(x) else None
    return x


def market_view(result, data, symbol, sessions=CHART_SESSIONS):
    """Columnar chart payload: observed bars plus exactly what the engine computed."""
    a = result['symbols'].index(symbol)
    n = min(sessions, len(result['dates'])-engine.WARMUP)
    cut = slice(-n, None)
    px, ind = result['prices'], result['indicators']
    volume = {r['t'][:10]: r.get('v') for r in data[symbol]}
    column = lambda x: clean(list(x[a, cut]), 4)
    return {'symbol': symbol, 'asof': result['dates'][-1], 'model_id': engine.config_id(result['config']),
            'adjustment': 'Prices are adjusted for dividends and splits, so older levels differ from quotes at the time.',
            'dates': result['dates'][cut], 'open': column(px['open']), 'high': column(px['high']), 'low': column(px['low']),
            'close': column(px['close']), 'volume': [volume.get(d) for d in result['dates'][cut]],
            'indicators': {k: column(ind[k]) for k in ('sma_fast', 'sma_slow', 'sma_pullback', 'channel_high', 'channel_low', 'volatility', 'pullback_z')},
            'sleeves': {k: clean(list(result['positions'][i, a, cut]), 3) for i, k in enumerate(engine.SLEEVES)},
            'regimes': {k: clean(list(result['regimes'][i, a, cut]), 3) for i, k in enumerate(engine.REGIMES)},
            'model_weight': clean(list(result['target'][a, cut]), 4), 'base_weight': clean(list(result['static'][a, cut]), 4)}


def main_fund_view(store, symbol, dates, close, sessions, after=21):
    """The main ETF fund's own saved decision, with the prices that followed each market it matched.

    Read-only. It explains analog-v1 and changes nothing about it. Paths use this
    chart's prices; a match older than those prices is listed without a path.
    """
    from ..matching import RULES
    report = store.get_state('analog-latest:'+symbol) or {}
    latest = report.get('latest') or {}
    if not latest.get('date') or latest['date'] not in dates:
        return None
    where = {d: i for i, d in enumerate(dates)}
    matches = []
    for m in latest.get('matches', []):
        i = where.get(m['date'])
        end = where.get(m.get('label_end'))
        path = [close[j]/close[i]-1 for j in range(i, i+after+1)] if i is not None and i+after < len(dates) and dates[i+after] <= latest['date'] else None
        matches.append({'date': m['date'], 'distance': m.get('distance'), 'path': path,
                        'five_day': close[end]/close[i+1]-1 if i is not None and end is not None else None})
    n, series = min(sessions, len(dates)), {}
    rule = next((r for r in RULES if r.family == latest.get('selected_rule')), None)
    def average(k):
        total = np.cumsum(np.r_[0., close])
        return [None if i+1 < k else (total[i+1]-total[i+1-k])/k for i in range(len(close)-n, len(close))]
    def high(k):
        return [None if i < k else max(close[i-k:i]) for i in range(len(close)-n, len(close))]
    if rule:
        kind = rule.family
        if kind in ('trend', 'reversion'):
            series = {f'{rule.fast}-day average': average(rule.fast), f'{rule.slow}-day average': average(rule.slow)}
        elif kind == 'breakout':
            series = {f'Highest close in {rule.fast} days': high(rule.fast), f'{rule.slow}-day average': average(rule.slow)}
        elif kind == 'volatility':
            series = {f'Highest close in {rule.fast} days': high(rule.fast)}
        elif kind == 'momentum':
            back = lambda k: [None if i < k else close[i-k] for i in range(len(close)-n, len(close))]
            series = {f'Price {rule.fast} days earlier': back(rule.fast), f'Price {rule.slow-1} days earlier': back(rule.slow-1)}
    tested = {k: (report.get(k) or {}).get('total_return') for k in ('historical', 'buy_hold')}
    return clean({'session': latest['date'], 'signal': latest.get('signal'), 'rule': latest.get('selected_rule'), 'reason': latest.get('reason'),
                  'condition': latest.get('rule_condition'), 'scores': latest.get('scores', []), 'matches': matches, 'wanted_matches': 12, 'score_sessions': 5,
                  'series': series, 'tested': {**tested, 'since': report.get('holdout_start')}, 'model_id': latest.get('model_id')}, 5)


def build_report(result, now):
    trials = research_log.total_trials()
    walk, series = engine.evaluate(result, trials=trials)
    trust = result['trust_path']
    idx = list(range(engine.WARMUP+252, trust.shape[1], max(1, trust.shape[1]//160)))
    if idx[-1] != trust.shape[1]-1:
        idx.append(trust.shape[1]-1)
    mean, variance = result['detail']['posterior']['regime']
    root = np.sqrt(engine.YEAR)
    belief = {s: {g: {'saved_sharpe': float(mean[k, r]*root), 'uncertainty': float(np.sqrt(variance[k, r])*root),
                      'days_aside': float(result['detail']['exposure'][k, r].sum())} for r, g in enumerate(engine.REGIMES)}
              for k, s in enumerate(engine.SLEEVES)}
    return clean({'model_id': engine.config_id(result['config']), 'generated_at': now.isoformat(), 'asof': result['dates'][-1],
                  'walk_forward': walk, 'sleeves': engine.sleeve_table(result), 'transitions': engine.transitions(result),
                  'analogues': {s: engine.analogues(result, s) for s in result['symbols']},
                  'belief': belief, 'trust_path': {'dates': [result['dates'][i] for i in idx],
                                                   **{s: [float(trust[k, i]) for i in idx] for k, s in enumerate(engine.SLEEVES)}},
                  'trials': trials, 'config': result['config'],
                  'warning': 'Historical simulation on data the designer had access to. It is not forward evidence.'})


def reasons(decision, name):
    out = {}
    for row in decision['assets']:
        if name == 'adaptive-etf-v5':
            aside = [s['sleeve'] for s in row['sleeves'] if s['trust'] > .05 and s['position'] < 1]
            text = (f"Base weight {row['base_weight']:.0%}, cut to {row['target_weight']:.0%} because trusted rules stand aside: "
                    + ', '.join(engine.SLEEVE_INFO[a]['label'].lower() for a in aside) if aside and row['conviction'] < .995
                    else f"Risk-balanced weight {row['base_weight']:.0%}. No timing rule has earned the right to reduce it here.")
        else:
            text = f"Risk-balanced weight {row['base_weight']:.0%} from {row['volatility']:.0%} annualised volatility."
        out[row['symbol']] = {'title': text, 'decision_session': decision['session'], 'regime': row['regime'],
                              'model_id': decision['model_id']}
    return out


def step(state, data, now, calendar):
    """Pure transition: returns (new_state, journal, result, decision)."""
    result = engine.run(data)
    session = result['dates'][-1]
    decision = clean(engine.explain(result))
    decision['recorded_at'] = now.isoformat()
    prospective = next_open_deadline(calendar, session, now)
    decision['prospective'] = prospective
    stamp = now.isoformat()
    bars = bar_maps(data)
    previous = state['last_session']
    out = {**state, 'ledgers': {}, 'gaps': list(state['gaps'])}
    skipped = [] if not previous else [d for d in result['dates'] if previous < d < session]
    if skipped:
        out['gaps'].append({'from': skipped[0], 'to': skipped[-1], 'sessions': len(skipped), 'noted_at': stamp,
                            'effect': 'Holdings kept earning observed returns. No decisions were invented for these sessions.'})
    out['gaps'] = out['gaps'][-50:]
    plans = {}
    for name, old in state['ledgers'].items():
        fresh = book.advance(old, result['dates'], bars, stamp)
        if prospective:
            if name == 'equal-hold-v5':
                if not fresh['holdings'] and not fresh['pending']:
                    share = .999/len(result['symbols'])
                    plans[name] = book.plan(fresh, session, {s: share for s in result['symbols']}, stamp,
                                            {s: {'title': 'Passive benchmark entry'} for s in result['symbols']})
            else:
                key = 'target_weight' if name == 'adaptive-etf-v5' else 'base_weight'
                targets = {r['symbol']: r[key] for r in decision['assets']}
                plans[name] = book.plan(fresh, session, targets, stamp, reasons(decision, name),
                                        engine.CONFIG['no_trade_band'])
        out['ledgers'][name] = fresh
    out.update(last_session=session, updated_at=stamp, created_at=state['created_at'] or stamp,
               regimes={r['symbol']: r['regime'] for r in decision['assets']}, model_id=decision['model_id'],
               trails={s: clean(list(result['prices']['close'][a, -90:]), 2) for a, s in enumerate(result['symbols'])})
    journal = {'session': session, 'recorded_at': stamp, 'model_id': decision['model_id'], 'prospective': prospective,
               'decision': decision, 'plans': plans, 'skipped_sessions': skipped,
               'ledgers': {k: {'equity': v['equity'], 'cash': v['cash'], 'weights': book.weights(v),
                               'fills': [f for f in v['fills'] if previous and f['session'] > previous], 'unpriced': v['unpriced']}
                           for k, v in out['ledgers'].items()}}
    return out, journal, result, decision


def changes(before, after, journal):
    """Plain-language events worth reading, derived from recorded state only."""
    rows = []
    for symbol, regime in after['regimes'].items():
        old = before['regimes'].get(symbol)
        if old and old != regime:
            rows.append({'kind': 'regime', 'symbol': symbol, 'title': f"{symbol} moved from {engine.REGIME_INFO[old]['label'].lower()} to {engine.REGIME_INFO[regime]['label'].lower()}"})
    for fill in journal['ledgers']['adaptive-etf-v5']['fills']:
        rows.append({'kind': 'fill', 'symbol': fill['symbol'], 'title': f"Adaptive book {'bought' if fill['side'] == 'buy' else 'sold'} ${fill['dollars']:,.0f} of {fill['symbol']}",
                     'detail': (fill['reason'] or {}).get('title'), 'ref': fill['id']})
    if journal['skipped_sessions']:
        rows.append({'kind': 'gap', 'title': f"Recovered after {len(journal['skipped_sessions'])} missed close(s)",
                     'detail': 'Values were caught up from observed prices. No missed decision was backfilled.'})
    return rows


def run_step(store, broker, calendar, now=None, history=None):
    now = now or datetime.now(timezone.utc)
    from ..market_freshness import completed_session
    expected = completed_session(calendar, now)
    if not expected:
        return {'status': 'calendar_unavailable'}
    if (last_session(store, STATE) or '') >= expected:
        return {'status': 'already_saved'}
    state = store.get_state(STATE)
    if state is None:
        store.state_once(STATE, initial())
        state = store.get_state(STATE)
    if state['last_session'] and state['last_session'] >= expected:
        return {'status': 'already_saved'}
    key = lease('v5:etf:'+expected, now)
    if not store.claim_job(key):
        return {'status': 'already_running_or_complete'}
    try:
        if history is None:
            from ..history import daily_history
            history = daily_history(broker, store, engine.UNIVERSE, now, required_session=expected)
        fresh, journal, result, decision = step(state, history, now, calendar)
        if fresh['last_session'] != expected:
            raise ValueError('common price history does not reach the expected session')
        if not store.commit_v5(STATE, state['last_session'], fresh, JOURNAL+expected, journal):
            store.complete_job(key, 'completed', {'status': 'already_saved'})
            return {'status': 'already_saved'}
        for symbol in result['symbols']:
            view = market_view(result, history, symbol)
            closes = [float(v) for v in result['prices']['close'][result['symbols'].index(symbol)]]
            store.set_state(MARKET+symbol, {**view, 'main': main_fund_view(store, symbol, list(result['dates']), closes, len(view['dates']))})
        publish(store, expected, now, changes(state, fresh, journal))
        old = store.get_state(REPORT) or {}
        stale = old.get('model_id') != decision['model_id'] or not old.get('generated_at') or (
            now-datetime.fromisoformat(old['generated_at'])) > timedelta(days=REPORT_DAYS)
        if stale:
            store.set_state(REPORT, build_report(result, now))
        outcome = {'status': 'completed', 'session': expected, 'prospective': journal['prospective'],
                   'invested': decision['invested'], 'report_refreshed': stale}
        store.complete_job(key, 'completed', outcome)
        return outcome
    except Exception as exc:
        store.complete_job(key, 'failed', {'error_type': type(exc).__name__, 'error': str(exc)[:200]})
        log.exception('v5 etf step failed')
        return {'status': 'failed', 'error_type': type(exc).__name__}
