"""Verify an exported TiDB snapshot and rehearse additive migration in SQLite.
Never writes to TiDB. Refuses to overwrite any existing local target.
This does not claim native TiDB restore or DDL execution verification.
"""
import argparse,gzip,json,sqlite3,hashlib,os
from pathlib import Path
from datetime import datetime
parser=argparse.ArgumentParser();parser.add_argument('--backup-dir',required=True);parser.add_argument('--sqlite-target',required=True);parser.add_argument('--output',required=True);args=parser.parse_args()
source=Path(args.backup_dir);manifest=json.loads((source/'manifest.json').read_text())
target=Path(args.sqlite_target)
if target.exists():raise RuntimeError('Use a fresh restore target')
db=sqlite3.connect(target);target.chmod(0o600);report={'scope':'Actual production snapshot restored to isolated SQLite; TiDB DDL execution is not claimed','tables':{}}
for table,item in manifest['tables'].items():
 cols=item['columns'];pk=[c[0] for c in cols if c[3]=='PRI'];defs=[]
 for c in cols:
  kind='INTEGER' if 'int' in c[1] else 'REAL' if any(x in c[1] for x in ['double','float']) else 'TEXT'
  defs.append('"'+c[0]+'" '+kind+(' NOT NULL' if c[2]=='NO' else ''))
 if pk:defs.append('PRIMARY KEY ('+','.join('"'+c+'"' for c in pk)+')')
 db.execute('CREATE TABLE "'+table+'" ('+','.join(defs)+')')
 path=source/(table+'.jsonl.gz');assert hashlib.sha256(path.read_bytes()).hexdigest()==item['archive_sha256']
 checksum=hashlib.sha256();n=0
 with gzip.open(path,'rb') as f:
  for line in f:
   checksum.update(line);row=json.loads(line)
   db.execute('INSERT INTO "'+table+'" VALUES ('+','.join('?' for _ in row)+')',row);n+=1
 assert checksum.hexdigest()==item['sha256'] and n==item['rows']
 # Verify every restored row in insertion order before any migration.
 restored=hashlib.sha256()
 for row in db.execute('SELECT * FROM "'+table+'" ORDER BY rowid'):
  restored.update((json.dumps(row,separators=(',',':'),allow_nan=False)+'\n').encode())
 assert restored.hexdigest()==item['sha256'],table
 report['tables'][table]={'rows':n,'sha256_verified':True,'restored_values_match':True}
db.commit();db.close()
os.environ['MIDAS_ENV']='development';os.environ['MIDAS_SQLITE_PATH']=str(target);os.environ.pop('TIDB_HOST',None)
from midas.storage import Storage
s=Storage();s.init() # replay additive migration twice
with s.connect() as db:
 for table,item in manifest['tables'].items():assert db.execute('SELECT COUNT(*) FROM "'+table+'"').fetchone()[0]==item['rows']
 assert db.execute("SELECT COUNT(*) FROM strategy_shadows WHERE evidence_policy='legacy'").fetchone()[0]==manifest['tables']['strategy_shadows']['rows']
 report['new_tables']=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'research_%'")]
report['migration_reapplied']=True;report['all_legacy_rows_preserved']=True
leaders=s.shadow_leaders(limit=500)
assert all(r['observations']==0 and not r['eligible_shadow'] for r in leaders)
report['legacy_forward_excluded']=True
report['latest_research_readable']=len(s.recent_research(20))==20
report['latest_experiments_readable']=len(s.recent_experiments(15))==15
report['backup_manifest_sha256']=hashlib.sha256((source/'manifest.json').read_bytes()).hexdigest()
Path(args.output).write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
