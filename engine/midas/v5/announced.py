"""Pentagon contract announcements, judged as the contracts they are.

The Defense Department announces large awards the day it makes them, but the full
spending data shows them 90 days later. The engine already collects the official
announcements. This turns each new one into an ordinary contract event whose
only difference is that it is not late.

The announced value is often a ceiling over many years. Only money the notice
says is obligated now is compared with the company's revenue. Without that
figure the size stays unknown, so the event is learned from but never bought.
"""
from datetime import date, datetime, timedelta
import logging

SOURCE = 'USAspending'
PREFIX = 'announced:'
FRESH_DAYS = 5
MAX_SEEN = 400
log = logging.getLogger(__name__)


def mine(identity):
    return str(identity).startswith(PREFIX)


def event(row):
    return {'signal_id': PREFIX+row['id'], 'id': PREFIX+row['id'], 'symbol': row['symbol'], 'source': SOURCE, 'announced': True, 'issuer_cik': row.get('issuer_cik'),
            'title': row['title'], 'url': row['url'], 'amount': row.get('incremental_obligation'), 'amount_kind': 'announced_obligation', 'announced_value': row.get('amount'),
            'event_date': None, 'publication_date': row['publication_date'], 'publication_precision': row.get('publication_precision'), 'observed_at': row['observed_at'],
            'provenance': row.get('provenance'), 'caveat': 'The announced value can cover many years. Only the money obligated now is compared with revenue.'}


def unread(store, seen, session, now):
    """New, unrevised announcements that were public by this close or later the same evening."""
    from ..early_contracts import DOD, KEY
    seen, first = set(seen), (date.fromisoformat(session)-timedelta(days=FRESH_DAYS)).isoformat()
    out = []
    for r in (store.get_state(KEY) or {}).get('observations') or []:
        try:
            if r['source'] != DOD or r.get('revision_detected') or PREFIX+r['id'] in seen or not first <= r['publication_date'] <= session:
                continue
            if datetime.fromisoformat(r['observed_at']) <= now:
                out.append(event(r))
        except (KeyError, TypeError, ValueError):
            log.warning('v5 announcement skipped: unreadable record')
    return sorted(out, key=lambda e: (e['observed_at'], e['id']))


def with_revenue(store, events, now):
    """Reported revenue, from the same cached SEC facts the live fund uses. Missing stays missing."""
    if not events:
        return events
    from ..alternative_ingestion import fundamentals
    from ..experimental_funds import COMPANIES
    try:
        facts, _ = fundamentals(store, events, COMPANIES, now)
    except Exception as exc:
        log.warning('v5 announcement revenue unavailable: %s', type(exc).__name__)
        facts = {}
    return [{**e, 'fundamentals': facts.get(e['symbol'])} for e in events]
