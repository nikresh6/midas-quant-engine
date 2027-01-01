"""Bounded SQL storage, summary-only writes. TiDB via MySQL-compatible TLS driver.

Local sqlite is for development only, never a production fallback if TiDB fails.
"""
import os, json, sqlite3, time, ssl, threading
from datetime import datetime,timezone
from collections import OrderedDict
from contextlib import contextmanager
from . import kept, research_pack

_schema_ready = set()
_schema_lock = threading.Lock()

SQLITE_SCHEMA = '''CREATE TABLE IF NOT EXISTS research_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    strategy_key TEXT NOT NULL,
    result_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS engine_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    details TEXT NOT NULL
);'''
MYSQL_SCHEMA = [
'''CREATE TABLE IF NOT EXISTS research_results (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,created_at DATETIME(6) NOT NULL,
    strategy_key VARCHAR(140) NOT NULL,result_json JSON NOT NULL,
    INDEX idx_research_date(created_at))''',
'''CREATE TABLE IF NOT EXISTS engine_events (
    id BIGINT PRIMARY KEY AUTO_INCREMENT,created_at DATETIME(6) NOT NULL,
    kind VARCHAR(60) NOT NULL,details JSON NOT NULL,
    INDEX idx_event_date(created_at))''']


MYSQL_JOBS_SCHEMA = """CREATE TABLE IF NOT EXISTS research_jobs (
 job_key VARCHAR(100) PRIMARY KEY,
 status VARCHAR(20) NOT NULL,
 started_at DATETIME(6) NOT NULL,
 attempts INT NOT NULL DEFAULT 1,
 result_json JSON NULL,
 INDEX idx_job_started (started_at)
)"""
MYSQL_EXPERIMENT_SCHEMA = """CREATE TABLE IF NOT EXISTS research_experiments (
 experiment_key VARCHAR(180) PRIMARY KEY, created_at DATETIME(6) NOT NULL,
 period VARCHAR(12) NOT NULL, symbol VARCHAR(16) NOT NULL,
 chosen_strategy VARCHAR(140) NOT NULL, experiment_json JSON NOT NULL,
 INDEX idx_experiment_created(created_at)
)"""
SQLITE_EXPERIMENT_SCHEMA = """CREATE TABLE IF NOT EXISTS research_experiments (
 experiment_key TEXT PRIMARY KEY, created_at TEXT NOT NULL, period TEXT NOT NULL,
 symbol TEXT NOT NULL, chosen_strategy TEXT NOT NULL, experiment_json TEXT NOT NULL
)"""

SQLITE_JOBS_SCHEMA = """CREATE TABLE IF NOT EXISTS research_jobs (
 job_key TEXT PRIMARY KEY, status TEXT NOT NULL, started_at TEXT NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 1, result_json TEXT
)"""


MYSQL_SHADOW_SCHEMA = """CREATE TABLE IF NOT EXISTS strategy_shadows (
 strategy_key VARCHAR(140) NOT NULL,
 symbol VARCHAR(16) NOT NULL, bar_time VARCHAR(45) NOT NULL,
 close_price DOUBLE NOT NULL, signal DOUBLE NOT NULL,
 realized_return DOUBLE NULL, benchmark_return DOUBLE NULL,
 created_at DATETIME(6) NOT NULL,
 PRIMARY KEY (strategy_key, bar_time),
 INDEX idx_shadow_symbol (symbol, realized_return)
)"""
SQLITE_SHADOW_SCHEMA = """CREATE TABLE IF NOT EXISTS strategy_shadows (
 strategy_key TEXT NOT NULL, symbol TEXT NOT NULL, bar_time TEXT NOT NULL,
 close_price REAL NOT NULL, signal REAL NOT NULL,
 realized_return REAL, benchmark_return REAL, created_at TEXT NOT NULL,
 PRIMARY KEY (strategy_key, bar_time)
)"""


MYSQL_PAPER_SCHEMAS = [
"""CREATE TABLE IF NOT EXISTS engine_state (
 state_key VARCHAR(120) PRIMARY KEY, value_json JSON NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS paper_intents (
 client_id VARCHAR(80) PRIMARY KEY, symbol VARCHAR(16) NOT NULL,
 side VARCHAR(8) NOT NULL, qty DOUBLE NOT NULL, status VARCHAR(30) NOT NULL,
 broker_id VARCHAR(100) NOT NULL DEFAULT '', created_at DATETIME(6) NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS paper_positions (
 symbol VARCHAR(16) PRIMARY KEY, qty DOUBLE NOT NULL,
 strategy_key VARCHAR(140), updated_at DATETIME(6) NOT NULL)"""
]
SQLITE_PAPER_SCHEMAS = [
"""CREATE TABLE IF NOT EXISTS engine_state (
 state_key TEXT PRIMARY KEY, value_json TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS paper_intents (
 client_id TEXT PRIMARY KEY, symbol TEXT NOT NULL, side TEXT NOT NULL,
 qty REAL NOT NULL, status TEXT NOT NULL, broker_id TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS paper_positions (
 symbol TEXT PRIMARY KEY, qty REAL NOT NULL,
 strategy_key TEXT, updated_at TEXT NOT NULL)"""
]

def _utc_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)

PACK_ABOVE = 1_000_000
MAX_UNPACKED = 16_000_000

def _decoded(value, include_audit=True):
    if value is None: return None
    parsed=json.loads(value) if isinstance(value,(str,bytes)) else value
    if isinstance(parsed,dict) and '_audit_zlib_v1' in parsed:
        if not include_audit:
            return {k:v for k,v in parsed.items() if k!='_audit_zlib_v1'}
        import base64,zlib
        decoder=zlib.decompressobj()
        raw=decoder.decompress(base64.b64decode(parsed['_audit_zlib_v1']),MAX_UNPACKED)
        if decoder.unconsumed_tail or not decoder.eof:
            raise ValueError('Audit archive exceeds bounded decode size or is incomplete')
        return json.loads(raw)
    return parsed


def _without_audit(column, host):
    """The same column, with the packed audit left in the database. `_decoded` would only drop it after the transfer."""
    return f"{'JSON_REMOVE' if host else 'json_remove'}({column},'$._audit_zlib_v1')"


# Research rows are never changed once written, so one already read does not have to be sent again.
# Kept compressed and bounded: the engine has 512 MB, and the site asks for the same rows on every visit.
_kept=OrderedDict()
_kept_lock=threading.Lock()
KEEP_BYTES=24_000_000


def immutable_rows(cur, place, table, identity, column, ids, mark, kind='row'):
    """Stored text of the given immutable rows, in order. Only rows not read before leave the database.

    `kind` names what `column` selects, when it is not the row itself."""
    import zlib
    found={}
    with _kept_lock:
        for i in ids:
            if (place,table,kind,i) in _kept:
                _kept.move_to_end((place,table,kind,i));found[i]=_kept[place,table,kind,i]
    missing=[i for i in dict.fromkeys(ids) if i not in found]
    for n in range(0,len(missing),100):
        part=missing[n:n+100]
        cur.execute(f'SELECT {identity},{column} FROM {table} WHERE {identity} IN ('+','.join([mark]*len(part))+')',tuple(part))
        for i,text in cur.fetchall():
            raw=text if isinstance(text,bytes) else (text if isinstance(text,str) else json.dumps(text)).encode()
            found[i]=zlib.compress(raw,1)
    with _kept_lock:
        for i in missing:
            if i in found:_kept[place,table,kind,i]=found[i]
        _trim_kept()
    return [zlib.decompress(found[i]) for i in ids if i in found]


def _keep_summary(place, table, i, record):
    """What the pages show of a research row, kept so they need not open the whole record."""
    import zlib
    from .diagnostics import dashboard_payload
    packed=zlib.compress(json.dumps(dashboard_payload(record),separators=(',',':'),allow_nan=False).encode(),1)
    with _kept_lock:
        _kept[place,table,'row',i]=packed
        _trim_kept()


def _trim_kept():
    size=sum(map(len,_kept.values()))
    while size>KEEP_BYTES:size-=len(_kept.popitem(last=False)[1])


def failure_reason(exc):
    """A public name for why the database refused. Never the message, which can hold a host or a user."""
    code=exc.args[0] if exc.args and isinstance(exc.args[0],int) else None
    text=' '.join(str(a) for a in exc.args).lower()
    # TiDB Cloud sends its monthly allowance refusal under its general error code, so only the words tell.
    if 'quota' in text or 'spending limit' in text:return 'monthly_allowance_used'
    if code in (1044,1045):return 'login_refused'
    if code in (2002,2003,2006,2013) or isinstance(exc,(TimeoutError,ConnectionError)):return 'unreachable'
    return 'refused' if code else 'unknown'


def _research_json(value):
    """Preserve every audit check losslessly, plus a backward-readable summary.

    Old versions can read the summary fields during an application rollback;
    current readers hydrate the complete original record. Existing rows remain.
    """
    import base64,zlib
    raw=json.dumps(value,separators=(',',':'),allow_nan=False)
    if len(raw)<4096:return raw
    from .diagnostics import dashboard_payload
    summary=dashboard_payload(value)
    summary['_audit_zlib_v1']=base64.b64encode(zlib.compress(raw.encode(),6)).decode()
    return json.dumps(summary,separators=(',',':'),allow_nan=False)

def _state_json(value, visible):
    """One stored value, losslessly packed once it is large.

    TiDB refuses any value above 6,291,456 bytes (error 8025), and its JSON is
    larger than the text. A fund's working state passes that after a few weeks
    of busy days, and then no close can ever be saved. Every reader already
    unpacks this format. `visible` fields stay readable in the database.
    """
    import base64,zlib
    raw=json.dumps(value,allow_nan=False,separators=(',',':'))
    if len(raw)<PACK_ABOVE:return raw
    if len(raw)>MAX_UNPACKED:raise ValueError('stored state is too large to read back')
    return json.dumps({**{k:value.get(k) for k in visible},'_audit_zlib_v1':base64.b64encode(zlib.compress(raw.encode(),6)).decode()},separators=(',',':'))

def _quietly(run):
    try:run()
    except Exception:pass


class _Sqlite(sqlite3.Connection):
    def cursor(self):
        return super().cursor(_SqliteCursor)


_SqliteCursor=kept.watched(sqlite3.Cursor)

from .research_store import ResearchStore

class Storage(ResearchStore):
    def __init__(self):
        self._read_session = threading.local()
        self.host = os.getenv('TIDB_HOST')
        if self.host:
            try: import pymysql
            except ImportError as e: raise RuntimeError('Install PyMySQL for TiDB') from e
            self.mysql = pymysql
            self.config = {'host':self.host,'port':int(os.getenv('TIDB_PORT','4000')),
                           'user':os.environ['TIDB_USER'],'password':os.environ['TIDB_PASSWORD'],
                           'database':os.getenv('TIDB_DATABASE','test'),
                           'ssl':ssl.create_default_context(),'connect_timeout':10,
                           'read_timeout':15, 'write_timeout':15, 'autocommit':False,
                           'cursorclass':kept.metered(pymysql.cursors.Cursor)}
        else:
            if os.getenv('MIDAS_ENV') == 'production':
                raise RuntimeError('Production requires TiDB, will not silently use ephemeral SQLite')
            self.path = os.getenv('MIDAS_SQLITE_PATH','/tmp/midas-dev.sqlite3')
        schema_key = ('tidb', self.host, self.config['database']) if self.host else ('sqlite', self.path)
        with _schema_lock:
            if schema_key not in _schema_ready:
                self.init()
                _schema_ready.add(schema_key)

    def _open_db(self):
        """Retry transient TiDB connection/handshake failures once, never retry writes.

        Retry happens before a transaction begins, so a failed commit can never
        be repeated or turn into a duplicate broker intent.
        """
        if not self.host:
            return self._noting(sqlite3.connect(self.path, timeout=10, factory=_Sqlite))
        where=kept.place(self._place())
        with where.lock:spare,where.idle=where.idle,None
        if spare:
            # A new connection costs the database a handshake and five statements. Ask an old one if it still answers.
            try:
                if time.monotonic()-spare[1]<kept.IDLE:
                    spare[0].ping(reconnect=False)
                    return self._noting(spare[0])
            except Exception:pass
            _quietly(spare[0].close)
        for attempt in range(2):
            try:
                return self._noting(self.mysql.connect(**self.config))
            except self.mysql.err.OperationalError as exc:
                if attempt == 1 or not exc.args or exc.args[0] not in (2002, 2003, 2006, 2013):
                    raise
                time.sleep(1)

    def _noting(self, db):
        db.midas_touched,db.midas_place=set(),self._place()
        return db

    def _done_with(self, db, clean):
        """Tell the kept values what was written, then close, or leave one clean connection for the next caller."""
        notes=getattr(db,'midas_touched',None)
        where=kept.place(self._place())
        if notes:where.written(notes)
        if clean and self.host and notes is not None:
            with where.lock:
                if where.idle is None:
                    where.idle=(db,time.monotonic());return
        db.close()

    def ping(self):
        """Read-only readiness check for cron admission, not proof a job completed."""
        with self.connect() as db:
            db.cursor().execute('SELECT 1')

    @contextmanager
    def connect(self):
        active = getattr(getattr(self, '_read_session', None), 'db', None)
        if active is not None:
            yield active
            return
        db = self._open_db()
        clean = False
        try:
            yield db
            notes = getattr(db, 'midas_touched', None)
            if notes: kept.place(self._place()).writing(notes)
            db.commit()
            clean = True
        except Exception:
            db.rollback()
            raise
        finally:
            self._done_with(db, clean)

    @contextmanager
    def read_snapshot(self):
        """Reuse one connection for a coherent dashboard read; always rollback.

        This scope is for read endpoints only. Research writes continue to use
        their existing independently committed transactions.
        """
        if not hasattr(self, '_read_session'):
            self._read_session = threading.local()
        if getattr(self._read_session, 'db', None) is not None:
            yield self
            return
        db = self._open_db()
        clean = False
        try:
            self._read_session.asof = kept.place(self._place()).commits
            db.cursor().execute('START TRANSACTION WITH CONSISTENT SNAPSHOT' if self.host else 'BEGIN')
            self._read_session.db = db
            yield self
        finally:
            self._read_session.db = None
            try:
                db.rollback()
                clean = True
            finally: self._done_with(db, clean)

    def init(self):
        with self.connect() as db:
            cur=db.cursor()
            if self.host:
                for statement in MYSQL_SCHEMA:cur.execute(statement)
                cur.execute(MYSQL_JOBS_SCHEMA)
                cur.execute(MYSQL_EXPERIMENT_SCHEMA)
                cur.execute(MYSQL_SHADOW_SCHEMA)
                for statement in MYSQL_PAPER_SCHEMAS: cur.execute(statement)
            else:
                cur.executescript(SQLITE_SCHEMA)
                cur.execute(SQLITE_JOBS_SCHEMA)
                cur.execute(SQLITE_EXPERIMENT_SCHEMA)
                cur.execute(SQLITE_SHADOW_SCHEMA)
                for statement in SQLITE_PAPER_SCHEMAS: cur.execute(statement)
            self.init_research_v3(cur)

    def add_research(self,result):
        payload = _research_json(result)
        now = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec='microseconds')
        with self.connect() as db:
            from hashlib import sha256
            cur=db.cursor()
            mark='%s' if self.host else '?'
            # Named after the long form, so a result saved before this format is still recognised.
            cur.execute(('INSERT IGNORE' if self.host else 'INSERT OR IGNORE')+' INTO research_write_keys(write_id) VALUES ('+mark+')',(sha256(payload.encode()).hexdigest(),))
            if cur.rowcount!=1:return False
            payload=self._packed(cur,result,payload)
            cur.execute('INSERT INTO research_results(created_at,strategy_key,result_json) VALUES ('+
                ('%s,%s,%s' if self.host else '?,?,?')+')',(now,result.get('strategy_key',result['name']),payload))
            identity=cur.lastrowid
        _keep_summary(self._place(),'research_results',identity,result)

    def _packed(self, cur, record, long=None):
        """The short form of a research record, its parts saved in the same transaction."""
        found=research_pack.pack(record)
        if not found:return long or _research_json(record)
        row,parts=found
        mark='%s' if self.host else '?'
        cur.execute('SELECT part_hash FROM research_parts WHERE part_hash IN ('+','.join([mark]*len(parts))+')',tuple(parts))
        known={r[0] for r in cur.fetchall()}
        for name,body in parts.items():
            if name not in known:
                cur.execute(('INSERT IGNORE' if self.host else 'INSERT OR IGNORE')+' INTO research_parts(part_hash,body) VALUES ('+mark+','+mark+')',(name,body))
        return row

    def _whole(self, cur, value):
        """A stored research record with everything it was saved with, whichever form it is in."""
        row=json.loads(value) if isinstance(value,(str,bytes)) else value
        if not isinstance(row,dict) or research_pack.ROW not in row:return _decoded(row)
        names=list(dict.fromkeys(row[research_pack.ROW]['parts']))
        cur.execute('SELECT part_hash,body FROM research_parts WHERE part_hash IN ('+','.join(['%s' if self.host else '?']*len(names))+')',tuple(names))
        return research_pack.unpack(row,dict(cur.fetchall()).__getitem__)

    def _place(self):
        return (self.host,self.config.get('database')) if self.host else ('sqlite',self.path)

    def _summaries(self, cur, table, ids):
        """Research rows without their packed audit, which stays in the database."""
        identity,column={'research_results':('id','result_json'),'research_experiments':('experiment_key','experiment_json')}[table]
        from .diagnostics import dashboard_payload
        out=[]
        for i,raw in zip(ids,immutable_rows(cur,self._place(),table,identity,_without_audit(column,self.host),ids,'%s' if self.host else '?')):
            row=_decoded(raw,include_audit=False)
            if research_pack.ROW in row:
                row=dashboard_payload(self._whole(cur,row))
                _keep_summary(self._place(),table,i,row)
            out.append(row)
        return out

    def recent_research(self,limit=25,include_audit=True):
        with self.connect() as db:
            cur=db.cursor()
            if not include_audit:
                cur.execute('SELECT id FROM research_results ORDER BY id DESC LIMIT '+str(int(min(limit,50))))
                return self._summaries(cur,'research_results',[r[0] for r in cur.fetchall()])
            cur.execute('SELECT result_json FROM research_results ORDER BY id DESC LIMIT '+str(int(min(limit,50))))
            return [self._whole(cur,r[0]) for r in cur.fetchall()]

    def add_experiment(self, period, result):
        """Idempotently persist every scored parameter set, not just the winner.

        Bounded JSON summaries enable audit without saving raw IEX bars or
        thousands of bootstrap paths. The period/asof combination is unique.
        """
        if period not in ("hourly", "midday", "daily"):
            raise ValueError("Unsupported experiment period")
        optimization = result.get("optimization") or {}
        if not optimization.get("trials"):
            raise ValueError("Experiment needs actual chronological trial results")
        key = f"{period}:{result['strategy_key'].split(':')[0]}:{result['asof']}"
        if result.get('evaluation_version') and result.get('data_fingerprint'):
            key += f":{result['evaluation_version']}:{result['data_fingerprint']}"
        data = {"period":period, "symbol":result["symbol"], "asof":result["asof"],
                "evaluation_version":result.get("evaluation_version"),
                "data_fingerprint":result.get("data_fingerprint"),
                "holdout_start":result.get("holdout_start"),
                "data_coverage":result.get("data_coverage"),
                "selected":result["strategy_key"],
                "training_prices":optimization["training_prices"],
                "validation_return_boundaries":optimization["validation_return_boundaries"],
                "method":optimization["method"], "trials":optimization["trials"],
                "holdout_used_for_selection":False}
        now = _utc_naive().isoformat(timespec='microseconds')
        mark = "%s" if self.host else "?"
        sql = ('INSERT IGNORE' if self.host else 'INSERT OR IGNORE') + (
            ' INTO research_experiments(experiment_key,created_at,period,symbol,chosen_strategy,experiment_json) VALUES ('
            + ','.join([mark]*6) + ')')
        with self.connect() as db:
            cur = db.cursor()
            cur.execute('SELECT 1 FROM research_experiments WHERE experiment_key='+mark,(key,))
            if cur.fetchone():return False
            cur.execute(sql,(key,now,period,result["symbol"],result["strategy_key"],self._packed(cur,data)))
            added=cur.rowcount == 1
        if added:_keep_summary(self._place(),'research_experiments',key,data)
        return added

    def recent_experiments(self,limit=15,include_audit=True):
        with self.connect() as db:
            cur=db.cursor()
            if not include_audit:
                cur.execute("SELECT experiment_key FROM research_experiments ORDER BY created_at DESC LIMIT "
                            +str(min(30,max(1,int(limit)))))
                return self._summaries(cur,'research_experiments',[r[0] for r in cur.fetchall()])
            cur.execute("SELECT experiment_json FROM research_experiments ORDER BY created_at DESC LIMIT "
                        +str(min(30,max(1,int(limit)))))
            return [self._whole(cur,r[0]) for r in cur.fetchall()]

    def event(self,kind,details):
        payload=json.dumps(details,separators=(',',':'),allow_nan=False)
        now=datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec='microseconds')
        with self.connect() as db:
            db.cursor().execute('INSERT INTO engine_events(created_at,kind,details) VALUES ('+
                ('%s,%s,%s' if self.host else '?,?,?')+')',(now,kind,payload))

    def prune(self,keep_days=90):
        # Keep recent operational logs bounded. Research summaries remain until archived.
        from datetime import timedelta
        cutoff=(datetime.now(timezone.utc)-timedelta(days=keep_days)).replace(tzinfo=None).isoformat()
        with self.connect() as db:
            db.cursor().execute('DELETE FROM engine_events WHERE created_at < '+('%s' if self.host else '?'),(cutoff,))

    def claim_job(self, key):
        """Atomic lease: completed jobs never rerun, failures retry at most 3 times."""
        now = _utc_naive()
        mark = '%s' if self.host else '?'
        with self.connect() as db:
            cur = db.cursor()
            if not self.host: cur.execute('BEGIN IMMEDIATE')
            cur.execute('SELECT status, started_at, attempts FROM research_jobs WHERE job_key='+mark+
                        (' FOR UPDATE' if self.host else ''), (key,))
            row = cur.fetchone()
            if row:
                status, started, attempts = row
                if isinstance(started, str): started = datetime.fromisoformat(started)
                cooldown = 300 if status == 'failed' else 1800
                if status == 'completed' or attempts >= 3 or (now - started).total_seconds() < cooldown:
                    return False
                cur.execute('UPDATE research_jobs SET status='+mark+', started_at='+mark+
                            ', attempts='+mark+', result_json=NULL WHERE job_key='+mark,
                            ('running', now.isoformat(), attempts+1, key))
            else:
                cur.execute('INSERT INTO research_jobs(job_key,status,started_at,attempts) VALUES ('+
                            ','.join([mark]*4)+')', (key,'running',now.isoformat(),1))
        return True

    def complete_job(self, key, status, result):
        if status not in ('completed', 'failed'):
            raise ValueError('invalid job status')
        mark = '%s' if self.host else '?'
        payload = json.dumps(result, separators=(',', ':'), allow_nan=False)
        with self.connect() as db:
            db.cursor().execute('UPDATE research_jobs SET status='+mark+', result_json='+mark+
                                ' WHERE job_key='+mark, (status, payload, key))

    def job_status(self, key):
        """Read one exact job; never claim or modify its lease."""
        mark = '%s' if self.host else '?'
        with self.connect() as db:
            cur = db.cursor()
            cur.execute('SELECT status, attempts FROM research_jobs WHERE job_key='+mark, (key,))
            row = cur.fetchone()
        return {'status':row[0], 'attempts':row[1]} if row else None

    def newest_completed(self, prefix):
        """The last completed job key under a prefix whose keys sort by date."""
        mark = '%s' if self.host else '?'
        with self.connect() as db:
            cur = db.cursor()
            cur.execute('SELECT MAX(job_key) FROM research_jobs WHERE status='+mark+' AND job_key>='+mark+' AND job_key<'+mark,
                        ('completed', prefix, prefix[:-1]+chr(ord(prefix[-1])+1)))
            row = cur.fetchone()
        return row[0] if row else None

    def recent_jobs(self, limit=8):
        with self.connect() as db:
            cur = db.cursor()
            cur.execute('SELECT job_key,status,started_at,attempts,result_json FROM research_jobs '+
                        'ORDER BY started_at DESC LIMIT '+str(min(30, max(1,int(limit)))))
            rows = cur.fetchall()
        return [{'key':r[0], 'status':r[1], 'started_at':str(r[2]),
                 'attempts':r[3], 'result':_decoded(r[4])} for r in rows]

    def observe_shadow(self, symbol, bars, candidates, record_signals=True, observed_at=None):
        """Create actual forward-only observations, never backfill fictitious outcomes.

        Record only contemporaneous completed-session decisions. Enter one full
        bar later, then observe the following return with 16 bps per active
        session. Legacy timing-unverified rows remain stored but cannot qualify.
        """
        from .core import signal
        from zoneinfo import ZoneInfo
        import numpy as np
        observed_at=observed_at or datetime.now(timezone.utc)
        if observed_at.tzinfo is None:raise ValueError('Timezone-aware observation time required')
        local=observed_at.astimezone(ZoneInfo('America/New_York'))
        bars=[b for b in bars if b.get('t','')[:10]<local.date().isoformat() or (b.get('t','')[:10]==local.date().isoformat() and (local.hour,local.minute)>=(16,30))]
        bars = sorted((b for b in bars if b.get('t') and b.get('c')), key=lambda x:x['t'])
        if len(bars) < 200:
            return {'recorded':0,'resolved':0}
        closes = np.asarray([float(b['c']) for b in bars])
        latest_bar, last_price = bars[-1]['t'], float(closes[-1])
        lookup = {b['t']:i for i,b in enumerate(bars)}
        mark = '%s' if self.host else '?'
        inserted = resolved = 0
        with self.connect() as db:
            cur = db.cursor()
            cur.execute('SELECT strategy_key,bar_time,signal,close_price FROM strategy_shadows '+
                        "WHERE evidence_policy='delayed-v3' AND symbol="+mark+' AND realized_return IS NULL', (symbol,))
            for strategy_key, old_bar, old_signal, old_close in cur.fetchall():
                index = lookup.get(old_bar)
                if index is None or index + 2 >= len(bars):
                    continue
                new_close = float(closes[index+2])
                benchmark = new_close / float(closes[index+1]) - 1
                earned = float(old_signal) * (benchmark - .0016)
                cur.execute('UPDATE strategy_shadows SET realized_return='+mark+
                            ', benchmark_return='+mark+' WHERE strategy_key='+mark+
                            ' AND bar_time='+mark+' AND realized_return IS NULL',
                            (earned, benchmark, strategy_key, old_bar))
                resolved += 1
            timely=(record_signals and local.weekday()<5 and latest_bar[:10]==local.date().isoformat() and (local.hour,local.minute)>=(16,30))
            for strategy in candidates if timely else []:
                if len(closes) < strategy.slow+80:
                    continue
                key = f'{symbol}:{strategy.family}:{strategy.fast}:{strategy.slow}'
                next_signal = float(signal(strategy, closes)[-1])
                vals = (key,symbol,latest_bar,last_price,next_signal,observed_at.astimezone(timezone.utc).replace(tzinfo=None).isoformat(),'delayed-v3')
                if self.host:
                    cur.execute('INSERT IGNORE INTO strategy_shadows '+
                                '(strategy_key,symbol,bar_time,close_price,signal,created_at,evidence_policy) '+
                                'VALUES (%s,%s,%s,%s,%s,%s,%s)', vals)
                else:
                    cur.execute('INSERT OR IGNORE INTO strategy_shadows '+
                                '(strategy_key,symbol,bar_time,close_price,signal,created_at,evidence_policy) '+
                                'VALUES (?,?,?,?,?,?,?)',vals)
                inserted += int(cur.rowcount == 1)
        return {'recorded': inserted, 'resolved': resolved}

    def shadow_leaders(self, min_observations=60, limit=12):
        """Rank only actual successive forward observations, never backfilled."""
        import numpy as np
        from .core import metrics
        with self.connect() as db:
            cur = db.cursor()
            cur.execute('SELECT strategy_key,symbol,bar_time,signal,realized_return,benchmark_return,evidence_policy '+
                        'FROM strategy_shadows ORDER BY bar_time DESC LIMIT 45000')
            rows = cur.fetchall()
        # A completed SPY session supplies its own raw SPY buy-and-hold
        # reference for every matching ETF decision date. No backfilling.
        spy_by_date = {}
        for _,symbol,date,_,ret,benchmark,policy in rows:
            if symbol == 'SPY' and policy == 'delayed-v3' and ret is not None and benchmark is not None:
                spy_by_date.setdefault(date,float(benchmark))
        groups = {}
        for key,symbol,date,position,ret,benchmark,policy in rows:
            entry = groups.setdefault(key, {'symbol':symbol,'samples':[],'benchmarks':[],
                                            'spy_benchmarks':[], 'positions':[], 'pending':0,
                                            'latest_bar':date,'signal':float(position),'legacy':0})
            if policy!='delayed-v3':
                entry['legacy']+=int(ret is not None)
                continue
            if ret is None:
                entry['pending'] += 1
            if ret is not None and len(entry['samples']) < 120:
                entry['positions'].append(float(position))
                entry['samples'].append(float(ret))
                entry['benchmarks'].append(float(benchmark))
                entry['spy_benchmarks'].append(spy_by_date.get(date))
        results = []
        for key,entry in groups.items():
            earned = np.asarray(entry['samples'][::-1])
            bench = np.asarray(entry['benchmarks'][::-1])
            values = metrics(earned) if len(earned) >= 30 else None
            excess = float(np.prod(1+earned) - np.prod(1+bench))
            spy_values=entry['spy_benchmarks']
            spy_complete=bool(spy_values) and all(v is not None for v in spy_values)
            spy_excess=(float(np.prod(1+earned) -
                              np.prod(1+np.asarray(spy_values[::-1],dtype=float)))
                        if spy_complete else None)
            count = len(earned)
            eligible = (count >= min_observations and values is not None and values['sharpe'] > .5 and
                        values['total_return'] > 0 and values['max_drawdown'] > -.10 and excess > 0)
            results.append({'key':key, 'symbol':entry['symbol'], 'observations':count,
                            'active_sessions':sum(p != 0 for p in entry['positions']),
                            'cash_sessions':sum(p == 0 for p in entry['positions']),
                            'pending_outcomes':entry['pending'],
                            'observation_window_max':120,
                            'sharpe':values['sharpe'] if values else None,
                            'return':values['total_return'] if values else (float(np.prod(1+earned)-1) if count else None),
                            'max_drawdown':values['max_drawdown'] if values else (float(np.min(np.cumprod(1+earned)/np.maximum.accumulate(np.r_[1.,np.cumprod(1+earned)])[1:]-1)) if count else None),
                            'excess_total_return':excess if count else None,
                            'excess_spy_total_return':spy_excess,
                            'spy_coverage_sessions':sum(v is not None for v in spy_values),
                            'beats_spy':spy_excess>0 if spy_excess is not None else None,
                            'eligible_shadow':bool(eligible),'signal':entry['signal'],
                            'legacy_observations_excluded':entry['legacy'],'evidence_policy':'delayed-v3',
                            'latest_bar':entry['latest_bar']})
        results.sort(key=lambda r:(r['eligible_shadow'], r['sharpe'] if r['sharpe'] is not None else -100, r['observations']),reverse=True)
        return results[:max(1,min(500,int(limit)))]

    def strategy_dashboard(self, symbols, candidates, include_audit=True):
        """Every registered variant, even before its first forward outcome.

        Latest train trials and selected holdout reports remain separate by
        timeframe. No unselected variant is assigned the winner's OOS score.
        """
        rows = {f'{symbol}:{s.family}:{s.fast}:{s.slow}': {
            'key': f'{symbol}:{s.family}:{s.fast}:{s.slow}', 'symbol': symbol,
            'family': s.family, 'fast': s.fast, 'slow': s.slow, 'name': s.name,
            'evaluations': {}, 'forward': None}
            for symbol in symbols for s in candidates}
        with self.connect() as db:
            cur = db.cursor()
            experiment, column = ('e.experiment_json','result_json') if include_audit else ('e.experiment_key','id')
            def decoded(table, found):
                if include_audit:return [self._whole(cur,r[0]) for r in found]
                return self._summaries(cur,table,[r[0] for r in found])
            cur.execute('SELECT '+experiment+' FROM research_experiments e JOIN '
                        '(SELECT symbol,period,MAX(created_at) AS latest FROM research_experiments '
                        'GROUP BY symbol,period) x ON e.symbol=x.symbol AND e.period=x.period '
                        'AND e.created_at=x.latest ORDER BY e.created_at DESC LIMIT 30')
            experiments = decoded('research_experiments',cur.fetchall())
            research = []
            mark = '%s' if self.host else '?'
            # The latest experiment already identifies the selected model and exact data vintage. Saved results
            # never change, so what one is about is read once. Filtering on the JSON itself made the database
            # open every archive of a strategy, on every visit.
            names = ('period', 'asof', 'evaluation_version', 'data_fingerprint')
            about = ("JSON_OBJECT('id',id,"+','.join(f"'{n}',JSON_EXTRACT(result_json,'$.{n}')" for n in names)+')')
            for e in experiments:
                cur.execute('SELECT id FROM research_results WHERE strategy_key='+mark+' ORDER BY id DESC', (e['selected'],))
                ids = [r[0] for r in cur.fetchall()]
                wanted = {n: e[n] for n in names if n in names[:2] or e.get(n)}
                for n in range(0, len(ids), 8):
                    part = ids[n:n+8]
                    rows_about = map(json.loads, immutable_rows(cur, self._place(), 'research_results', 'id', about, part, mark, kind='about'))
                    match = next((r['id'] for r in rows_about if all(r[k] is not None and str(r[k]) == str(w) for k, w in wanted.items())), None)
                    if match is None:
                        continue
                    if include_audit:
                        cur.execute('SELECT result_json FROM research_results WHERE id='+mark, (match,))
                        research += decoded('research_results', cur.fetchall())
                    else:
                        research += decoded('research_results', [(match,)])
                    break
            if not experiments:
                cur.execute('SELECT '+column+' FROM research_results ORDER BY id DESC LIMIT 30')
                research = decoded('research_results',cur.fetchall())
        for e in experiments:
            for trial in e.get('trials', []):
                key = f"{e['symbol']}:{trial['family']}:{trial['fast']}:{trial['slow']}"
                if key in rows:
                    rows[key]['evaluations'].setdefault(e['period'], {
                        'asof': e['asof'], 'trial': trial,
                        'evaluation_version': e.get('evaluation_version'),
                        'data_fingerprint': e.get('data_fingerprint'),
                        'holdout_start': e.get('holdout_start'),
                        'data_coverage': e.get('data_coverage'),
                        'selected': key == e['selected'], 'out_of_sample': trial.get('out_of_sample')})
        for result in research:
            key, period = result.get('strategy_key'), result.get('period')
            if key in rows and period:
                entry = rows[key]['evaluations'].setdefault(period, {'asof': result.get('asof')})
                # Never attach an older holdout to a newer training-only comparison.
                same_data = (not entry.get('data_fingerprint') or
                             entry.get('data_fingerprint') == result.get('data_fingerprint'))
                same_version = (not entry.get('evaluation_version') or
                                entry.get('evaluation_version') == result.get('evaluation_version'))
                if entry.get('asof') == result.get('asof') and same_data and same_version:
                    entry['result'] = result
                    entry['out_of_sample'] = result.get('out_of_sample')
        for forward in self.shadow_leaders(limit=500):
            if forward['key'] in rows:
                rows[forward['key']]['forward'] = forward
        return list(rows.values())

    def latest_research_for(self, key):
        mark = '%s' if self.host else '?'
        with self.connect() as db:
            cur = db.cursor()
            cur.execute('SELECT result_json FROM research_results WHERE strategy_key='+mark+
                        ' ORDER BY id DESC LIMIT 1',(key,))
            row = cur.fetchone()
            return self._whole(cur, row[0]) if row else None

    def _stored(self, key, slot, sql, text):
        """One row about one stored key, from memory while nothing has written that key since."""
        where=kept.place(self._place())
        reading=getattr(getattr(self,'_read_session',None),'db',None)
        asof=self._read_session.asof if reading is not None else where.commits
        # Inside one transaction its own unsaved write comes first, and is not kept.
        unsaved=key in getattr(reading,'midas_touched',())
        if not unsaved:
            found,value=where.read(key,slot,asof)
            if found:return value
        with self.connect() as db:
            cur=db.cursor()
            cur.execute(sql+('%s' if self.host else '?'),(key,))
            row=cur.fetchone()
        value=text(row) if row else None
        if not unsaved and getattr(cur,'midas_watched',False):where.keep(key,slot,value,asof)
        return value

    def get_state(self, key):
        value=self._stored(key,'value','SELECT value_json FROM engine_state WHERE state_key=',
                           lambda row:row[0] if isinstance(row[0],(str,bytes)) else json.dumps(row[0]))
        return _decoded(value) if value is not None else None

    def state_fields(self, key, *names):
        """A few top-level fields of one stored value, read without moving the value. None if the key is absent.

        The scheduler asks every five minutes whether anything is new. A working state is close to a
        megabyte, and the database counts every kilobyte it sends against a monthly allowance.
        """
        if not names or not all(n.isidentifier() for n in names):raise ValueError('Invalid field name')
        mark='%s' if self.host else '?'
        read=(lambda n:f"JSON_EXTRACT(value_json,'$.{n}')") if self.host else (lambda n:f"json_quote(json_extract(value_json,'$.{n}'))")
        packed="JSON_CONTAINS_PATH(value_json,'one','$._audit_zlib_v1')" if self.host else "json_type(value_json,'$._audit_zlib_v1') IS NOT NULL"
        text=self._stored(key,names,'SELECT '+', '.join([packed,*map(read,names)])+' FROM engine_state WHERE state_key=',
                          lambda row:json.dumps([bool(row[0]),*(v.decode() if isinstance(v,bytes) else v for v in row[1:])]))
        if text is None:return None
        row=json.loads(text)
        if row[0]:  # Packed: a field may only exist inside the archive.
            value=self.get_state(key)
            return {n:value.get(n) for n in names}
        return {n:json.loads(v) if isinstance(v,(str,bytes)) else v for n,v in zip(names,row[1:])}

    def newest_key(self, prefix):
        """The last stored key under a prefix whose keys sort by date."""
        mark='%s' if self.host else '?'
        with self.connect() as db:
            cur=db.cursor()
            cur.execute('SELECT MAX(state_key) FROM engine_state WHERE state_key>='+mark+' AND state_key<'+mark,(prefix,prefix[:-1]+chr(ord(prefix[-1])+1)))
            row=cur.fetchone()
        return row[0] if row else None

    def set_state(self, key, value):
        payload = json.dumps(value, allow_nan=False)
        with self.connect() as db:
            cur = db.cursor()
            if self.host:
                cur.execute('INSERT INTO engine_state(state_key,value_json) VALUES(%s,%s) '+
                            'ON DUPLICATE KEY UPDATE value_json=VALUES(value_json)',(key,payload))
            else:
                cur.execute('INSERT INTO engine_state(state_key,value_json) VALUES(?,?) '+
                            'ON CONFLICT(state_key) DO UPDATE SET value_json=excluded.value_json',
                            (key,payload))

    def commit_quant_open(self,expected_session,journal):
        """Atomic opening journal under the same family row lock as close."""
        from .experimental_funds import primary_digest,OPEN_KEY
        if journal.get('previous_session')!=expected_session or journal['session']<=expected_session:
            raise ValueError('invalid opening journal')
        mark='%s' if self.host else '?'
        with self.connect() as db:
            cur=db.cursor()
            if not self.host:cur.execute('BEGIN IMMEDIATE')
            cur.execute('SELECT value_json FROM engine_state WHERE state_key='+mark+(' FOR UPDATE' if self.host else ''),('simulation:family:v2:quant',))
            row=cur.fetchone()
            if not row:return False
            state=_decoded(row[0])
            if state.get('last_session')!=expected_session or primary_digest(state['primary'])!=journal['base_digest']:return False
            verb='INSERT IGNORE' if self.host else 'INSERT OR IGNORE'
            cur.execute(verb+' INTO engine_state(state_key,value_json) VALUES('+mark+','+mark+')',(OPEN_KEY+journal['session'],json.dumps(journal,allow_nan=False,separators=(',',':'))))
            return cur.rowcount==1

    def commit_fund_session(self, family, expected_session, state, snapshot):
        """CAS under the family row lock; current state + immutable journal are atomic."""
        if family not in ('alternative','quant') or state.get('family')!=family or snapshot.get('family')!=family:
            raise ValueError('unknown simulation family')
        session=state['last_session']
        if snapshot.get('session')!=session or (expected_session and session<=expected_session):
            raise ValueError('invalid simulation session transition')
        key='simulation:family:v2:'+family
        journal='simulation:session:v2:'+family+':'+session
        mark='%s' if self.host else '?'
        current=_state_json(state,('family','last_session'))
        recorded=_state_json(snapshot,('family','session'))
        with self.connect() as db:
            cur=db.cursor()
            if not self.host:cur.execute('BEGIN IMMEDIATE')
            cur.execute('SELECT value_json FROM engine_state WHERE state_key='+mark+
                        (' FOR UPDATE' if self.host else ''),(key,))
            row=cur.fetchone()
            if not row or _decoded(row[0]).get('last_session')!=expected_session:return False
            if family=='quant':
                cur.execute('SELECT value_json FROM engine_state WHERE state_key='+mark,('simulation:open:v1:quant:'+session,))
                opened=cur.fetchone()
                if opened:
                    from .experimental_funds import primary_digest
                    opening=_decoded(opened[0]);base=_decoded(row[0])
                    if opening.get('base_digest')==primary_digest(base['primary']) and not snapshot.get('opening_observation'):
                        raise RuntimeError('Opening journal committed concurrently; retry close')
            cur.execute('INSERT INTO engine_state(state_key,value_json) VALUES('+mark+','+mark+')',(journal,recorded))
            cur.execute('UPDATE engine_state SET value_json='+mark+' WHERE state_key='+mark,(current,key))
        return True

    def commit_contract_score_session(self, expected_session, state, snapshot):
        """Atomic current research state + immutable early-disclosure journal."""
        from .contract_information import KEY,JOURNAL,VERSION
        session=state.get('last_session')
        if state.get('version')!=VERSION or snapshot.get('version')!=VERSION or not session or snapshot.get('session')!=session or (expected_session and session<=expected_session):
            raise ValueError('invalid disclosure scoring transition')
        mark='%s' if self.host else '?'
        current=json.dumps(state,allow_nan=False,separators=(',',':'))
        recorded=json.dumps(snapshot,allow_nan=False,separators=(',',':'))
        with self.connect() as db:
            cur=db.cursor()
            if not self.host:cur.execute('BEGIN IMMEDIATE')
            cur.execute('SELECT value_json FROM engine_state WHERE state_key='+mark+
                        (' FOR UPDATE' if self.host else ''),(KEY,))
            row=cur.fetchone()
            if not row or _decoded(row[0]).get('last_session')!=expected_session:return False
            cur.execute('INSERT INTO engine_state(state_key,value_json) VALUES('+mark+','+mark+')',(JOURNAL+session,recorded))
            cur.execute('UPDATE engine_state SET value_json='+mark+' WHERE state_key='+mark,(current,KEY))
        return True

    def fixed_trend_decision(self,symbol,session,now):
        """Read the single persisted prospective trend 20/80 observation."""
        from zoneinfo import ZoneInfo
        from math import isfinite
        if symbol not in ('SPY','QQQ','IWM','TLT','GLD'):return None
        mark='%s' if self.host else '?'
        with self.connect() as db:
            cur=db.cursor()
            cur.execute('SELECT bar_time,signal,created_at FROM strategy_shadows WHERE strategy_key='+mark+
                        " AND evidence_policy='delayed-v3' AND bar_time >= "+mark+' AND bar_time < '+mark+
                        ' ORDER BY bar_time LIMIT 2',(symbol+':trend:20:80',session,session+'~'))
            rows=cur.fetchall()
        if len(rows)!=1:return None
        bar,signal,stamp=rows[0]
        try:
            created=stamp if isinstance(stamp,datetime) else datetime.fromisoformat(stamp)
            if created.tzinfo is None:created=created.replace(tzinfo=timezone.utc)
            local=created.astimezone(ZoneInfo('America/New_York'))
            value=float(signal)
            if (str(bar)[:10]!=session or str(local.date())!=session or (local.hour,local.minute)<(16,30)
                    or created>now or not isfinite(value) or value not in (0.,1.)):return None
        except (TypeError,ValueError):return None
        return {'signal':value,'observed_at':created.isoformat(),'bar_time':bar}

    def compare_vintage_pointer(self, key, expected_digest, value):
        """Atomically activate a reviewed research artifact, never a paper flag."""
        if not key.startswith('vintage-active:'):
            raise ValueError('Only research vintage pointers may use this operation')
        payload = json.dumps(value, allow_nan=False)
        mark = '%s' if self.host else '?'
        with self.connect() as db:
            cur = db.cursor()
            if expected_digest is None:
                verb = 'INSERT IGNORE' if self.host else 'INSERT OR IGNORE'
                cur.execute(verb+' INTO engine_state(state_key,value_json) VALUES('+mark+','+mark+')', (key,payload))
            else:
                field = "JSON_EXTRACT(value_json,'$.model_digest')"
                if self.host:
                    field = 'JSON_UNQUOTE('+field+')'
                cur.execute('UPDATE engine_state SET value_json='+mark+' WHERE state_key='+mark+
                            ' AND '+field+'='+mark,(payload,key,expected_digest))
            return cur.rowcount == 1

    def claim_paper_intent(self, client_id, symbol, side, qty):
        """Once only, even after ambiguous broker failures."""
        mark = '%s' if self.host else '?'
        with self.connect() as db:
            cur = db.cursor()
            sql = ('INSERT IGNORE' if self.host else 'INSERT OR IGNORE') + \
                  ' INTO paper_intents(client_id,symbol,side,qty,status,created_at) VALUES (' + \
                  ','.join([mark]*6) + ')'
            cur.execute(sql,(client_id,symbol,side,float(qty),'pending',_utc_naive().isoformat()))
            return cur.rowcount == 1

    def complete_paper_intent(self, client_id, broker_id, status):
        mark = '%s' if self.host else '?'
        with self.connect() as db:
            db.cursor().execute('UPDATE paper_intents SET broker_id='+mark+', status='+mark+
                                ' WHERE client_id='+mark,(broker_id,status,client_id))

    def get_paper_position(self, symbol):
        mark = '%s' if self.host else '?'
        with self.connect() as db:
            cur = db.cursor()
            cur.execute('SELECT qty,strategy_key FROM paper_positions WHERE symbol='+mark,(symbol,))
            row = cur.fetchone()
        return {'qty':float(row[0]),'strategy_key':row[1]} if row and float(row[0])>0 else None

    def save_paper_position(self, symbol, qty, key):
        mark = '%s' if self.host else '?'
        with self.connect() as db:
            cur = db.cursor()
            vals=(symbol,float(qty),key,_utc_naive().isoformat())
            if self.host:
                cur.execute('INSERT INTO paper_positions(symbol,qty,strategy_key,updated_at) '+
                            'VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE '+
                            'qty=VALUES(qty),strategy_key=VALUES(strategy_key),'+
                            'updated_at=VALUES(updated_at)',vals)
            else:
                cur.execute('INSERT INTO paper_positions(symbol,qty,strategy_key,updated_at) '+
                            'VALUES (?,?,?,?) ON CONFLICT(symbol) DO UPDATE SET '+
                            'qty=excluded.qty,strategy_key=excluded.strategy_key,'+
                            'updated_at=excluded.updated_at',vals)


    def paper_positions(self):
        with self.connect() as db:
            cur = db.cursor()
            cur.execute('SELECT symbol,qty,strategy_key FROM paper_positions WHERE qty > 0')
            rows = cur.fetchall()
        return [{'symbol':r[0],'qty':float(r[1]),'strategy_key':r[2]} for r in rows]




    def commit_v5(self, key, expected_session, state, journal_key, journal):
        """CAS for v5 research state plus its immutable session journal."""
        if not key.startswith('v5:') or not journal_key.startswith('v5:'):
            raise ValueError('v5 commits may only touch v5 keys')
        session=state.get('last_session')
        if not session or journal.get('session')!=session or (expected_session and session<=expected_session):
            raise ValueError('invalid v5 session transition')
        mark='%s' if self.host else '?'
        current=json.dumps(state,allow_nan=False,separators=(',',':'))
        recorded=json.dumps(journal,allow_nan=False,separators=(',',':'))
        with self.connect() as db:
            cur=db.cursor()
            if not self.host:cur.execute('BEGIN IMMEDIATE')
            cur.execute('SELECT value_json FROM engine_state WHERE state_key='+mark+
                        (' FOR UPDATE' if self.host else ''),(key,))
            row=cur.fetchone()
            if not row or _decoded(row[0]).get('last_session')!=expected_session:return False
            cur.execute('INSERT INTO engine_state(state_key,value_json) VALUES('+mark+','+mark+')',(journal_key,recorded))
            cur.execute('UPDATE engine_state SET value_json='+mark+' WHERE state_key='+mark,(current,key))
        return True

    def state_once(self, key, value):
        """Immutable insert for frozen model artifacts and forward events."""
        payload=json.dumps(value,allow_nan=False)
        with self.connect() as db:
            cur=db.cursor()
            cur.execute(('INSERT IGNORE INTO engine_state(state_key,value_json) VALUES(%s,%s)'
                         if self.host else
                         'INSERT OR IGNORE INTO engine_state(state_key,value_json) VALUES(?,?)'),
                        (key,payload))
            return cur.rowcount==1

    def state_prefix(self, prefix, limit=1000):
        if '%' in prefix or '_' in prefix:
            raise ValueError('Wildcard state prefix not allowed')
        mark='%s' if self.host else '?'
        with self.connect() as db:
            cur=db.cursor()
            cur.execute('SELECT value_json FROM engine_state WHERE state_key LIKE '+mark+
                        ' ORDER BY state_key DESC LIMIT '+str(max(1,min(1000,int(limit)))),(prefix+'%',))
            return [_decoded(r[0]) for r in cur.fetchall()]

    def paper_intents(self):
        with self.connect() as db:
            cur=db.cursor()
            cur.execute('SELECT client_id,symbol,side,qty,broker_id,status FROM paper_intents ORDER BY created_at LIMIT 1001')
            rows=cur.fetchall()
        if len(rows)>1000:
            raise ValueError('Paper intent reconciliation capacity exceeded')
        return [dict(zip(('client_id','symbol','side','qty','broker_id','status'),r)) for r in rows]

    def advance_paper_peak(self, equity):
        """Monotonic high-water update across concurrent workers."""
        self.state_once('paper-sleeve:high-water',{'equity':1000.})
        mark='%s' if self.host else '?'
        with self.connect() as db:
            cur=db.cursor()
            if not self.host:cur.execute('BEGIN IMMEDIATE')
            cur.execute('SELECT value_json FROM engine_state WHERE state_key='+mark+
                        (' FOR UPDATE' if self.host else ''),('paper-sleeve:high-water',))
            prior=_decoded(cur.fetchone()[0])
            peak=max(1000.,float(equity),float(prior['equity']))
            cur.execute('UPDATE engine_state SET value_json='+mark+' WHERE state_key='+mark,
                        (json.dumps({'equity':peak},allow_nan=False),'paper-sleeve:high-water'))
            return peak
