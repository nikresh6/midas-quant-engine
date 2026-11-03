"""Read-only production preflight; never instantiate Storage (which runs DDL).

Credentials: explicit local env file or process environment. Export is opt-in,
private, bounded and consistent across tables. No data is written to TiDB.
TiDB's READ ONLY syntax alone does not enforce read-only: this script restricts
all issued SQL to fixed SELECT/SHOW/EXPLAIN plus BEGIN/ROLLBACK.
"""
import argparse,datetime,decimal,gzip,hashlib,json,os,re,ssl,time
from pathlib import Path
import pymysql


def read_config(path=None):
    env=dict(os.environ)
    if path:
        for line in Path(path).read_text().splitlines():
            if not line.strip() or line.lstrip().startswith('#'):continue
            key,value=line.split('=',1)
            if key.startswith('TIDB_'):env[key]=value.strip().strip('\"\'')
    return dict(host=env['TIDB_HOST'],port=int(env.get('TIDB_PORT','4000')),user=env['TIDB_USER'],
                password=env['TIDB_PASSWORD'],database=env.get('TIDB_DATABASE','midas'),
                ssl=ssl.create_default_context(),connect_timeout=10,read_timeout=30,write_timeout=10,autocommit=False)


def safe_execute(cur,sql,args=None):
    if not re.match(r'^(SELECT|SHOW|EXPLAIN SELECT|START TRANSACTION WITH CONSISTENT SNAPSHOT|ROLLBACK)\b',sql,re.I) or ';' in sql or re.search(r'\b(INTO OUTFILE|INTO DUMPFILE|FOR UPDATE)\b',sql,re.I):
        raise ValueError('Read-only audit rejected SQL')
    return cur.execute(sql,args)


def encode(value):
    if isinstance(value,(datetime.datetime,datetime.date,datetime.time,decimal.Decimal)):return str(value)
    if isinstance(value,bytes):raise ValueError('Binary export requires explicit typed encoding')
    raise TypeError(type(value).__name__)


def main():
    p=argparse.ArgumentParser();p.add_argument('--env-file');p.add_argument('--output',required=True)
    p.add_argument('--backup-dir');p.add_argument('--max-backup-mb',type=int,default=200);args=p.parse_args()
    report={'checked_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'scope':'Live TiDB read-only SQL; no migrations or production writes', 'tables':{},'queries':{}}
    cfg=read_config(args.env_file);db=pymysql.connect(**cfg);started=time.monotonic()
    backup=Path(args.backup_dir) if args.backup_dir else None
    if backup:
        backup.mkdir(parents=True,exist_ok=False,mode=0o700)
    try:
        with db.cursor() as cur:
            safe_execute(cur,'SELECT VERSION(), DATABASE()');report['version'],report['database']=cur.fetchone()
            safe_execute(cur,"SHOW STATUS LIKE 'Ssl_cipher'");report['tls_cipher']=cur.fetchone()[1]
            safe_execute(cur,'SELECT table_name,table_rows,data_length,index_length FROM information_schema.tables WHERE table_schema=DATABASE() AND table_type=\'BASE TABLE\' ORDER BY table_name')
            tables=cur.fetchall();report['estimated_bytes']=sum(int(r[2] or 0)+int(r[3] or 0) for r in tables)
            report['usage_method']='information_schema estimate, not provider billed usage or quota'
            safe_execute(cur,'START TRANSACTION WITH CONSISTENT SNAPSHOT')
            safe_execute(cur,'SELECT @@tidb_current_ts');report['snapshot_tso']=str(cur.fetchone()[0])
            total=0
            for table,estimate,data_size,index_size in tables:
                if not re.fullmatch(r'[A-Za-z0-9_]+',table):raise ValueError('Unexpected identifier')
                safe_execute(cur,f'SHOW CREATE TABLE `{table}`');ddl=cur.fetchone()[1]
                safe_execute(cur,f'SHOW COLUMNS FROM `{table}`');columns=[list(r) for r in cur.fetchall()]
                safe_execute(cur,f'SHOW INDEX FROM `{table}`');indexes=[list(r) for r in cur.fetchall()]
                t=time.monotonic();safe_execute(cur,f'SELECT COUNT(*) FROM `{table}`');count=cur.fetchone()[0]
                item={'rows':count,'estimated_rows':estimate,'count_seconds':round(time.monotonic()-t,4),'data_bytes':data_size,'index_bytes':index_size,'columns':columns,'indexes':indexes,'ddl':ddl}
                if backup:
                    file=backup/(table+'.jsonl.gz');digest=hashlib.sha256();n=0
                    with gzip.open(file,'xb') as f:
                        file.chmod(0o600)
                        with db.cursor(pymysql.cursors.SSCursor) as stream:
                            safe_execute(stream,f'SELECT * FROM `{table}`')
                            for row in stream:
                                raw=(json.dumps(row,default=encode,separators=(',',':'),allow_nan=False)+'\n').encode();total+=len(raw)
                                if total>args.max_backup_mb*1_000_000 or time.monotonic()-started>240:raise RuntimeError('Bounded export exceeded size or 240-second limit; discard incomplete backup')
                                f.write(raw);digest.update(raw);n+=1
                    if n!=count:raise RuntimeError('Snapshot count mismatch')
                    item.update(backup_rows=n,sha256=digest.hexdigest(),archive_sha256=hashlib.sha256(file.read_bytes()).hexdigest(),archive_bytes=file.stat().st_size)
                report['tables'][table]=item
            for name,sql in {
                'recent_research':'SELECT result_json FROM research_results ORDER BY id DESC LIMIT 20',
                'recent_experiments':'SELECT experiment_json FROM research_experiments ORDER BY created_at DESC LIMIT 15',
                'recent_jobs':'SELECT job_key,status,started_at FROM research_jobs ORDER BY started_at DESC LIMIT 30',
                'state_lookup':"SELECT value_json FROM engine_state WHERE state_key='scheduler_heartbeat'",
                'strategy_history':"SELECT result_json FROM research_results WHERE strategy_key='SPY:trend:20:80' ORDER BY id DESC LIMIT 1",
            }.items():
                safe_execute(cur,'EXPLAIN '+sql);plan=cur.fetchall()
                t=time.monotonic();safe_execute(cur,sql);rows=cur.fetchall()
                report['queries'][name]={'seconds':round(time.monotonic()-t,4),'rows':len(rows),'explain':plan}
            safe_execute(cur,'ROLLBACK')
        report['elapsed_seconds']=round(time.monotonic()-started,3)
        if backup:
            report['backup_bytes']=total
            manifest=backup/'manifest.json';manifest.write_text(json.dumps(report,default=encode,indent=2));manifest.chmod(0o600)
            report['backup_manifest_sha256']=hashlib.sha256(manifest.read_bytes()).hexdigest()
        Path(args.output).write_text(json.dumps(report,default=encode,indent=2))
        print(json.dumps({'version':report['version'],'tls':bool(report['tls_cipher']),'estimated_bytes':report['estimated_bytes'],'rows':{t:v['rows'] for t,v in report['tables'].items()},'backup_bytes':report.get('backup_bytes'),'elapsed_seconds':report['elapsed_seconds']}))
    finally:db.rollback();db.close()

if __name__=='__main__':main()
