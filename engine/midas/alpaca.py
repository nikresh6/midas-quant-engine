"""Broker and market-data adapter. Paper trading only by design."""
import os
import time
import requests
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

PAPER_URL = 'https://paper-api.alpaca.markets'
DATA_URL = 'https://data.alpaca.markets'

class AlpacaError(RuntimeError):
    pass

class Alpaca:
    def __init__(self, key=None, secret=None, paper_url=PAPER_URL):
        self.key = key or os.getenv('APCA_API_KEY_ID')
        self.secret = secret or os.getenv('APCA_API_SECRET_KEY')
        if not self.key or not self.secret:
            raise AlpacaError('Alpaca paper credentials are missing')
        if paper_url.rstrip('/') != PAPER_URL:
            raise AlpacaError('Live brokerage is intentionally disabled in v0.1')
        self.session = requests.Session()
        self.session.headers.update({'APCA-API-KEY-ID':self.key,
                    'APCA-API-SECRET-KEY': self.secret})

    def get(self, path, data=False, params=None):
        url = (DATA_URL if data else PAPER_URL) + path
        for attempt in range(4):
            try:
                r = self.session.get(url, params=params, timeout=15)
            except requests.RequestException as exc:
                if attempt == 3: raise AlpacaError(str(exc)) from exc
                time.sleep(2 ** attempt)
                continue
            if r.status_code in (429, 500, 502, 503) and attempt < 3:
                retry_after = r.headers.get('Retry-After')
                delay = min(30.0, max(1.0, float(retry_after))) if retry_after and retry_after.replace('.','',1).isdigit() else 2**attempt
                time.sleep(delay)
                continue
            if not r.ok:
                raise AlpacaError(f'Alpaca HTTP {r.status_code}: {r.text[:200]}')
            return r.json()
        raise AlpacaError('Alpaca is unavailable')

    def account(self): return self.get('/v2/account')
    def positions(self): return self.get('/v2/positions')
    def clock(self): return self.get('/v2/clock')
    def orders(self): return self.get('/v2/orders',params={'status':'all','limit':20})

    def open_orders(self):
        rows=self.get('/v2/orders',params={'status':'open','limit':500,'nested':'false'})
        if not isinstance(rows,list) or len(rows)>=500:
            raise AlpacaError('Cannot verify complete open-order inventory')
        return rows

    def order_by_client_id(self, client_id):
        if not client_id.startswith('midas-'):
            raise ValueError('Only owned order IDs may be reconciled')
        return self.get('/v2/orders:by_client_order_id',params={'client_order_id':client_id})

    def account_activities(self):
        # Fail closed on pagination exhaustion; never assume a truncated ledger.
        rows=[];token=None;seen=set()
        for _ in range(20):
            params={'direction':'asc','page_size':100}
            if token: params['page_token']=token
            batch=self.get('/v2/account/activities',params=params)
            if not isinstance(batch,list): raise AlpacaError('Invalid activities response')
            rows.extend(batch)
            if len(batch)<100: return rows
            token=batch[-1]['id']
            if token in seen: raise AlpacaError('Repeated activity pagination token')
            seen.add(token)
        raise AlpacaError('Activity history exceeds reconciliation capacity')

    def daily_bars(self, symbols, days=1000, *, start=None, now=None, feed='iex'):
        now = now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            raise ValueError('Daily history needs timezone-aware time')
        end = now - timedelta(minutes=20)
        start = (datetime.fromisoformat(start.replace('Z', '+00:00')) if start
                 else end - timedelta(days=int(days*1.55)+14))
        if start.tzinfo is None or start >= end:
            raise ValueError('Invalid daily history range')
        if feed not in ('iex', 'sip'):
            raise ValueError('Unsupported daily history feed')
        symbols = list(dict.fromkeys(symbols))
        if not symbols or len(symbols) > 30: raise ValueError('Pass 1–30 tickers per request')
        results = {s: [] for s in symbols}
        token = None
        seen_tokens = set()
        for _ in range(30):
            params = {'symbols':','.join(symbols), 'timeframe':'1Day',
                 'start':start.isoformat(), 'end':end.isoformat(),
                 'adjustment':'all', 'feed':feed,'limit':10000, 'sort':'asc'}
            if token:params['page_token']=token
            response = self.get('/v2/stocks/bars',data=True,params=params)
            for symbol, bars in response.get('bars',{}).items():
                if symbol in results: results[symbol].extend(bars)
            token = response.get('next_page_token')
            if not token: break
            if token in seen_tokens:
                raise AlpacaError('Repeated daily history pagination token')
            seen_tokens.add(token)
        else:
            raise AlpacaError('Daily history pagination exhausted; refusing partial data')
        # Daily bars can be present while the trading session is still open.
        # Backtests and research use completed trading sessions only.
        eastern = now.astimezone(ZoneInfo('America/New_York'))
        todays_session_complete = (eastern.hour, eastern.minute) >= (16, 30)
        for ticker in results:
            # A retry or overlapping page must not create duplicate returns.
            results[ticker] = sorted({b['t']: b for b in results[ticker]}.values(), key=lambda b: b['t'])
            results[ticker] = [b for b in results[ticker] if (
                datetime.fromisoformat(b['t'].replace('Z', '+00:00'))
                .astimezone(ZoneInfo('America/New_York')).date() < eastern.date()
                or (todays_session_complete and
                    datetime.fromisoformat(b['t'].replace('Z', '+00:00'))
                    .astimezone(ZoneInfo('America/New_York')).date() == eastern.date())
            )]
        return results

    def paper_order(self,symbol,side,qty,client_order_id):
        # Requires deliberate env-level activation, not a user-facing dashboard toggle.
        if os.getenv('MIDAS_PAPER_ORDERS_ENABLED','false').lower() != 'true':
            raise AlpacaError('Paper order placement is disabled')
        if side not in ('buy','sell') or qty <= 0:
            raise ValueError('Invalid order')
        if not client_order_id.startswith('midas-'):
            raise ValueError('Client order must have an idempotency key')
        r = self.session.post(PAPER_URL+'/v2/orders',json={
            'symbol':symbol,'side':side,'type':'market','time_in_force':'day',
            'qty':str(round(qty,6)),'client_order_id':client_order_id},timeout=15)
        if not r.ok: raise AlpacaError(f'Paper order HTTP {r.status_code}: {r.text[:200]}')
        return r.json()

    def cancel_paper_order(self, order_id):
        if (os.getenv('MIDAS_PAPER_ORDERS_ENABLED','false').lower()!='true' or
            os.getenv('MIDAS_AUTO_PAPER_ENABLED','false').lower()!='true'):
            raise AlpacaError('Both paper opt-ins are required')
        import uuid
        safe_id=str(uuid.UUID(order_id))
        r=self.session.delete(PAPER_URL+'/v2/orders/'+safe_id,timeout=15)
        if r.status_code not in (204,404):
            raise AlpacaError(f'Paper cancel HTTP {r.status_code}')

    def latest_quote(self, symbol):
        if symbol not in ('SPY','QQQ','IWM','TLT','GLD'):
            raise ValueError('Unsupported paper symbol')
        q=self.get(f'/v2/stocks/{symbol}/quotes/latest',data=True,params={'feed':'iex'})['quote']
        return {'bid':q['bp'],'ask':q['ap'],'timestamp':q['t']}

    def paper_limit_order(self,symbol,side,qty,limit_price,client_order_id):
        from .ledger import amount
        if (os.getenv('MIDAS_PAPER_ORDERS_ENABLED','false').lower()!='true' or
            os.getenv('MIDAS_AUTO_PAPER_ENABLED','false').lower()!='true'):
            raise AlpacaError('Both paper opt-ins are required')
        if symbol not in ('SPY','QQQ','IWM','TLT','GLD') or side not in ('buy','sell'):
            raise ValueError('Unsupported paper order')
        quantity,price=amount(qty,True),amount(limit_price,True)
        if not client_order_id.startswith('midas-'): raise ValueError('Missing idempotency key')
        if side=='buy' and quantity*price>1000: raise ValueError('Paper cap exceeded')
        r=self.session.post(PAPER_URL+'/v2/orders',json={
            'symbol':symbol,'side':side,'type':'limit','time_in_force':'day',
            'qty':str(quantity),'limit_price':str(price),'client_order_id':client_order_id},
            timeout=15)
        if not r.ok: raise AlpacaError(f'Paper limit order HTTP {r.status_code}: {r.text[:200]}')
        return r.json()

    def hourly_bars(self, symbols, days=210):
        """Use real, fully elapsed hourly IEX bars; never include the forming hour."""
        end = datetime.now(timezone.utc) - timedelta(minutes=20)
        start = end - timedelta(days=days)
        symbols = list(dict.fromkeys(symbols))
        if not symbols or len(symbols) > 30:
            raise ValueError('Pass 1-30 symbols')
        result = {s: [] for s in symbols}
        token = None
        for _ in range(20):
            params = {'symbols': ','.join(symbols), 'timeframe': '1Hour',
                      'start': start.isoformat(), 'end': end.isoformat(),
                      'adjustment': 'all', 'feed': 'iex', 'limit': 10000}
            if token: params['page_token'] = token
            response = self.get('/v2/stocks/bars', data=True, params=params)
            for s, bars in response.get('bars', {}).items():
                if s in result: result[s].extend(bars)
            token = response.get('next_page_token')
            if not token: break
        for symbol in result:
            result[symbol] = [b for b in result[symbol] if
                datetime.fromisoformat(b['t'].replace('Z', '+00:00'))
                    + timedelta(hours=1) <= end and
                (9,0) <= (datetime.fromisoformat(b['t'].replace('Z','+00:00')).astimezone(ZoneInfo('America/New_York')).hour,
                           datetime.fromisoformat(b['t'].replace('Z','+00:00')).astimezone(ZoneInfo('America/New_York')).minute) < (16,0)]
        # A multi-symbol Alpaca response can contain a truncated/stale ticker
        # even when its peers are current. Retry only the affected ticker
        # independently. Never pass old bars off as fresh market observations.
        freshness_limit = end - timedelta(days=7)
        for symbol in symbols:
            latest = (datetime.fromisoformat(result[symbol][-1]['t'].replace('Z','+00:00'))
                      if result[symbol] else None)
            if latest is None or latest < freshness_limit:
                if len(symbols) > 1:
                    result[symbol] = self.hourly_bars([symbol],days).get(symbol, [])
                else:
                    result[symbol] = []
        return result

    def latest_trade(self, symbol):
        if not symbol.isalpha() or len(symbol) > 6:
            raise AlpacaError('Invalid trading symbol')
        response = self.get(f'/v2/stocks/{symbol}/trades/latest',data=True,
                            params={'feed':'iex'})
        price = float(response['trade']['p'])
        if price <= 0:
            raise AlpacaError('Invalid market data price')
        return price
