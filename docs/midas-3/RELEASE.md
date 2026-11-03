# One coordinated research-only release — approval required

Current decision: **hold release** for Render → TiDB connectivity and a strong dashboard password. See [READINESS.md](READINESS.md) for the three blocker categories. Existing draft PR #31 and feature/midas-3-research-overhaul are the sole release vehicle. No merge, deploy, paper activation, production DDL or infrastructure purchase has occurred.

## Before requesting release approval

1. Confirm whether the supplied TiDB password replaced the password currently configured in Render. Direct TLS SQL succeeds, but Render reports OperationalError. Compare TIDB_HOST, TIDB_PORT, TIDB_USER, TIDB_PASSWORD and TIDB_DATABASE privately. If they match, inspect the numeric connection error and TiDB network access policy. Do not assume a password mismatch. Existing Render connector cannot read secrets; the owner must inspect them privately or authorize an appropriate provider session.
2. Approve replacement of only Netlify MIDAS_DASHBOARD_PASSWORD with the privately prepared 43-character random value. Preserve existing scopes and use secret handling where supported; confirm Functions access covers the edge middleware. The current three-character value will intentionally fail the new minimum-strength safeguard. The attempted update did not succeed and automatic approval review blocked the retry. Setting a variable must not trigger a deployment; verify provider behavior first.
3. Prepare any Render variable correction with a documented save-without-deploy option, if available. Do not use a tool that automatically redeploys. If staging cannot be separated, include the credential correction in the single explicitly approved Render release operation. Do not spend a preliminary deployment to test the old version. Require the new backend's healthy SQL reads before publishing Netlify.
4. Review the final PR SHA and CI result. Recheck main, required checks/rulesets and provider publish IDs. Current main has no enforced required checks/rulesets; Vercel's failing check is obsolete, not a required gate. Preserve GitHub Actions validate. Project-scoped Vercel Git disconnection can follow under separate authorization; do not uninstall a shared app or broadly disable checks.
5. Review the backup location and manifest hashes privately. Both paper flags must remain false and no exact-model/account execution approval may be created. Local validation flags must be absent in production.

## Verified backup and recovery boundary

The read-only audit script uses fixed SELECT/SHOW/EXPLAIN and a consistent snapshot, TLS certificate verification, size/time bounds and ROLLBACK. It deliberately avoids Storage, whose initialization runs DDL. The complete snapshot has eight tables and 220,387,452 uncompressed bytes (32,392,087 compressed); it includes 620 research records, 524 experiments, 126 jobs and all 1,065 legacy shadows. The 200 MB first attempt was incomplete and has no completion manifest; do not use it. The successful private directory is work/private/tidb-backup-verified-20261103 relative to the task workspace.

Archive hashes, uncompressed row hashes, counts and every locally restored value passed verification. Additive migration was applied twice to isolated SQLite, retaining history and leaving every legacy stream at zero qualifying sessions. **This does not prove native TiDB DDL or native TiDB restore execution.** Schema/index definitions and compatible SQL were inspected, but native execution is deferred to an approved environment. No paid database is required or provisioned here.

Before the approved migration, make a fresh consistent backup to a new private directory and verify it with a new SQLite target. Run from the repository, with the authorized env-file path kept private:

```sh
python engine/scripts/tidb_readonly.py --env-file "$TIDB_AUDIT_ENV_FILE" --output "$AUDIT_REPORT" --backup-dir "$BACKUP_DIRECTORY" --max-backup-mb 512
PYTHONPATH=engine python engine/scripts/verify_backup_local.py --backup-dir "$BACKUP_DIRECTORY" --sqlite-target "$FRESH_SQLITE_TARGET" --output "$RESTORE_REPORT"
PYTHONPATH=engine python engine/scripts/migrate_v3.py
```

Stop if the export has no manifest, exceeds bounds, has a hash/count mismatch, or differs unexpectedly from the captured schema. Never publish raw rows, broker/account records or credentials. Compare the fresh manifest with the original record counts and explain legitimate intervening research writes.

For native disaster recovery, require a separately authorized existing isolated empty TiDB database first: execute the manifest's SHOW CREATE TABLE DDL there, restore each gzip JSONL file in recorded column order with parameterized INSERTs, and verify exact row values, primary-key sets, counts and archive hashes against the snapshot. Preserve DECIMAL/date strings without float conversion, verify AUTO_INCREMENT is beyond restored IDs, and validate API history reads before any cutover. This native recovery step has **not** been executed and must not overwrite the production database without separate approval. Keep the original production database intact for diagnosis; application rollback is the primary release recovery path.

## Coordinated sequence, only after explicit approval

1. Record the approved SHA, fresh backup manifest SHA-256 and current provider deployment IDs. Merge PR #31 once using both [skip netlify] and [skip render] in the merge/squash message. Verify the skip conditions before merging and freeze further main changes during the window. No Deploy Preview, build hook or branch deployment.
2. Confirm the working database configuration is staged for the existing Render service. Apply the reviewed additive migration using `PYTHONPATH=engine python engine/scripts/migrate_v3.py --apply` with the authorized production environment. It creates research_evidence, stress_queue and research_write_keys, adds four nonunique indexes, and adds strategy_shadows.evidence_policy defaulting to legacy. Capture before/after schemas/counts and require every historical row to remain. Stop on any failure; TiDB DDL is not assumed transactionally reversible. Do not ingest or splice the longer local Yahoo history into production as part of this release.
3. Trigger exactly one Render deployment of the approved merged SHA on srv-db8mhpt9fdbs7390dlf0. Configure an HTTP /health readiness check within this approved change (current check is TCP), without an extra deployment. Keep both paper opt-ins false. Wait for that deploy to become live; require /health 200, authenticated /v1/overview readable, 105 seeds accounted for, current stored histories, disabled paper execution and preserved legacy classification. Confirm actual cohort-specific eligibility: the verified production snapshot has 92 eligible/13 ineligible, while the longer local dataset has 91/14. Do not require fabricated matching counts.
4. Only after backend acceptance, trigger exactly one production Netlify build/deploy for site e344f035-dac1-42e0-a92e-49ebbe12cbe3 from the same SHA. Build base web, command npm run build, publish .next, Node 22, explicit Next adapter and the safe-publication guard. Expect SSR and middleware functions plus CDN assets; never upload raw .next/server. The strong dashboard password and API URL/token must be available at runtime. MIDAS_LOCAL_VALIDATION must be absent.
5. Verify /api/health 200 and current backend version; unauthenticated dashboard/overview 401; authenticated all five pages and all funds; working source links with the repository-access caveat; five distinct twins/returns; accurate unavailable states and fresh timestamps; no-store API responses; overview below the buffered function limit; raw server-file paths 404. Paper execution stays disabled. Capture these as new live-production evidence, separately from local screenshots.
6. Record both provider deploy IDs and the exact shared SHA. Observe the existing five-minute external tick naturally, queue continuation and persistence without manually manufacturing a job, order or forward session. Free Render sleep and CPU limits can delay research; neither ten daily opportunities nor the local benchmark is an uptime guarantee.

The old published frontend currently returns 404; retaining it until atomic Netlify publication does not constitute a healthy fallback. Backend-first sequencing limits incompatibility, and HTTP readiness protects the backend cutover, but zero downtime on a Free service cannot be guaranteed.

## Rollback and stop conditions

If schema application or Render acceptance fails, stop before Netlify publication. If Netlify build/guard fails, leave publication unchanged and diagnose. Do not automatically retry and spend another deployment credit.

An application rollback requires separate explicit approval: deploy the previous recorded backend SHA with working TiDB credentials, keep paper disabled, and retain all additive tables/indexes/evidence columns and research history. Old readers can read the ordinary summary fields; lossless audit payloads remain stored. Never run DROP/TRUNCATE or delete history as a down migration. A password/configuration fault is not fixed by reverting application code.

After a bad frontend publication, use a reviewed fix/revert or a verified compatible prior deployment only with separate approval. The previously published broken raw-output deploy is not a functional rollback candidate. Corrupted database recovery requires the separately authorized native restore procedure above; code rollback does not restore database state.

## Paper activation is a separate future decision

The 60 genuine prospective sessions, exact-model/account approval, broker fill/cash/position reconciliation, adjustment/corporate-action and execution checks, pending-order protection and existing risk limits remain mandatory. Simulations add no independent evidence, and historical matching remains outside paper selection. These requirements do not block a safe research-only dashboard.
