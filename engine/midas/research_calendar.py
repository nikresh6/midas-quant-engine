"""Exchange-calendar admission and ten bounded hourly-bar research slots."""
from datetime import timedelta
from zoneinfo import ZoneInfo
ET=ZoneInfo('America/New_York')
INTERVAL_MINUTES=45


def market_calendar(broker,now):
    day=now.astimezone(ET).date()
    rows=broker.get('/v2/calendar',params={'start':(day-timedelta(days=14)).isoformat(),'end':day.isoformat()})
    if not isinstance(rows,list) or len(rows)>15:
        raise ValueError('Invalid exchange calendar')
    if any(not isinstance(r,dict) or not all(k in r for k in ('date','open','close')) for r in rows):
        raise ValueError('Incomplete exchange calendar')
    return sorted(rows,key=lambda r:r['date'])


def admit(plan,calendar,now):
    day=now.astimezone(ET).date().isoformat()
    session=next((r for r in calendar if r['date']==day),None)
    previous=max((r['date'] for r in calendar if r['date']<day),default=None)
    if session is None:
        return {k:False for k in plan},previous
    minute=now.astimezone(ET).hour*60+now.astimezone(ET).minute
    close_hour,close_minute=map(int,session['close'][:5].split(':'))
    close=close_hour*60+close_minute
    updated=dict(plan)
    updated['hourly']=bool(plan['hourly'] and minute<=close+35)
    updated['paper']=bool(plan['paper'] and minute<close)
    return updated,previous


def slot(now):
    local=now.astimezone(ET)
    minute=local.hour*60+local.minute
    index=max(0,(minute-(9*60+35))//INTERVAL_MINUTES)
    return local.strftime('%Y%m%d')+f'-s{index:02d}'
