"""Bounded SQL storage, summary-only writes. TiDB via MySQL-compatible TLS driver.

Local sqlite is for development only, never a production fallback if TiDB fails.
"""
import os, json, sqlite3, time, ssl
from datetime import datetime,timezone
from contextlib import contextmanager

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
SQLITE_JOBS_SCHEMA = """CREATE TABLE IF NOT EXISTS research_jobs (
 job_key TEXT PRIMARY KEY, status TEXT NOT NULL, started_at TEXT NOT NULL,
 attempts INTEGER NOT NULL DEFAULT 1, result_json TEXT
)"""

def _utc_naive():
    return datetime.now(timezone.utc).replace(tzinfo=None)

def _decoded(value):
    if value is None: return None
    return json.loads(value) if isinstance(value, (str, bytes)) else value

class Storage:
    def __init__(self):
        self.host = os.getenv('TIDB_HOST')
        if self.host:
            try: import pymysql
            except ImportError as e: raise RuntimeError('Install PyMySQL for TiDB') from e
            self.mysql = pymysql
            self.config = {'host':self.host,'port':int(os.getenv('TIDB_PORT','4000')),
                           'user':os.environ['TIDB_USER'],'password':os.environ['TIDB_PASSWORD'],
                           'database':os.getenv('TIDB_DATABASE','test'),
                           'ssl':ssl.create_default_context(),'connect_timeout':10,
                           'read_timeout':15, 'write_timeout':15, 'autocommit':False}
        else:
            if os.getenv('MIDAS_ENV') == 'production':
                raise RuntimeError('Production requires TiDB, will not silently use ephemeral SQLite')
            self.path = os.getenv('MIDAS_SQLITE_PATH','/tmp/midas-dev.sqlite3')
        self.init()

    @contextmanager
    def connect(self):
        db = self.mysql.connect(**self.config) if self.host else sqlite3.connect(self.path,timeout=10)
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def init(self):
        with self.connect() as db:
            cur=db.cursor()
            if self.host:
                for statement in MYSQL_SCHEMA:cur.execute(statement)
                cur.execute(MYSQL_JOBS_SCHEMA)
            else:
                cur.executescript(SQLITE_SCHEMA)
                cur.execute(SQLITE_JOBS_SCHEMA)

    def add_research(self,result):
        payload = json.dumps(result,separators=(',',':'),allow_nan=False)
        now = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(timespec='microseconds')
        with self.connect() as db:
            db.cursor().execute('INSERT INTO research_results(created_at,strategy_key,result_json) VALUES ('+
                ('%s,%s,%s' if self.host else '?,?,?')+')',(now,result['name'],payload))

    def recent_research(self,limit=25):
        with self.connect() as db:
            cur=db.cursor()
            cur.execute('SELECT result_json FROM research_results ORDER BY id DESC LIMIT '+str(int(min(limit,50))))
            rows=cur.fetchall()
        return [json.loads(r[0]) if isinstance(r[0],str) else r[0] for r in rows]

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
                if status == 'completed' or attempts >= 3 or (now - started).total_seconds() < 1800:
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

    def recent_jobs(self, limit=8):
        with self.connect() as db:
            cur = db.cursor()
            cur.execute('SELECT job_key,status,started_at,attempts,result_json FROM research_jobs '+
                        'ORDER BY started_at DESC LIMIT '+str(min(30, max(1,int(limit)))))
            rows = cur.fetchall()
        return [{'key':r[0], 'status':r[1], 'started_at':str(r[2]),
                 'attempts':r[3], 'result':_decoded(r[4])} for r in rows]
