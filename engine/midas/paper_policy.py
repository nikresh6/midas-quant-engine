"""Paper-only execution policy. A separate reviewed approval is mandatory.

The approval record is never created by research or by dashboard endpoints.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from .ledger import amount, monitor
from .matching import VERSION
SYMBOLS=('SPY','QQQ','IWM','TLT','GLD')
RELEASE='matched-paper-v1'

def approval_valid(approval):
    return bool(isinstance(approval,dict) and approval.get('release')==RELEASE and
                approval.get('approved') is True and approval.get('broker_reconciliation_verified') is True and
                approval.get('price_adjustments_verified') is True and approval.get('execution_policy_verified') is True and
                approval.get('account_id') and approval.get('verification_reference') and
                isinstance(approval.get('model_ids'),dict) and approval['model_ids'] and
                set(approval['model_ids'])<=set(SYMBOLS) and
                all(isinstance(v,str) and v for v in approval['model_ids'].values()))

def qualified(report,model_id,session):
    forward=(report or {}).get('forward') or {}
    m=forward.get('metrics') or {}
    return bool(report and report.get('model_id')==model_id and report.get('version')==VERSION and
                report.get('last_bar')==session and report.get('historical_gates_passed') is True and
                report.get('gates') and all(v is True for v in report['gates'].values()) and
                (report.get('stress') or {}).get('simulations',0)>=10000 and
                forward.get('sessions',0)>=60 and forward.get('active_sessions',0)>=20 and
                forward.get('excess_total_return',0)>0 and
                m.get('total_return',0)>0 and m.get('sharpe',0)>.5 and m.get('max_drawdown',-1)>-.10)

def plan(ledger,reports,approval,quotes,session,now,account_cash):
    if not approval_valid(approval): raise ValueError('Reviewed paper release approval missing')
    if ledger.get('status')!='reconciled' or ledger.get('pending_orders'):
        raise ValueError('Reconciliation or pending-order blocker')
    if ledger.get('risk_scale') not in (0.,.5,1.): raise ValueError('Unknown risk scale')
    equity=amount(ledger['equity']);cash=amount(ledger['cash'])
    if cash<0 or equity<=0: raise ValueError('Invalid sleeve balance')
    targets={};limits={};held=ledger['positions']
    if set(held)-set(SYMBOLS):raise ValueError('Unknown sleeve holding')
    for symbol in set(held)|set(approval['model_ids']):
        q=quotes[symbol]
        stamp=datetime.fromisoformat(q['timestamp'].replace('Z','+00:00'))
        age=(now-stamp).total_seconds()
        if not 0<=age<=60:raise ValueError('Stale or future quote')
        bid=amount(q['bid'],True);ask=amount(q['ask'],True)
        if ask<bid or (ask-bid)/ask>Decimal('.005'):raise ValueError('Invalid or wide quote')
        # Limit prices cap actual spend. No market order can draw on margin.
        buy=(ask*Decimal('1.002')).quantize(Decimal('.01'),rounding=ROUND_UP)
        sell=(bid*Decimal('.998')).quantize(Decimal('.01'),rounding=ROUND_DOWN)
        limits[symbol]=(buy,sell)
        report=reports.get(symbol)
        eligible=qualified(report,approval['model_ids'].get(symbol),session)
        active=eligible and report['latest'].get('signal')==1.
        allocation=min(equity,Decimal('1000'))*Decimal('.20')*amount(ledger['risk_scale']) if active else Decimal(0)
        targets[symbol]=(allocation/buy).quantize(Decimal('.000001'),rounding=ROUND_DOWN)
    sells=[];buys=[]
    for symbol in sorted(targets):
        old=amount(held.get(symbol,0));delta=targets[symbol]-old
        if delta<0:
            # Never sell more than reconciled, owned shares.
            qty=(-delta).quantize(Decimal('.000001'),rounding=ROUND_DOWN)
            if qty: sells.append({'symbol':symbol,'side':'sell','qty':str(qty),'limit_price':str(limits[symbol][1])})
        elif delta>0:
            if delta*limits[symbol][0]>=Decimal('1'):
                buys.append({'symbol':symbol,'side':'buy','qty':str(delta),'limit_price':str(limits[symbol][0])})
    # Sell first and wait for a later reconciled cycle. Never spend anticipated proceeds.
    if sells:return {'phase':'reduce','orders':sells}
    budget=min(cash,amount(account_cash))
    allowed=[]
    for order in buys:
        cost=amount(order['qty'])*amount(order['limit_price'])
        if cost<=budget:
            allowed.append(order);budget-=cost
    return {'phase':'allocate' if allowed else 'hold','orders':allowed}

def cycle(broker,store,approval,now):
    from .paper import submit_limit_once
    if not approval_valid(approval):return {'status':'blocked','reason':'Reviewed release approval missing'}
    clock=broker.clock()
    stamp=datetime.fromisoformat(clock['timestamp'].replace('Z','+00:00'))
    if not clock.get('is_open') or abs((now-stamp).total_seconds())>60:
        return {'status':'blocked','reason':'Fresh open-market clock required'}
    account=broker.account()
    if account.get('id')!=approval['account_id'] or account.get('trading_blocked') or account.get('account_blocked') or account.get('currency')!='USD':
        return {'status':'blocked','reason':'Paper account unavailable'}
    ledger=monitor(broker,store,now)
    if ledger.get('status')!='reconciled':return {'status':'blocked','reason':ledger.get('reason')}
    if ledger.get('pending_orders') and ledger['risk_scale']<1:
        for order_id in ledger['pending_orders']:
            broker.cancel_paper_order(order_id)
        return {'status':'risk_cancellation_requested','reason':'Await confirmed cancellations before reducing exposure'}
    # Calendar, not calendar-day subtraction, identifies the required prior session.
    today=now.astimezone(ZoneInfo('America/New_York')).date()
    calendar=broker.get('/v2/calendar',params={'start':(today-timedelta(days=10)).isoformat(),
                                             'end':(today-timedelta(days=1)).isoformat()})
    if not calendar: return {'status':'blocked','reason':'Previous exchange session unverified'}
    session=max(c['date'] for c in calendar)
    reports={s:store.get_state(f'analog-latest:{s}') for s in approval['model_ids']}
    quotes={s:broker.latest_quote(s) for s in set(approval['model_ids'])|set(ledger['positions'])}
    proposed=plan(ledger,reports,approval,quotes,session,now,account.get('cash',0))
    if not proposed['orders']:return {'status':'hold','reason':'No qualified target change'}
    # Once daily across concurrent workers. Failed/ambiguous cycles never auto-retry.
    risk_bucket='stop' if ledger['risk_scale']==0 else 'reduce' if ledger['risk_scale']==.5 else 'normal'
    intent_day=f'{today}:{risk_bucket}:{proposed["phase"]}'
    if not store.state_once(f'paper-cycle:{RELEASE}:{intent_day}',{'created_at':now.isoformat(),'plan':proposed}):
        return {'status':'already_attempted'}
    orders=[]
    for order in proposed['orders']:
        orders.append(submit_limit_once(store,broker,order,intent_day))
    return {'status':'submitted','phase':proposed['phase'],'orders':orders}
