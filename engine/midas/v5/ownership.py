"""New large owners: initial Schedule 13D filings, research only.

Anyone who passes 5% of a company and may seek to influence it must file a 13D
within five business days. The live fund never reads these. This module does,
once a day, without touching that fund's queues, records or weights.

It reads an EDGAR daily index only after the live fund has already reached the
same file, whether or not it could read it. EDGAR can answer a missing index with 403, and a 403 starts a shared
cooldown that would also stop the live fund's filings.
"""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import logging
import re
import xml.etree.ElementTree as ET
import requests
from .. import alternative_ingestion as sec

NY = ZoneInfo('America/New_York')
STATE = 'v5:ownership:state'
DAY = 'v5:ownership:day:'
WORK = 'v5:ownership:work:'
SOURCE = 'SEC 13D'
VERSION = 'ownership-v1'
LOOKBACK = 5
BATCH = 6
MAX_FILINGS = 40
log = logging.getLogger(__name__)


def parse_index(raw, day, issuers):
    """Initial 13D filings by a mapped issuer. Each is indexed under both the company and the filer."""
    text = raw.decode('latin-1')
    # Daily files say "File Name" and 20261218; the quarterly ones say "Filename" and 2026-12-18.
    if not re.search(r'^CIK\|Company Name\|Form Type\|Date Filed\|File ?[Nn]ame', text, re.M):
        raise ValueError('invalid EDGAR master index')
    by_cik = {}
    for symbol, row in issuers.items():
        by_cik.setdefault(int(row['cik']), []).append(symbol)
    every, amendments, rows = set(), set(), {}
    for line in text.splitlines():
        f = line.split('|')
        if len(f) != 5 or f[2] not in ('SCHEDULE 13D', 'SCHEDULE 13D/A'):
            continue
        if f[3].replace('-', '') != day.replace('-', '') or not re.fullmatch(r'edgar/data/[0-9]+/[0-9]{10}-[0-9]{2}-[0-9]{6}\.txt', f[4]):
            continue
        accession = f[4].split('/')[-1][:-4]
        if f[2].endswith('/A'):
            amendments.add(accession)
            continue
        every.add(accession)
        if f[0].isdigit() and int(f[0]) in by_cik:
            rows.setdefault(accession, {'accession': accession, 'path': f[4]})
    return {'rows': [rows[k] for k in sorted(rows)], 'initial': len(every), 'amendments': len(amendments)}


def us_date(text):
    try:
        return datetime.strptime((text or '').strip(), '%m/%d/%Y').date().isoformat()
    except ValueError:
        return None


def parse_filing(raw, row, day, issuers, now):
    """Return an event, or the reason there is none. The filing must name its own issuer."""
    found = re.findall(rb'<edgarSubmission[\s>].*?</edgarSubmission\s*>', raw, re.S)
    if len(found) != 1:
        return None, 'no_structured_data'
    if b'<!DOCTYPE' in found[0] or b'<!ENTITY' in found[0]:
        return None, 'unsafe_xml'
    try:
        root = ET.fromstring(found[0])
    except ET.ParseError:
        return None, 'unreadable_xml'
    for node in root.iter():
        node.tag = node.tag.rsplit('}', 1)[-1]
    cik = (root.findtext('.//issuerInfo/issuerCIK') or '').strip()
    symbols = {s for s, r in issuers.items() if cik.isdigit() and int(r['cik']) == int(cik)}
    # The SEC lists warrants, units and rights beside the shares they belong to.
    symbols = sorted(s for s in symbols if not any(s in (base+x, base+'-'+x) for base in symbols for x in ('W', 'WS', 'WT', 'U', 'UN', 'R', 'RT', 'P')))
    if not symbols:
        return None, 'issuer_not_listed'
    title = (root.findtext('.//securitiesClassTitle') or '').lower()
    if re.search(r'preferred|warrant|note|debenture', title) and not re.search(r'common|ordinary', title):
        return None, 'not_common_shares'
    if len(symbols) != 1:
        return None, 'several_share_classes'
    stakes = []
    for node in root.iter('percentOfClass'):
        try:
            value = float((node.text or '').strip().rstrip('%'))
        except ValueError:
            continue
        if 0 < value <= 100:
            stakes.append(value)
    # Joint filers each report the same shares, so the stake is the largest figure, never the sum.
    stake = max(stakes) if stakes else None
    names = [' '.join((n.text or '').split())[:80] for n in root.iter('reportingPersonName')]
    purpose = ' '.join((root.findtext('.//item4/transactionPurpose') or '').split())
    symbol = symbols[0]
    crossed = us_date(root.findtext('.//dateOfEvent'))
    return {'signal_id': '13d:'+row['accession'], 'symbol': symbol, 'issuer_cik': int(cik), 'source': SOURCE,
            'title': f'New owner of {symbol} above 5%', 'stake_percent': stake, 'owners': [n for n in names if n][:5],
            'excerpt': purpose[:400]+('…' if len(purpose) > 400 else '') if purpose else None,
            'transaction_dates': [crossed] if crossed and crossed <= day else [], 'publication_date': day,
            'publication_precision': 'filing_date_only', 'observed_at': now.isoformat(), 'research_only': True,
            'url': sec.SEC_ROOT+row['path'], 'provenance': {'provider': 'SEC EDGAR', 'accession': row['accession'],
                                                         'issuer_mapping': 'XML issuer CIK matched to SEC exchange map'}}, None


def ready_days(store, calendar, now):
    """Completed sessions whose index the live fund has already reached, oldest first."""
    today = now.astimezone(NY).date().isoformat()
    recent = [d for d in sorted({r['date'] for r in calendar}) if d < today][-LOOKBACK:]
    out = []
    for d in recent:
        if store.get_state(DAY+d):
            continue
        cached = store.get_state(sec.PREFIX+'index:'+d) or {}
        served = (cached.get('last_error') or {}).get('error') == 'ValueError'
        if cached.get('parsed') and str(cached.get('checked_at', ''))[:10] > d or served and str(cached.get('attempted_at', ''))[:10] > d:
            out.append(d)
    return out


def advance(store, client, work, day, issuers, now):
    """One bounded batch. Progress survives a restart; a finished day is written once."""
    if not work:
        url = sec.SEC_ROOT+f"edgar/daily-index/{day[:4]}/QTR{(int(day[5:7])-1)//3+1}/master.{day.replace('-', '')}.idx"
        work = {**parse_index(client.get(url, sec.MAX_INDEX_BYTES), day, issuers), 'done': 0, 'events': [], 'skipped': {}}
        extra = len(work['rows'])-MAX_FILINGS
        if extra > 0:
            work['rows'], work['skipped']['over_daily_limit'] = work['rows'][:MAX_FILINGS], extra
    for row in work['rows'][work['done']:work['done']+BATCH]:
        try:
            event, reason = parse_filing(client.get(sec.SEC_ROOT+row['path'], sec.MAX_FILING_BYTES), row, day, issuers, now)
        except (requests.RequestException, ValueError) as exc:
            if client.blocked:
                raise
            event, reason = None, 'download_failed' if isinstance(exc, requests.RequestException) else 'too_large'
        if event:
            work['events'].append(event)
        else:
            work['skipped'][reason] = work['skipped'].get(reason, 0)+1
        work['done'] += 1
    if work['done'] >= len(work['rows']):
        store.state_once(DAY+day, {'day': day, 'version': VERSION, 'recorded_at': now.isoformat(), 'initial_filings': work['initial'],
                                  'amendments_not_read': work['amendments'], 'listed_filings': len(work['rows']), 'events': work['events'], 'skipped': work['skipped']})
    return work


def run_step(store, broker, calendar, now=None):
    now = now or datetime.now(timezone.utc)
    days = ready_days(store, calendar or [], now)
    if not days:
        return {'status': 'waiting_for_index'}
    if '@' not in sec.sec_agent():
        return {'status': 'not_configured'}
    client = sec.SECClient(sec.sec_agent(), store, now)
    key = None
    try:
        if client.blocked:
            return {'status': 'sec_cooldown'}
        issuers, _ = sec.issuer_map(store, client, now)
        if not issuers:
            return {'status': 'issuer_map_unavailable'}
        for day in days:
            # One lease per batch. A process with stale progress asks for a lease that is already spent.
            work = store.get_state(WORK+day) or {}
            batch = f"v5:ownership:{day}:{work.get('done', 'index')}"
            if store.claim_job(batch):
                key = batch
                break
        else:
            return {'status': 'already_running_or_complete'}
        work = advance(store, client, work, day, issuers, now)
        finished = work['done'] >= len(work['rows'])
        store.set_state(WORK+day, {'done': work['done']} if finished else work)
        store.set_state(STATE, {'status': 'ok', 'checked_at': now.isoformat(), 'day': day, 'finished': finished})
        outcome = {'status': 'completed' if finished else 'partial', 'day': day, 'read': len(work['events'])}
        store.complete_job(key, 'completed', outcome)
        return outcome
    except Exception as exc:
        store.set_state(STATE, {'status': 'failing', 'checked_at': now.isoformat(), 'error': type(exc).__name__})
        if key:
            store.complete_job(key, 'failed', {'error_type': type(exc).__name__})
        log.warning('v5 ownership step failed: %s', type(exc).__name__)
        return {'status': 'failed', 'error_type': type(exc).__name__}
    finally:
        client.close()


def unread(store, handled):
    """Events from finished days the thesis model has not judged yet."""
    rows = [r for r in store.state_prefix(DAY, limit=2*LOOKBACK) if r['day'] not in handled]
    rows.sort(key=lambda r: r['day'])
    return [r['day'] for r in rows], [e for r in rows for e in r['events']]


def status(store):
    """What was read, for the System page. None until the first attempt."""
    state = store.get_state(STATE)
    if not state:
        return None
    last = next(iter(store.state_prefix(DAY, limit=1)), None)
    return {'source': SOURCE, 'status': state['status'], 'checked_at': state['checked_at'], 'error': state.get('error'),
            'last': {'day': last['day'], 'initial': last['initial_filings'], 'listed': last['listed_filings'], 'read': len(last['events'])} if last else None}
