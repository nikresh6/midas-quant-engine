"""One entry point for the scheduler. Each engine is isolated and leased."""
from datetime import datetime, timezone
import logging
import os

log = logging.getLogger(__name__)
QUIET = {'already_saved', 'already_running_or_complete', 'waiting_for_source_session', 'not_session', 'before_first_mark',
         'waiting_for_close', 'calendar_unavailable', 'waiting_for_index', 'not_configured', 'sec_cooldown', 'issuer_map_unavailable',
         'waiting_for_old_fund', 'waiting_for_complete_prices'}


def enabled():
    """Set MIDAS_V5_ENABLED=false to stop v5 without a deploy. The original funds then show and keep running."""
    return os.getenv('MIDAS_V5_ENABLED', 'true').lower() != 'false'


def tick(store, broker, calendar, now=None):
    if not enabled():
        return [{'job': 'v5', 'status': 'disabled'}]
    from . import adaptive, etf_runtime, thesis_runtime, intraday, intraday_study, ownership, funds, sessions
    outcomes = []
    steps = (('v5:sessions', sessions.run_step), ('v5:preopen', funds.run_preopen), ('v5:intraday', intraday.run_step), ('v5:etf', etf_runtime.run_step), ('v5:fund:adaptive', adaptive.run_step), ('v5:ownership', ownership.run_step),
             ('v5:thesis', thesis_runtime.run_step), ('v5:fund:quant', funds.run_quant), ('v5:fund:alternative', funds.run_alternative), ('v5:fund:valued', funds.run_valued), ('v5:intraday:study', intraday_study.run_step))
    for name, run in steps:
        try:
            # Each step reads the clock itself, so a slow one cannot make the next look early.
            result = run(store, broker, calendar, now or datetime.now(timezone.utc))
        except Exception as exc:
            log.exception('%s failed', name)
            result = {'status': 'failed', 'error_type': type(exc).__name__}
        if result['status'] not in QUIET:
            outcomes.append({'job': name, **result})
    return outcomes
