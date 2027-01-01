"""Additive v3 SQL, compact immutable evidence and resumable stress tasks."""
import json
from datetime import datetime, timezone
from hashlib import sha256
from .research_pack import pack_evidence, unpack_evidence


def schema(mysql):
    text = 'VARCHAR(180)' if mysql else 'TEXT'
    blob = 'JSON' if mysql else 'TEXT'
    stamp = 'DATETIME(6)' if mysql else 'TEXT'
    return [f'''CREATE TABLE IF NOT EXISTS research_write_keys (write_id {text} PRIMARY KEY)''',
        f'''CREATE TABLE IF NOT EXISTS research_evidence (
        evidence_id {text} PRIMARY KEY, strategy_key {text} NOT NULL,
        period VARCHAR(12) NOT NULL, asof VARCHAR(45) NOT NULL,
        recorded_at {stamp} NOT NULL, summary_json {blob} NOT NULL)''',
        f'''CREATE TABLE IF NOT EXISTS stress_queue (
        task_id {text} PRIMARY KEY, strategy_key {text} NOT NULL,
        created_at {stamp} NOT NULL, status VARCHAR(24) NOT NULL,
        priority INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
        started_at {stamp} NULL, payload_json {blob} NOT NULL)''',
        f'''CREATE TABLE IF NOT EXISTS research_parts (
        part_hash CHAR(64) PRIMARY KEY, body {'MEDIUMBLOB' if mysql else 'BLOB'} NOT NULL)''']


class ResearchStore:
    def init_research_v3(self, cur):
        for statement in schema(bool(self.host)):
            cur.execute(statement)
        # Preserve legacy rows, but never inherit their timing-unverified counts.
        if self.host:
            cur.execute("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='strategy_shadows' AND column_name='evidence_policy'")
            exists=cur.fetchone()[0]
        else:
            cur.execute('PRAGMA table_info(strategy_shadows)')
            exists=any(r[1]=='evidence_policy' for r in cur.fetchall())
        if not exists:
            cur.execute("ALTER TABLE strategy_shadows ADD COLUMN evidence_policy VARCHAR(32) NOT NULL DEFAULT 'legacy'")
        # These indexes are separately idempotent on both SQLite and TiDB.
        indexes = [('research_evidence','idx_v3_evidence_key','strategy_key, period, asof'),
                   ('stress_queue','idx_v3_stress_status','status, created_at, priority'),
                   ('research_experiments','idx_v3_experiment_latest','symbol, period, created_at'),
                   ('research_results','idx_v3_research_key','strategy_key, id')]
        for table,name,columns in indexes:
            if self.host:
                cur.execute('SELECT COUNT(*) FROM information_schema.statistics WHERE table_schema=DATABASE() AND table_name=%s AND index_name=%s',(table,name))
                exists = cur.fetchone()[0]
                if not exists:
                    cur.execute(f'CREATE INDEX {name} ON {table} ({columns})')
            else:
                cur.execute(f'CREATE INDEX IF NOT EXISTS {name} ON {table} ({columns})')

    def record_evidence(self, key, period, asof, fingerprint, summary):
        identity = sha256(f'{key}:{period}:{fingerprint}:{summary["version"]}'.encode()).hexdigest()
        mark = '%s' if self.host else '?'
        sql = ('INSERT IGNORE' if self.host else 'INSERT OR IGNORE') + ' INTO research_evidence VALUES ('+','.join([mark]*6)+')'
        with self.connect() as db:
            cur=db.cursor()
            cur.execute(sql,(identity,key,period,asof,datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),pack_evidence(summary)))
            return cur.rowcount == 1

    def quality_summaries(self):
        with self.connect() as db:
            cur=db.cursor()
            cur.execute('SELECT e.strategy_key,e.evidence_id FROM research_evidence e JOIN '
                        '(SELECT strategy_key,MAX(asof) AS latest FROM research_evidence WHERE period=\'daily\' GROUP BY strategy_key) x '
                        'ON e.strategy_key=x.strategy_key AND e.asof=x.latest WHERE e.period=\'daily\' ORDER BY e.recorded_at DESC LIMIT 1000')
            newest={}
            for key,identity in cur.fetchall():
                newest.setdefault(key,identity)
            from .storage import immutable_rows
            rows=immutable_rows(cur,self._place(),'research_evidence','evidence_id','summary_json',list(newest.values()),'%s' if self.host else '?')
            return {k:unpack_evidence(json.loads(r)) for k,r in zip(newest,rows)}

    def enqueue_stress(self, key, fingerprint, returns, priority=0):
        import numpy as np
        r=np.asarray(returns,dtype=float)
        if r.ndim!=1 or len(r)<90 or len(r)>25000 or not np.isfinite(r).all() or (r<=-1).any():
            raise ValueError('Invalid bounded stress input')
        task=sha256(f'{key}:{fingerprint}:daily-block-v2'.encode()).hexdigest()
        mark='%s' if self.host else '?'
        with self.connect() as db:
            cur=db.cursor()
            # One pending vintage per strategy prevents unbounded daily backlog.
            cur.execute('SELECT task_id FROM stress_queue WHERE strategy_key='+mark+" AND status IN ('pending','running') LIMIT 1",(key,))
            if cur.fetchone():
                return False
            sql=('INSERT IGNORE' if self.host else 'INSERT OR IGNORE')+' INTO stress_queue VALUES ('+','.join([mark]*8)+')'
            cur.execute(sql,(task,key,datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),'pending',int(priority),0,None,
                            json.dumps({'returns':r.tolist(),'fingerprint':fingerprint,'scope':'training_research_only','simulations':10000},allow_nan=False)))
            return cur.rowcount==1

    def claim_stress(self):
        from datetime import timedelta
        mark='%s' if self.host else '?'
        now=datetime.now(timezone.utc).replace(tzinfo=None)
        with self.connect() as db:
            cur=db.cursor()
            if not self.host:
                cur.execute('BEGIN IMMEDIATE')
            # Reclaim interrupted jobs, bounded by three attempts.
            cur.execute("UPDATE stress_queue SET status='pending' WHERE status='running' AND attempts<3 AND started_at<"+mark,((now-timedelta(minutes=30)).isoformat(),))
            cur.execute("UPDATE stress_queue SET status='failed' WHERE status='running' AND attempts>=3 AND started_at<"+mark,((now-timedelta(minutes=30)).isoformat(),))
            cur.execute("SELECT task_id,strategy_key,payload_json,attempts FROM stress_queue WHERE status='pending' AND attempts<3 ORDER BY DATE(created_at),priority DESC,created_at,task_id LIMIT 1"+(' FOR UPDATE' if self.host else ''))
            row=cur.fetchone()
            if not row:
                return None
            cur.execute("UPDATE stress_queue SET status='running',started_at="+mark+',attempts=attempts+1 WHERE task_id='+mark,(now.isoformat(),row[0]))
            return {'task_id':row[0],'strategy_key':row[1],'attempt':row[3]+1,
                    'payload':json.loads(row[2]) if isinstance(row[2],str) else row[2]}

    def finish_stress(self, task, summary=None, error=None):
        mark='%s' if self.host else '?'
        payload={k:v for k,v in task['payload'].items() if k!='returns'}
        payload.update(result=summary,error=error,finished_at=datetime.now(timezone.utc).isoformat())
        with self.connect() as db:
            cur=db.cursor()
            cur.execute('UPDATE stress_queue SET status='+mark+',payload_json='+mark+' WHERE task_id='+mark+
                        " AND status='running' AND attempts="+mark,
                        ('failed' if error else 'completed',json.dumps(payload,allow_nan=False),task['task_id'],task['attempt']))
            return cur.rowcount == 1

    def stress_counts(self):
        with self.connect() as db:
            cur=db.cursor()
            cur.execute('SELECT status,COUNT(*) FROM stress_queue GROUP BY status')
            return dict(cur.fetchall())

    def stress_status(self):
        with self.connect() as db:
            cur=db.cursor()
            cur.execute('SELECT status,COUNT(*) FROM stress_queue GROUP BY status')
            counts=dict(cur.fetchall())
            cur.execute("SELECT strategy_key,status,created_at,payload_json FROM stress_queue ORDER BY CASE WHEN status IN ('pending','running') THEN 0 ELSE 1 END,created_at DESC LIMIT 500")
            rows=cur.fetchall()
        return {'counts':counts,'tasks':[{'strategy_key':k,'status':s,'created_at':str(t),
                                         **{a:b for a,b in (json.loads(v) if isinstance(v,str) else v).items() if a!='returns'}} for k,s,t,v in rows],
                'qualification_validation':'Separate; no untouched qualification is asserted',
                'scenarios_are_independent_observations':False}

    def resource_usage(self):
        with self.connect() as db:
            cur=db.cursor()
            if self.host:
                cur.execute('SELECT COALESCE(SUM(data_length+index_length),0) FROM information_schema.tables WHERE table_schema=DATABASE()')
                estimated=cur.fetchone()[0]
                # TiDB table statistics can be stale by orders of magnitude.
                # Keep the metadata estimate separate from verified storage size.
                return {'bytes':None,'estimated_bytes':int(estimated),
                        'method':'Unverified information_schema estimate; provider storage unavailable',
                        'provider_quota':None}
            pages=cur.execute('PRAGMA page_count').fetchone()[0]
            size=cur.execute('PRAGMA page_size').fetchone()[0]
            return {'bytes':pages*size,'method':'local SQLite pages; not TiDB usage','provider_quota':None}
