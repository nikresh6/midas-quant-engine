"""Low-footprint worker for Oracle VM, independent of Vercel and GitHub Actions.

This starter performs real-data daily research only. It does not execute trades.
"""
import json
import logging
import os
from datetime import datetime, timezone, date
from pathlib import Path
from time import sleep
import numpy as np
from .alpaca import Alpaca
from .storage import Storage
from .research import evaluate_daily_idea

logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
log=logging.getLogger('midas')
CACHE=Path(os.getenv('MIDAS_CACHE_DIR','./cache'))
SLEEP_SECONDS=900

def run_research_once(day=None):
    day=day or datetime.now(timezone.utc).date()
    store=Storage()
    if any(r.get('date')==str(day) for r in store.recent_research(25)):
        return {'status':'already_completed','date':str(day)}
    # Actual IEX stock feed data; no generated OHLCV values are permitted.
    broker=Alpaca()
    bars=broker.daily_bars(['SPY'],days=900)['SPY']
    bars=sorted(bars,key=lambda b:b['t'])
    closes=[float(b['c']) for b in bars if 'c' in b and b.get('t')]
    if len(closes)<400:
        raise RuntimeError('Insufficient historical bars for research, no fabricated fallback')
    output=evaluate_daily_idea(np.asarray(closes),day=day,n_simulations=10_000)
    store.add_research(output)
    store.event('daily_research_complete',{'date':str(day),'strategy':output['name']})
    return {'status':'completed','name':output['name'],'date':str(day)}

def run_forever():
    log.info('Midas research worker starting, paper execution disabled')
    while True:
        try:
            now=datetime.now(timezone.utc)
            # 10:30 Central is 15:30 UTC in CDT and 16:30 UTC in CST.
            from zoneinfo import ZoneInfo
            local=now.astimezone(ZoneInfo('America/Chicago'))
            if (local.hour, local.minute)>=(10,30):
                outcome=run_research_once(local.date())
                log.info('Daily research: %s',outcome['status'])
            Storage().prune()
            CACHE.mkdir(exist_ok=True,parents=True)
            (CACHE/'heartbeat.json').write_text(json.dumps({'timestamp':now.isoformat(),
                         'paper_orders_enabled':False,'component':'research_worker'}))
        except Exception:
            log.exception('Research cycle failed; worker will retry without placing orders')
        sleep(SLEEP_SECONDS)

if __name__=='__main__':run_forever()
