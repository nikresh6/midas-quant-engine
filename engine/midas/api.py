"""FastAPI backend for the Vercel dashboard. Read-only endpoints by default."""
from datetime import datetime, timezone
import os
import secrets
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from .alpaca import Alpaca, AlpacaError
from .storage import Storage

app = FastAPI(title='Midas Engine API', version='0.1.0', docs_url=None if os.getenv('MIDAS_ENV')=='production' else '/docs')
# No wildcard CORS. Vercel proxies these requests server-to-server.

def require_token(token: str | None):
    expected = os.getenv('MIDAS_API_TOKEN')
    if not expected or not token or not secrets.compare_digest(token,expected):
        raise HTTPException(401,'Unauthorized')

@app.get('/health')
def health():
    # Readiness status intentionally separate from this process liveness check.
    return {'service':'midas-engine','status':'up','checked_at':datetime.now(timezone.utc).isoformat()}

@app.get('/v1/overview')
def overview(x_midas_token: str | None = Header(default=None)):
    require_token(x_midas_token)
    result = {'timestamp':datetime.now(timezone.utc).isoformat(),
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
        result['research']=Storage().recent_research(12)
    except Exception as err:
        result['errors'].append('Research storage unavailable: '+type(err).__name__)
    return result
