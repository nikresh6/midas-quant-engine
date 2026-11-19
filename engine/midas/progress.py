"""Read-only research progress telemetry, separate from trading qualification.

Registered ideas are not successful backtests. Historical score changes are
reporting-only, and prospective shadow observations are not broker fills.
"""
from datetime import date, timedelta
from .research import DAILY_IDEA_OVERRIDES

SNAPSHOT_PREFIX = 'dashboard:quality-snapshot:v1:'


def save_quality_snapshot(store, day):
    """Persist one immutable historical score comparison point after close."""
    scores = {}
    for key, quality in store.quality_summaries().items():
        score = quality.get('score') if isinstance(quality, dict) else None
        if type(score) in (int, float):
            scores[key] = round(float(score), 1)
    if not scores:
        return False
    return store.state_once(SNAPSHOT_PREFIX + day.isoformat(),
                            {'date': day.isoformat(),
                             'scope': 'historical_reporting_only',
                             'scores': scores})


def research_progress(store, rows, today):
    """Compare reviewed registrations, actual saved evaluations and forward."""
    today = date.fromisoformat(today) if isinstance(today, str) else today
    ideas = sorted(
        ((date.fromisoformat(day), family, title, params)
         for day, (family, title, params) in DAILY_IDEA_OVERRIDES.items()
         if date.fromisoformat(day) <= today),
        key=lambda item: item[0], reverse=True)
    by_id = {(r['symbol'], r['family'], r['fast'], r['slow']): r for r in rows}
    latest_ideas = []
    for day, family, title, params in ideas[:7]:
        evaluated, traded = set(), set()
        for symbol in ('SPY', 'QQQ', 'IWM', 'TLT', 'GLD'):
            for fast, slow in params:
                row = by_id.get((symbol, family, fast, slow)) or {}
                daily = row.get('evaluations', {}).get('daily')
                if daily:
                    evaluated.add(symbol)
                    trial = daily.get('trial') or {}
                    if (trial.get('holdout_entries') or 0) > 0:
                        traded.add(symbol)
        latest_ideas.append({
            'date': day.isoformat(), 'family': family, 'title': title,
            'registered_variants': len(params),
            'funds_with_daily_evidence': len(evaluated),
            'funds_with_holdout_trades': len(traded),
            'research_only': True,
        })

    decisions = []
    for offset in range(7):
        day = today - timedelta(days=offset)
        saved = store.get_state(f'adaptive:decision:{day.isoformat()}:v1')
        if isinstance(saved, dict):
            decisions.append(saved)

    previous = None
    for offset in range(1, 11):
        day = today - timedelta(days=offset)
        saved = store.get_state(SNAPSHOT_PREFIX + day.isoformat())
        if isinstance(saved, dict) and isinstance(saved.get('scores'), dict):
            previous = saved
            break

    leaders = []
    for symbol in ('SPY', 'QQQ', 'IWM', 'TLT', 'GLD'):
        candidates = [r for r in rows
                      if r['symbol'] == symbol
                      and isinstance((r.get('research_quality') or {}).get('score'), (int, float))
                      and (r.get('research_quality') or {}).get('status') != 'Retired']
        if not candidates:
            continue
        leader = sorted(candidates,
                        key=lambda r: (-r['research_quality']['score'], r['key']))[0]
        score = float(leader['research_quality']['score'])
        prior = (previous or {}).get('scores', {}).get(leader['key'])
        forward = leader.get('forward') or {}
        leaders.append({
            'symbol': symbol, 'strategy_key': leader['key'],
            'historical_score': score,
            'score_delta': round(score - prior, 1) if type(prior) in (int, float) else None,
            'forward_sessions': int(forward.get('observations') or 0),
            'forward_required': 60,
            'forward_return': forward.get('return') if forward.get('observations') else None,
            'forward_excess_etf': forward.get('excess_total_return') if forward.get('observations') else None,
        })
    return {
        'window': 'calendar_days',
        'registered_ideas_7d': sum(today - timedelta(days=6) <= d for d, *_ in ideas),
        'registered_ideas_30d': sum(today - timedelta(days=29) <= d for d, *_ in ideas),
        'latest_ideas': latest_ideas,
        'adaptive_7d': {
            'recorded_days': len(decisions),
            'proposals_screened': sum(int(x.get('proposals_screened') or 0) for x in decisions),
            'challengers_accepted': sum(x.get('accepted') is not None for x in decisions),
        },
        'historical_score_comparison_day': (previous or {}).get('date'),
        'leaders': leaders,
        'notes': ('Code registrations do not imply profitable results. Historical '
                  'score changes are retrospective and forward sessions refer '
                  'to real observed shadow outcomes, not broker fills.'),
    }
