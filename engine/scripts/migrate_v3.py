"""Print the migration plan, or explicitly apply the additive local/approved DDL.

Never run --apply against production before the user's release approval.
Credentials come exclusively from existing environment configuration.
"""
import argparse,json
from midas.research_store import schema
p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');args=p.parse_args()
if args.apply:
    from midas.storage import Storage
    s=Storage();s.ping()
    print(json.dumps({'schema_ready':True,'database':'TiDB' if s.host else 'SQLite'}))
else:
    print('\n\n'.join(schema(True)))
    print("\nAdd strategy_shadows.evidence_policy VARCHAR(32) NOT NULL DEFAULT 'legacy' if absent.")
    print('Add four nonunique lookup indexes idempotently. No rows or columns are removed.')
