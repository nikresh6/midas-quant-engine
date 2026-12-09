"""Research readiness is distinct from process liveness and broker access."""
from datetime import datetime, timezone
from .pipeline import schedule


def dashboard_payload(value):
    """Keep full audit rows in SQL; send only displayed check summaries.

    Each overview contains repeated research, experiment and strategy views.
    Sending all 100 underlying checks in every copy bloats polling responses.
    """
    if isinstance(value, list):
        return [dashboard_payload(v) for v in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if key == 'historical_checks' and isinstance(item, dict):
            result[key] = {k:v for k,v in item.items() if k != 'scenarios'}
            result[key]['scenarios'] = {
                name:{k:v for k,v in scenario.items() if k != 'checks'}
                for name,scenario in item.get('scenarios', {}).items()}
        else:
            result[key] = dashboard_payload(item)
    return result


def overview_payload(value):
    """Presentation copy only; full immutable records remain in SQL.

    Avoid multiplying the entire candidate library inside every selected result.
    Keep every strategy, experiment trial and displayed assessment metric.
    """
    if isinstance(value,list):
        return [overview_payload(v) for v in value]
    if not isinstance(value,dict):
        return value
    result={}
    for key,item in value.items():
        if key=='period_diagnostics':
            continue  # Full diagnostic windows are retained in the SQL audit.
        if key=='optimization' and isinstance(item,dict):
            result[key]=overview_payload({k:v for k,v in item.items() if k!='trials'})
            result[key]['trials_count']=len(item.get('trials',[]))
        elif key=='training_robustness' and isinstance(item,dict):
            result[key]=dashboard_payload({k:v for k,v in item.items() if k in ('passed','gates','historical_checks')})
        elif key=='diagnostics' and isinstance(item,dict):
            result[key]=overview_payload({k:v for k,v in item.items() if k in ('baseline','holdout_folds','cost_bps','reporting_only','one_bar_delay','exposure','position_changes')})
        else:
            result[key]=overview_payload(item)
    return result


def research_health(store, now=None):
    now = now or datetime.now(timezone.utc)
    heartbeat = store.get_state('scheduler_heartbeat') or {}
    stamp = heartbeat.get('started_at')
    age = None
    if stamp:
        age = max(0, (now - datetime.fromisoformat(stamp)).total_seconds())
    active = any(schedule(now).values())
    jobs = store.recent_jobs(30)
    latest = {}
    verification = None
    for job in jobs:
        if ':verification:' in job['key']:
            if verification is None:
                verification = job
            continue
        period = job['key'].split(':')[1] if ':' in job['key'] else 'unknown'
        if period not in latest:
            latest[period] = job
    partial = [j for j in latest.values() if j['status'] == 'completed' and
               (j.get('result') or {}).get('errors')]
    failures = [j for j in latest.values() if j['status'] == 'failed'] + partial
    stalled = []
    for job in latest.values():
        started = datetime.fromisoformat(job['started_at']).replace(tzinfo=timezone.utc)
        if job['status'] == 'running' and (now-started).total_seconds() > 1800:
            stalled.append(job['key'])
    latest_success={}
    for job in jobs:
        if job['status']=='completed' and not (job.get('result') or {}).get('errors'):
            parts=job['key'].split(':')
            family=':'.join(parts[:2]) if len(parts)>1 else parts[0]
            latest_success.setdefault(family,job['started_at'])
    issues=[{'key':j['key'],'status':j['status'],'reason':str((j.get('result') or {}).get('error') or (j.get('result') or {}).get('error_type') or (j.get('result') or {}).get('errors') or 'Inspect scheduler logs')[:250]} for j in failures]
    state = ('degraded' if heartbeat.get('calendar_status')=='unavailable' else 'unverified' if age is None else 'stale' if active and age > 1200
             else 'degraded' if failures or stalled else 'healthy' if active else 'outside_window')
    return {'status': state, 'last_tick': stamp, 'heartbeat_age_seconds': age,
            'scheduled_window': active, 'latest_jobs': latest,
            'latest_success_started_at':latest_success,'issues':issues,
            'failed_periods': [j['key'] for j in failures], 'stalled_periods': stalled,
            'partial_periods': [j['key'] for j in partial],
            'latest_verification': verification,
            'component_errors': {j['key']:j['result']['errors'] for j in partial},
            'last_completed_at': next((j['started_at'] for j in jobs if j['status'] == 'completed'), None),
            'learning_method': 'Training-only parameter selection plus genuine forward outcome tracking',
            'incremental_model_training': False}
