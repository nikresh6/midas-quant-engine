"""Shared local research ledger. No broker order interfaces are imported.

Prices are observed raw daily bars, fills use the next session open. Fees are
modeled as adverse slippage; dividends and corporate actions are not modeled.
"""
from math import isfinite, floor, isclose
from hashlib import sha256
from copy import deepcopy
from . import portfolio_risk as risk

CAPITAL=10000.0
COST=.001
ETFS=('SPY','QQQ','IWM','TLT','GLD')
SCHEMA='forward-simulation-v2'
ALT_WEIGHTS={'impact':30,'freshness':25,'source':20,'confirmation':15,'reaction':10}
REGISTRY={
    'alternative-primary':{'family':'alternative','policy':'existing learned score >=75; coverage >=75','kind':'existing'},
    'alternative-65-v1':{'family':'alternative','policy':'fixed baseline weights, score >=65; coverage >=75','threshold':65,'weights':ALT_WEIGHTS,'kind':'challenger'},
    'alternative-55-v1':{'family':'alternative','policy':'fixed baseline weights, score >=55; coverage >=75','threshold':55,'weights':ALT_WEIGHTS,'kind':'challenger'},
    'alternative-contract-v2':{'family':'alternative','policy':'frozen contract-specific opportunity/confidence/risk gates v2','kind':'challenger'},
    'alternative-insider-v2':{'family':'alternative','policy':'frozen insider-specific opportunity/confidence/risk gates v2','kind':'challenger'},
    'alternative-multi-v2':{'family':'alternative','policy':'qualified source-specific signal plus distinct official positive catalyst v2','kind':'challenger'},
    'alternative-risk-v1':{'family':'alternative','policy':'qualified source-specific events, volatility sizing and exposure/expiry controls','kind':'challenger'},
    'etf-primary':{'family':'quant','policy':'verified same-session matching decisions','kind':'existing'},
    'etf-trend-20-80-v1':{'family':'quant','policy':'fixed trend:20:80, contemporaneous delayed-v3 decisions','kind':'challenger'},
    'etf-ensemble-majority-v1':{'family':'quant','policy':'frozen diverse cluster representatives; strict majority','kind':'challenger'},
    'etf-ensemble-regime-v1':{'family':'quant','policy':'same frozen members; at least two-thirds in elevated volatility','kind':'challenger'},
    'etf-ensemble-risk-v1':{'family':'quant','policy':'frozen majority ensemble with volatility sizing and exposure controls','kind':'challenger'},
    'alternative-benchmark-v1':{'family':'alternative','policy':'SPY raw price buy-and-hold, next-open cost','kind':'benchmark'},
    'etf-benchmark-v1':{'family':'quant','policy':'equal initial allocation to five ETFs, buy-and-hold, next-open cost','kind':'benchmark'},
}
SHADOWS={'alternative':('alternative-65-v1','alternative-55-v1','alternative-contract-v2','alternative-insider-v2','alternative-multi-v2','alternative-risk-v1'),'quant':('etf-trend-20-80-v1','etf-ensemble-majority-v1','etf-ensemble-regime-v1','etf-ensemble-risk-v1')}
BENCHMARK={'alternative':'alternative-benchmark-v1','quant':'etf-benchmark-v1'}
PRIMARY={'alternative':'alternative-primary','quant':'etf-primary'}


def empty():
    return {'cash':CAPITAL,'capital':CAPITAL,'equity':CAPITAL,'positions':{},
            'pending':{},'trades':[],'history':[],'seen':[],'last_session':None}


def positive(v):
    return type(v) in (int,float) and isfinite(v) and v>0


def valid_marks(marks):
    return {s:m for s,m in marks.items() if isinstance(m,dict)
            and positive(m.get('open')) and positive(m.get('close'))}


def validate(fund):
    cash=fund['cash']
    if type(cash) not in (int,float) or not isfinite(cash) or cash < -1e-8:
        raise ValueError('invalid simulated cash')
    for p in fund['positions'].values():
        if not positive(p.get('qty')) or not positive(p.get('entry')) or not positive(p.get('mark',p['entry'])):
            raise ValueError('invalid simulated holding')
    equity=cash+sum(p['qty']*p.get('mark',p['entry']) for p in fund['positions'].values())
    if not isfinite(equity) or not isclose(equity,fund['equity'],rel_tol=1e-10,abs_tol=1e-7):
        raise ValueError('simulated equity does not reconcile')


def execute_open(fund,session,marks,now,previous_session,quarantines):
    """Consume only previously recorded next-session intents; no close history."""
    audit=[]
    cash_before=fund['cash']
    net_flow=0.
    for symbol,intent in sorted(list(fund['pending'].items()),key=lambda kv:(kv[1]['side']!='sell',kv[0])):
        if intent['session']>=session:continue
        del fund['pending'][symbol]
        row={'symbol':symbol,'side':intent['side'],'intent_session':intent['session']}
        audit.append(row)
        if intent['session']!=previous_session or symbol not in marks:
            row['result']='expired_missed_session' if intent['session']!=previous_session else 'price_quarantined' if symbol in quarantines else 'expired_missing_price'
            continue
        side=intent['side'];base=marks[symbol]['open'];pos=fund['positions'].get(symbol)
        px=base*(1+COST if side=='buy' else 1-COST)
        if side=='buy' and not pos:
            approved,blocker=risk.fill_budget(fund,symbol,intent,marks)
            if blocker:
                row['result']='risk_at_open:'+blocker;continue
            budget=min(fund['cash'],approved)
            if not positive(budget):
                row['result']='insufficient_cash';continue
            qty=floor(budget/px*1000000)/1000000
            if qty<=0:
                row['result']='insufficient_cash';continue
            notional=qty*px
            if notional>fund['cash']+1e-8:raise ValueError('simulated cash overdraw')
            fund['cash']-=notional;net_flow-=notional
            fund['positions'][symbol]={'qty':qty,'entry':px,'entry_session':session,'reason':intent['reason']}
        elif side=='sell' and pos:
            qty=pos['qty'];notional=qty*px
            fund['cash']+=notional;net_flow+=notional
            del fund['positions'][symbol]
        else:
            row['result']='position_no_longer_eligible';continue
        identity=f"{fund.get('strategy_id','legacy')}:{symbol}:{side}:{intent['session']}:{session}"
        fill_id=sha256(identity.encode()).hexdigest()
        if any(t.get('fill_id')==fill_id for t in fund['trades']):
            raise ValueError('duplicate simulated fill')
        row.update(result='simulated_fill',fill_id=fill_id)
        fund['trades'].append({'fill_id':fill_id,'symbol':symbol,'side':side,'qty':qty,'price':px,
            'reference_open':base,'adverse_cost':qty*abs(px-base),'intent_session':intent['session'],
            'session':session,'recorded_at':now.isoformat(),'reason':intent['reason'],'notional':notional,
            'execution':'Simulated IEX session open plus 10 bps adverse cost'})
    if not isclose(fund['cash'],cash_before+net_flow,rel_tol=1e-10,abs_tol=1e-7):
        raise ValueError('simulated cash flow does not reconcile')
    return audit


def opening_ledger(fund,session,marks,now,previous_session):
    """Clone close ledger; record simulated fills with observed opening marks."""
    validate(fund)
    out=deepcopy(fund)
    marks=valid_marks(marks)
    quarantines=risk.suspected_discontinuities(out,marks)
    for symbol,flag in quarantines.items():
        out['positions'][symbol]['price_quarantine']={**flag,'first_flagged_session':flag.get('first_flagged_session',session)}
        marks.pop(symbol,None)
    out['execution_audit']=execute_open(out,session,marks,now,previous_session,quarantines)
    for symbol,pos in out['positions'].items():
        if symbol in marks:pos.update(mark=marks[symbol]['open'],mark_session=session,mark_stale=False)
        else:pos['mark_stale']=True
    out['equity']=out['cash']+sum(p['qty']*p.get('mark',p['entry']) for p in out['positions'].values())
    out['valuation_complete']=False
    out['opening_recorded_at']=now.isoformat()
    out['valuation_basis']='observed_session_open'
    validate(out)
    return out


def advance(fund,session,marks,now,previous_session=None,opening=None):
    """Apply a transition once; never fill from missing or retrospective prices."""
    last=fund['last_session']
    if last==session:return
    if last and last>session:raise ValueError('simulation cannot move backward')
    validate(fund)
    marks=valid_marks(marks)
    before={'equity':fund['equity'],'positions':deepcopy(fund['positions']),'valuation_complete':fund.get('valuation_complete',True)}
    quarantines=risk.suspected_discontinuities(fund,marks) if opening is None else {}
    for s,flag in quarantines.items():
        fund['positions'][s]['price_quarantine']={**flag,'first_flagged_session':flag.get('first_flagged_session',session)}
        marks.pop(s,None)
    if opening is None:
        audit=execute_open(fund,session,marks,now,previous_session,quarantines)
    else:
        # Restore exactly the recorded fills; never execute twice.
        for key in ('cash','positions','pending','trades','equity','execution_audit'):
            fund[key]=deepcopy(opening['ledger'][key])
        audit=fund['execution_audit']
        for symbol,bar in list(marks.items()):
            if symbol in opening['marks']:
                marks[symbol]={**bar,'open':opening['marks'][symbol]['open']}
        for symbol,p in fund['positions'].items():
            if p.get('price_quarantine'):marks.pop(symbol,None)
        fund['opening_recorded_at']=opening['observed_at']
    complete=True
    for symbol,pos in fund['positions'].items():
        if symbol not in marks:
            complete=False;pos['mark_stale']=True;continue
        pos.update(mark=marks[symbol]['close'],mark_session=session,mark_stale=False)
    equity=fund['cash']+sum(p['qty']*p.get('mark',p['entry']) for p in fund['positions'].values())
    fund.update(equity=equity,last_session=session,valuation_complete=complete,execution_audit=audit,valuation_basis='completed_session_close')
    # Keep the actual running peak even after the chart history rolls off.
    old_peaks=[r['equity'] for r in fund['history'] if r.get('complete') and positive(r.get('equity'))]
    fund['peak_complete_equity']=max([fund.get('capital',CAPITAL),fund.get('peak_complete_equity',0.),*old_peaks,*([equity] if complete else [])])
    fund['history'].append({'session':session,'equity':equity,'complete':complete})
    fund['history']=fund['history'][-400:];fund['trades']=fund['trades'][-500:]
    validate(fund)
    daily_fills=[t for t in fund['trades'] if t['session']==session]
    risk.record_attribution(fund,risk.attribution(before,fund,marks,session,daily_fills),gap=bool(last and last!=previous_session))


def plan_buy(fund,symbol,session,reason,fraction,limit):
    if not fund.get('valuation_complete'):return 'incomplete_valuation'
    if symbol in fund['positions']:return 'already_held'
    if symbol in fund['pending']:return 'already_pending'
    if len(fund['positions'])+sum(x['side']=='buy' for x in fund['pending'].values())>=limit:
        return 'position_limit'
    budget=min(fund['capital'],fund['equity'])*fraction
    if not positive(budget):return 'insufficient_equity'
    fund['pending'][symbol]={'side':'buy','session':session,'budget':budget,'reason':reason}
    return 'buy_planned'


def plan_binary(fund,symbol,session,reason,signal):
    if type(signal) not in (int,float) or signal not in (0.,1.):return 'invalid_signal'
    if signal==1:return plan_buy(fund,symbol,session,reason,.2,5)
    if symbol in fund['positions']:
        fund['pending'][symbol]={'side':'sell','session':session,'reason':reason}
        return 'sell_planned'
    return 'cash_signal'


def fixed_event_score(assessment):
    """Freeze the original feature weighting, independent of adaptive weights."""
    if not isinstance(assessment,dict):return None,0
    known={p['key']:p['value'] for p in assessment.get('parts',[])
           if p.get('key') in ALT_WEIGHTS and type(p.get('value')) in (int,float)
           and isfinite(p['value']) and 0<=p['value']<=100}
    coverage=sum(ALT_WEIGHTS[k] for k in known)
    if coverage<75 or not {'impact','freshness','source'}<=known.keys():return None,coverage
    return round(sum(ALT_WEIGHTS[k]*v for k,v in known.items())/coverage),coverage


def benchmark_symbols(family):
    return ('SPY',) if family=='alternative' else ETFS


def advance_benchmark(fund,family,session,marks,now,previous):
    """Require a complete basket at inception; no partial substitute benchmark."""
    symbols=benchmark_symbols(family)
    marks=valid_marks(marks)
    if not fund['positions'] and fund['pending']:
        # Never start a partly invested benchmark, including an unaffordable
        # fractional position. Retry the entire basket only prospectively.
        full=set(symbols)==set(fund['pending']) and set(symbols)<=marks.keys()
        affordable=full and all(fund['pending'][s]['budget']/(marks[s]['open']*(1+COST))>=.000001 for s in symbols)
        budget=sum(p['budget'] for p in fund['pending'].values())
        if not affordable or budget>fund['cash']+1e-8:marks={}
    advance(fund,session,marks,now,previous)
    if not fund['positions'] and not fund['pending']:
        for s in symbols:
            plan_buy(fund,s,session,{'title':'Fixed passive benchmark','source':'Research benchmark'},
                     1/len(symbols),len(symbols))
    if fund['positions'] and not fund.get('invested_session'):
        if set(fund['positions'])!=set(symbols):raise ValueError('incomplete passive basket')
        fund['invested_session']=session


def compare(fund,benchmark):
    """Exact common forward window, fail closed on gaps or stale marks."""
    a={x['session']:x for x in fund['history']}
    b={x['session']:x for x in benchmark['history']}
    first=benchmark.get('invested_session')
    result={'status':'awaiting_benchmark','sessions':0,'return':None,'benchmark_return':None,'excess_return':None,
            'method':'Matched raw-price simulated equity; dividends and splits excluded; not proven alpha.'}
    if not first:return result
    # Start at the preceding close when both portfolios were valued and the
    # benchmark was still cash, including the first next-open entry cost.
    before=sorted(d for d in b if d<first)
    if not before:return {**result,'status':'missing_start'}
    if not a:return {**result,'status':'missing_start'}
    # Later challengers compare from their own first observed common close,
    # not from a date before the strategy existed. No synthetic backfill.
    start=max(before[-1],min(a))
    if start not in a or start not in b:return {**result,'status':'missing_start'}
    end=max(max(a),max(b))
    dates=sorted({d for d in a.keys()|b.keys() if start<=d<=end})
    if any(d not in a or d not in b or not a[d].get('complete') or not b[d].get('complete') for d in dates):
        return {**result,'status':'unmatched_or_incomplete','start':start,'end':end}
    # A missed exchange session is flagged during family processing.
    if any(a[d].get('gap_before') or b[d].get('gap_before') for d in dates if d>start):
        return {**result,'status':'session_gap','start':start,'end':end}
    if not all(positive(x) for x in (a[start]['equity'],b[start]['equity'],a[end]['equity'],b[end]['equity'])):
        return {**result,'status':'invalid_equity'}
    if len(dates)<2:return {**result,'status':'awaiting_matched_return','start':start,'end':end}
    earned=a[end]['equity']/a[start]['equity']-1
    passive=b[end]['equity']/b[start]['equity']-1
    return {**result,'status':'aligned','start':start,'end':end,'sessions':len(dates)-1,
            'return':earned,'benchmark_return':passive,'excess_return':earned-passive}
