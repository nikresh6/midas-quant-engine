"""Research readiness is distinct from process liveness and broker access."""
from datetime import datetime, timezone
from .pipeline import schedule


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
    for job in jobs:
        period = job['key'].split(':')[1] if ':' in job['key'] else 'unknown'
        if period not in latest:
            latest[period] = job
    failures = [j for j in latest.values() if j['status'] == 'failed']
    stalled = []
    for job in latest.values():
        started = datetime.fromisoformat(job['started_at']).replace(tzinfo=timezone.utc)
        if job['status'] == 'running' and (now-started).total_seconds() > 1800:
            stalled.append(job['key'])
    state = ('unverified' if age is None else 'stale' if active and age > 1200
             else 'degraded' if failures or stalled else 'healthy' if active else 'outside_window')
    return {'status': state, 'last_tick': stamp, 'heartbeat_age_seconds': age,
            'scheduled_window': active, 'latest_jobs': latest,
            'failed_periods': [j['key'] for j in failures], 'stalled_periods': stalled,
            'last_completed_at': next((j['started_at'] for j in jobs if j['status'] == 'completed'), None),
            'learning_method': 'Training-only parameter selection plus genuine forward outcome tracking',
            'incremental_model_training': False}
