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
            else: cur.executescript(SQLITE_SCHEMA)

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
