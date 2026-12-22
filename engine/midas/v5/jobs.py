"""One entry point for the scheduler. Each engine is isolated and leased."""
from datetime import datetime, timezone
import logging
import os

log = logging.getLogger(__name__)
QUIET = {'already_saved', 'already_running_or_complete', 'waiting_for_source_session', 'not_session', 'before_first_mark',
         'waiting_for_close', 'calendar_unavailable', 'waiting_for_index', 'not_configured', 'sec_cooldown', 'issuer_map_unavailable'}


def enabled():
    """Shadow research only. Set MIDAS_V5_ENABLED=false to stop it without a deploy."""
    return os.getenv('MIDAS_V5_ENABLED', 'true').lower() != 'false'


def tick(store, broker, calendar, now=None):
    if not enabled():
        return [{'job': 'v5', 'status': 'disabled'}]
    now = now or datetime.now(timezone.utc)
    from . import etf_runtime, thesis_runtime, intraday, ownership
    outcomes = []
    for name, module in (('v5:intraday', intraday), ('v5:etf', etf_runtime), ('v5:ownership', ownership), ('v5:thesis', thesis_runtime)):
        try:
            result = module.run_step(store, broker, calendar, now)
        except Exception as exc:
            log.exception('%s failed', name)
            result = {'status': 'failed', 'error_type': type(exc).__name__}
        if result['status'] not in QUIET:
            outcomes.append({'job': name, **result})
    return outcomes
