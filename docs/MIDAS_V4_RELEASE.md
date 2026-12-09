# MiDAS 4.0 release checklist

Scope: existing PR #41, branch midas/v4-evidence-engine, existing Render and Netlify only. Phase 00-07 are cumulative. No broker orders or automatic promotion are authorized.

## Before production
- Require green regression, Next build and local synthetic browser checks on the exact final branch head. Review PR #39 inheritance, main and current production deploy IDs. Never merge an unverified head.
- Refresh a private consistent TiDB backup and verify a restore into a separate SQLite target using engine/scripts/tidb_readonly.py and engine/scripts/verify_backup_local.py. Do not publish the backup, credential values or account records. Do not run production destructive migrations. V4 uses additive versioned state keys and preserves the old state; check the actual production schema and backup.
- Confirm existing Render paper flags both false, no execution approval, configured SEC contact, scheduler and Alpaca PAPER read access. Optional FMP key is not required. No paid service is required for baseline.
- Confirm owner authorizes final SHA and available Netlify credits. Keep the original dashboard password/API token and origin. Do not use Vercel or preview deployments.

## Coordinated release
- Record prior Render and Netlify publish IDs. Render auto-deploys main; use one coordinated merge with skip markers if separate backend-first deployment is available. Do not trigger duplicate deploys. Confirm actual live Render SHA and authenticated overview/storage readiness before the single Netlify publication. If credit limit prevents frontend release, report that rather than retrying.
- Verify public health, anonymous 401 for private routes, authenticated overview and session audits, both portfolios, all five fund views, mobile layout, no-store, missing-data states, provider build IDs and exact SHA. Verify existing primary ledger counts/values against pre-release snapshot and paper_execution_enabled false.
- Observe actual scheduled jobs without manufacturing a historical signal, order, trade or session. Check SEC access, USAspending coverage, ETF frozen cohorts and job runtime. Empty/partial/stale source results are distinct. No alpha claim until prospective data matures.

## Stop / recovery
No merge if backup, final checks or coordinated release approval are missing. No extra deploy after failure; retain existing production and diagnose. If backend acceptance fails, do not publish frontend. Application rollback only after review; never delete evidence or revert the production database destructively. Keep broker flags false. Corporate actions remain quarantined and require reviewed reconciliation; genuine alpha and current coverage cannot be established by synthetic tests.

Local browser acceptance sets MIDAS_LOCAL_VALIDATION=true in development only; this suppresses the startup source scan. Production must not use this flag. Browser fixture and all API tests are isolated from genuine market observations.
