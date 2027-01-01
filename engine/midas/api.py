"""FastAPI backend for the Vercel dashboard. Read-only endpoints by default."""
from datetime import datetime, timezone
import os
import re
import secrets
import logging
from fastapi import FastAPI, Header, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from .pipeline import tick, run_research, CT, daily_job_key
from .research import latest_dated_idea, all_candidates
from .adaptive import registered_candidates, LATEST_KEY
from .pipeline import SYMBOLS
from .diagnostics import research_health, dashboard_payload
from fastapi.middleware.cors import CORSMiddleware
from . import kept
from .alpaca import Alpaca, AlpacaError
from .storage import Storage, failure_reason

logger = logging.getLogger(__name__)

app = FastAPI(title='Midas Engine API', version='5.1.0', docs_url=None if os.getenv('MIDAS_ENV')=='production' else '/docs')
# No wildcard CORS. Netlify proxies these requests server-to-server.

def require_token(token: str | None):
    expected = os.getenv('MIDAS_API_TOKEN')
    if not expected or not token or not secrets.compare_digest(token,expected):
        raise HTTPException(401,'Unauthorized')

def memory_mb():
    """Now and peak, in MB, read from Linux. None elsewhere: a missing number is not zero."""
    try:
        with open('/proc/self/status') as f:
            rows = dict(line.split(':', 1) for line in f if line.startswith(('VmRSS', 'VmHWM')))
        return {'now': int(rows['VmRSS'].split()[0])//1024, 'peak': int(rows['VmHWM'].split()[0])//1024}
    except (OSError, KeyError, ValueError):
        return None

SAVED_CLOSES = {'alternative_data': 'v5:fund:alternative:', 'balanced_etf': 'v5:fund:quant:', 'adaptive_quant': 'v5:quant:'}

RESEARCH_STEPS = ('Macro refresh', 'Macro analogues', 'ETF history refresh', 'Market matching', 'Shadow', 'ETF ensemble outcome calendar',
                  'ETF ensemble', 'Adaptive learning', 'Market fingerprint', 'Market comparison', 'Research score snapshot')


def public_reason(job):
    """Which step failed and with what kind of error. Messages can hold an address or an account, so they stay private."""
    result = job.get('result') or {}
    plain = str(result.get('error') or result.get('error_type') or '')
    if re.fullmatch(r'\w{1,60}', plain):
        return plain
    found = []
    for line in result.get('errors') or []:
        step = next((n for n in RESEARCH_STEPS if str(line).startswith(n)), None)
        if step:
            kind = re.match(r'(?: [A-Z]{1,5})?: (\w{1,50}(?:Error|Exception|Timeout|Backoff))(?=:|$)', str(line)[len(step):])
            found.append(step+(': '+kind.group(1) if kind else ''))
    return ', '.join(dict.fromkeys(found))[:200] or 'see the system page'


@app.get('/health')
def health():
    # Only operational metadata is public, never account or strategy results.
    result = {'service':'midas-engine','version':'5.1.0','release':'5.1-three-funds','status':'up',
              'checked_at':datetime.now(timezone.utc).isoformat(),
              'commit':os.getenv('RENDER_GIT_COMMIT'),'memory_mb':memory_mb()}
    try:
        store = Storage()
        readiness = research_health(store)
        jobs = {j['key']: j for j in readiness['latest_jobs'].values()}
        # Step names, dates and error classes. No value, holding, URL or message.
        result.update(closes_saved={name: (store.newest_completed(prefix) or '')[len(prefix):len(prefix)+10] or None for name, prefix in SAVED_CLOSES.items()},
                      failing=[{'step': i['key'], 'status': i['status'], 'reason': public_reason(jobs[i['key']])} for i in readiness['issues']][:10],
                      # Estimated from what the database itself reports. Names of tables and stored keys only.
                      database_use=kept.place(store._place()).report())
        result.update(storage_status='connected', scheduler_status=readiness['status'],
                      last_tick=readiness['last_tick'],
                      last_completed_at=readiness['last_completed_at'])
    except Exception as exc:
        result.update(status='degraded', storage_status='unavailable', scheduler_status='unknown')
        # Numeric driver codes aid diagnosis without publishing SQL or credentials.
        result['storage_error_code']=exc.args[0] if exc.args and isinstance(exc.args[0],int) else None
        result['storage_reason']=failure_reason(exc)
        return JSONResponse(status_code=503, content=result)
    return result

@app.get('/v1/overview')
def overview(x_midas_token: str | None = Header(default=None)):
    require_token(x_midas_token)
    today = datetime.now(timezone.utc).astimezone(CT).date()
    noon_idea = latest_dated_idea(today)
    result = {'timestamp':datetime.now(timezone.utc).isoformat(),
              'noon_strategy':{'family':noon_idea['family'], 'title':noon_idea['title'],
                               'parameters':[{'fast':s.fast,'slow':s.slow} for s in noon_idea['candidates']],
                               'scheduled_central':'12:00', 'research_only':True},
              'mode':'RESEARCH_ONLY', 'broker_status':'disconnected',
              'market_status':'unknown','account':None,'positions':[],
              'research':[], 'errors':[]}
    try:
        broker=Alpaca()
        account=broker.account()
        result['account']={'equity':float(account.get('equity') or 0),
            'cash':float(account.get('cash') or 0),
            'buying_power':float(account.get('buying_power') or 0),
            'daytrade_count':int(account.get('daytrade_count') or 0)}
        positions=broker.positions()
        result['positions']=[{'symbol':p['symbol'],
            'qty':float(p['qty']), 'market_value':float(p.get('market_value') or 0),
            'unrealized_pl':float(p.get('unrealized_pl') or 0)} for p in positions]
        result['broker_status']='connected'
        result['mode']='PAPER'  # account is hard-wired to Alpaca paper endpoint
        result['market_status']='open' if broker.clock().get('is_open') else 'closed'
    except (AlpacaError, KeyError, ValueError, TypeError) as err:
        result['errors'].append(f'Broker: {err}')
    try:
        storage=Storage()
        with storage.read_snapshot():
            result['market_matching']={s:storage.get_state(f'analog-latest:{s}') for s in SYMBOLS}
            result['paper_reconciliation']=storage.get_state('paper-reconciliation:latest')
            result['research']=storage.recent_research(20, include_audit=False)
            result['experiments']=storage.recent_experiments(15, include_audit=False)
            result['jobs']=storage.recent_jobs(30)
            result['strategies']=storage.strategy_dashboard(SYMBOLS, registered_candidates(storage), include_audit=False)
            result['adaptive_learning']=storage.get_state(LATEST_KEY)
            result['shadow_leaders']=[s['forward'] for s in result['strategies'] if s['forward'] is not None]
            result['research_health']=research_health(storage)
            try:
                from .research_runtime import enrich_rows, operations
                result['strategies']=enrich_rows(storage,result['strategies'])
                result['market_state']=storage.get_state('market-state:latest:v3') or {}
                result['market_state_error']=storage.get_state('market-state:error:v3')
                result['market_state_freshness']=storage.get_state('market-state:freshness:v1')
                result['market_state_comparison']=storage.get_state('market-state:comparison:v3')
                result['stress_review']=storage.stress_status()
                result['stress_review']['coverage']=[x for symbol in SYMBOLS for x in (storage.get_state('stress-coverage:v3:'+symbol) or [])]
                result['operations']=operations(storage)
                result['registry']={'seed_variants':len(all_candidates()),'registered_variants':len(registered_candidates(storage)),
                                    'etf_comparisons':len(result['strategies'])}
                from .progress import research_progress
                result['research_progress']=research_progress(storage,result['strategies'],today)
            except Exception as exc:
                result['errors'].append('Extended research telemetry unavailable: '+type(exc).__name__)

            try:
                from .portfolio_control import portfolio_control
                result['portfolio_control'] = portfolio_control(storage)
            except Exception as exc:
                result['errors'].append('Portfolio control unavailable: '+type(exc).__name__)
                result['portfolio_control'] = None

            from .etf_ensemble import latest_key
            result['etf_ensembles']={symbol:ensemble for symbol in SYMBOLS
                                    if (ensemble:=storage.get_state(latest_key(symbol))) is not None}
            # Fund projection failure must not hide the independent ETF research or
            # make an unavailable balance look like a successfully initialized ledger.
            result['fund_jobs']=[j for j in result['jobs'] if j['key'].startswith('funds:')][:5]
            try:
                from .fund_presentation import project
                result['experimental_funds']=project(storage)
                result['fund_projection_status']='recorded' if result['experimental_funds'] is not None else 'not_initialized'
            except Exception as exc:
                logger.exception('Fund overview projection failed')
                result['experimental_funds']=None
                result['fund_projection_status']='unavailable'
                result['errors'].append('Fund projection unavailable: '+type(exc).__name__)
            from .paper import enabled
            result['paper_opt_ins_enabled']=enabled()
            from .paper_policy import approval_valid
            result['paper_execution_enabled']=bool(enabled() and approval_valid(storage.get_state('paper-execution:approval:v1')))
            result['paper_execution_blocker']=None if result['paper_execution_enabled'] else 'Broker orders require reviewed reconciliation, price adjustments and qualified models; forward simulation is separate.'
            result['research_ready']=True
    except Exception as err:
        result['research_ready']=False
        result['jobs']=[]
        result['experiments']=[]
        result['shadow_leaders']=[]
        result['strategies']=[]
        result['adaptive_learning']=None
        result['research_progress']=None
        result['research_health']={'status':'storage_unavailable'}
        result['paper_execution_enabled']=False
        result['errors'].append('Research storage unavailable: '+type(err).__name__)
    from .diagnostics import overview_payload
    return overview_payload(dashboard_payload(result))


@app.get('/v1/research/forward-evidence/{family}/{session}')
def forward_evidence_audit(family: str, session: str, x_midas_token: str | None = Header(default=None)):
    require_token(x_midas_token)
    from datetime import date
    if family not in ('alternative','quant'):raise HTTPException(404,'Unknown family')
    try:
        if date.fromisoformat(session).isoformat()!=session:raise ValueError('invalid date')
    except ValueError:raise HTTPException(400,'Invalid session')
    row=Storage().get_state('simulation:session:v2:'+family+':'+session)
    if row is None:raise HTTPException(404,'Session not recorded')
    return {'family':family,'session':session,'forward_evidence':row.get('forward_evidence_delta',{}),
            'research_reviews':row.get('research_review_delta',[]),'signals':row.get('signals',[]),
            'ledgers':{key:{'fills':ledger.get('fills',[]),'execution_audit':ledger.get('execution_audit',[]),
                            'valuation_complete':ledger.get('valuation_complete')} for key,ledger in row.get('ledgers',{}).items()},
            'research_only':True}


@app.get('/v1/research/contract-information/{session}')
def contract_information_audit(session: str, x_midas_token: str | None = Header(default=None)):
    require_token(x_midas_token)
    from datetime import date
    from .contract_information import JOURNAL
    try:
        if date.fromisoformat(session).isoformat()!=session:raise ValueError('invalid date')
    except ValueError:raise HTTPException(400,'Invalid session')
    row=Storage().get_state(JOURNAL+session)
    if row is None:raise HTTPException(404,'Session not recorded')
    return row


@app.get('/v1/research/alternative-history/{filing_date}')
def alternative_history_audit(filing_date: str, x_midas_token: str | None = Header(default=None)):
    require_token(x_midas_token)
    from datetime import date
    from .alternative_history import ROW_PREFIX
    try:
        if date.fromisoformat(filing_date).isoformat()!=filing_date:raise ValueError('invalid date')
    except ValueError:raise HTTPException(400,'Invalid filing date')
    row=Storage().get_state(ROW_PREFIX+filing_date)
    if row is None:raise HTTPException(404,'Sample date not collected')
    return row


@app.get('/v1/research/etf-ensemble/{symbol}')
def etf_ensemble_audit(symbol: str, x_midas_token: str | None = Header(default=None)):
    """Bounded, authenticated drill-down; no large repeated audits in overview."""
    require_token(x_midas_token)
    if symbol not in SYMBOLS:raise HTTPException(404,'Unknown ETF')
    from .etf_ensemble import latest_key, model_key
    storage=Storage()
    with storage.read_snapshot():
        model=storage.get_state(model_key(symbol))
        latest=storage.get_state(latest_key(symbol))
    if model is None:raise HTTPException(404,'No frozen ensemble model')
    return {'model':{k:v for k,v in model.items() if k not in ('normalized_training_prices','training_dates')},
            'latest':latest,'research_only':True}


@app.get('/v1/v5/overview')
def v5_overview(x_midas_token: str | None = Header(default=None)):
    """Recorded v5 shadow portfolios, decisions and activity. Read-only."""
    require_token(x_midas_token)
    from .v5.presentation import overview as project
    storage=Storage()
    with storage.read_snapshot():return project(storage)


@app.get('/v1/v5/laboratory')
def v5_laboratory(x_midas_token: str | None = Header(default=None)):
    require_token(x_midas_token)
    from .v5.presentation import laboratory
    storage=Storage()
    with storage.read_snapshot():return laboratory(storage)


@app.get('/v1/v5/relationships')
def v5_relationships(x_midas_token: str | None = Header(default=None)):
    """Every signal relationship under test, with its evidence. Read-only."""
    require_token(x_midas_token)
    from .v5.presentation import relationships
    storage=Storage()
    with storage.read_snapshot():return relationships(storage)


@app.get('/v1/v5/signals')
def v5_signals(x_midas_token: str | None = Header(default=None)):
    """Alternative data sources, connected records and the test of large insider purchases. Read-only."""
    require_token(x_midas_token)
    from .v5.views import signals
    storage=Storage()
    with storage.read_snapshot():return signals(storage)


@app.get('/v1/v5/balance')
def v5_balance(x_midas_token: str | None = Header(default=None)):
    """How the balanced fund's holdings move together, from saved closes. Read-only."""
    require_token(x_midas_token)
    from .v5.views import balance
    storage=Storage()
    with storage.read_snapshot():row=balance(storage)
    if row is None:raise HTTPException(404,'Not recorded yet')
    return row


@app.get('/v1/v5/quant')
def v5_quant(x_midas_token: str | None = Header(default=None)):
    """The fifty-year study behind the Adaptive Quant fund. Shipped with the code."""
    require_token(x_midas_token)
    from .v5.views import quant_research
    return quant_research()


@app.get('/v1/v5/quant/{symbol}')
def v5_quant_symbol(symbol: str, x_midas_token: str | None = Header(default=None)):
    """One ETF as the Adaptive Quant fund sees it. Saved by the daily job; never triggers a data request."""
    require_token(x_midas_token)
    from .v5.quant import UNIVERSE
    if symbol not in UNIVERSE:raise HTTPException(400,'Invalid symbol')
    from .v5.views import quant_symbol
    storage=Storage()
    with storage.read_snapshot():row=quant_symbol(storage,symbol)
    if row is None:raise HTTPException(404,'Not recorded yet')
    return row


@app.get('/v1/v5/market/{symbol}')
def v5_market(symbol: str, x_midas_token: str | None = Header(default=None)):
    """Bars and engine values saved by the daily job; never triggers a data request."""
    require_token(x_midas_token)
    if not re.fullmatch(r'[A-Z]{1,5}(-[A-Z])?',symbol):raise HTTPException(400,'Invalid symbol')
    from .v5.presentation import market
    storage=Storage()
    with storage.read_snapshot():row=market(storage,symbol)
    if row is None:raise HTTPException(404,'No recorded chart for this symbol')
    return row


@app.get('/v1/v5/thesis/{identity}')
def v5_thesis(identity: str, x_midas_token: str | None = Header(default=None)):
    require_token(x_midas_token)
    if not re.fullmatch(r'[A-Za-z0-9:._-]{1,120}',identity):raise HTTPException(400,'Invalid thesis')
    from .v5.presentation import thesis_item
    storage=Storage()
    with storage.read_snapshot():row=thesis_item(storage,identity)
    if row is None:raise HTTPException(404,'Thesis not recorded')
    return row


@app.post('/v1/jobs/tick', status_code=202)
def cron_tick(background_tasks: BackgroundTasks,
              x_midas_cron_token: str | None = Header(default=None)):
    """Separate cron credential; respond promptly while the engine runs.

    The actual state of each completed/failed job is persisted in TiDB.
    """
    expected = os.getenv('MIDAS_CRON_TOKEN')
    if not expected or not x_midas_cron_token or not secrets.compare_digest(x_midas_cron_token,expected):
        raise HTTPException(401,'Unauthorized')
    try:
        Storage().ping()
    except Exception as exc:
        logger.warning("Cron tick rejected: storage unavailable (%s, %s)", type(exc).__name__, failure_reason(exc))
        if failure_reason(exc) == 'monthly_allowance_used':
            # No retry can help before the allowance resets, and a scheduler that sees errors for two hours switches
            # itself off for good. Say plainly that nothing ran, so the first tick after the reset can. /health stays 503.
            return JSONResponse(status_code=200, content={"accepted":False, "reason":"monthly_allowance_used", "message":"Tick was NOT queued"})
        raise HTTPException(503, "Research storage unavailable; tick was NOT queued") from exc
    background_tasks.add_task(tick)
    return {"accepted":True, "message":"Research tick queued, not yet completed"}


def _bootstrap_research():
    key = "research:bootstrap:initial:v3"
    store = Storage()
    if not store.claim_job(key):
        return
    try:
        result = run_research("daily", record_forward=False)
        store.complete_job(key,"completed",result)
    except Exception as exc:
        store.complete_job(key,"failed",{"error":f"{type(exc).__name__}: {str(exc)[:200]}"})
        raise

@app.post('/v1/jobs/bootstrap', status_code=202)
def bootstrap_research(background_tasks: BackgroundTasks,
                       x_midas_cron_token: str | None = Header(default=None)):
    """One-time first real backtest, including after market close."""
    expected = os.getenv('MIDAS_CRON_TOKEN')
    if not expected or not x_midas_cron_token or not secrets.compare_digest(x_midas_cron_token,expected):
        raise HTTPException(401,'Unauthorized')
    try:
        Storage().ping()
    except Exception as exc:
        logger.warning("Bootstrap rejected: storage unavailable (%s, %s)", type(exc).__name__, failure_reason(exc))
        raise HTTPException(503, "Research storage unavailable; bootstrap was NOT queued") from exc
    background_tasks.add_task(_bootstrap_research)
    return {"accepted":True,"message":"First real-data research job queued"}

@app.get('/v1/jobs/status')
def jobs_status(x_midas_token: str | None = Header(default=None)):
    require_token(x_midas_token)
    db = Storage()
    return {"jobs": db.recent_jobs(20), "checked_at": datetime.now(timezone.utc).isoformat()}



def _scheduled_daily_research():
    """Research-only fallback. It never invokes the paper order controller."""
    from .pipeline import schedule
    now = datetime.now(timezone.utc)
    after_close = schedule(now)['daily']
    phase = 'close' if after_close else 'verification'
    key = daily_job_key(now.astimezone(CT).strftime('%Y%m%d'), phase)
    store = Storage()
    if not store.claim_job(key):
        return
    try:
        # A manual verification outside after-close hours can score history,
        # but must not manufacture a forward signal at an earlier close.
        result = run_research('daily', now, record_forward=after_close)
        store.complete_job(key, 'completed', result)
        logger.info("midas_daily_research status=completed scored=%s qualified=%s",
                    result.get('scored', 0), result.get('research_qualified', 0))
    except Exception as exc:
        logger.error("midas_daily_research status=failed error_type=%s", type(exc).__name__)
        store.complete_job(key, 'failed', {'error':str(exc)[:200]})

def _verification_research():
    """Explicit retrospective verification, never fund work or forward inserts."""
    now=datetime.now(timezone.utc)
    store=Storage()
    key=daily_job_key(now.astimezone(CT).strftime('%Y%m%d'),'verification')
    if not store.claim_job(key):
        return
    try:
        result=run_research('daily',now,record_forward=False)
        store.complete_job(key,'completed',result)
    except Exception as exc:
        logger.error('Research verification failed: %s',type(exc).__name__)
        store.complete_job(key,'failed',{'error':str(exc)[:200]})


@app.post('/v1/jobs/verify-research', status_code=202)
def verify_research(background_tasks: BackgroundTasks,
                    x_midas_token: str | None = Header(default=None)):
    require_token(x_midas_token)
    Storage().ping()
    background_tasks.add_task(_verification_research)
    return {'accepted':True,'research_only':True,'record_forward':False,'fund_work':False}


@app.post('/v1/jobs/daily-research', status_code=202)
def daily_research(background_tasks: BackgroundTasks,
                   x_midas_token: str | None = Header(default=None)):
    require_token(x_midas_token)
    try:
        Storage().ping()
    except Exception as exc:
        logger.warning("Daily research rejected: storage unavailable (%s, %s)", type(exc).__name__, failure_reason(exc))
        raise HTTPException(503, "Research storage unavailable; job was NOT queued") from exc
    background_tasks.add_task(_scheduled_daily_research)
    background_tasks.add_task(_fund_job)
    return {'accepted':True,'research_only':True}


def _fund_job():
    from .experimental_funds import run_job
    try:
        run_job()
    except Exception as exc:
        logger.error('midas_fund_job status=failed error_type=%s',type(exc).__name__)

@app.on_event('startup')
def initialize_funds_on_start():
    # Local fixture acceptance must never start external source scans or mutate fixture ledgers.
    # This opt-out is restricted to explicit development validation, never production.
    if os.getenv('MIDAS_ENV')=='development' and os.getenv('MIDAS_LOCAL_VALIDATION')=='true':return
    # A single bounded startup task initializes new funds even after the old cron window.
    # No user request, broker orders, or expensive backtest is required.
    from threading import Thread
    Thread(target=_fund_job,daemon=True,name='midas-fund-bootstrap').start()

@app.post('/v1/jobs/funds',status_code=202)
def check_funds(background_tasks: BackgroundTasks,x_midas_token: str | None = Header(default=None)):
    require_token(x_midas_token)
    from .experimental_funds import initialize
    try:
        initialize(Storage())
    except Exception as exc:
        raise HTTPException(503,'Fund storage unavailable') from exc
    background_tasks.add_task(_fund_job)
    return {'accepted':True,'message':'Fund check requested; no broker orders'}

