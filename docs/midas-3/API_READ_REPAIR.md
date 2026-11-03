# Dashboard read-path performance repair

After daily research was initialized, concurrent dashboard requests could exceed Netlify's request timeout. A SELECT-only concurrency reproduction also produced TiDB error 8176 (instance memory limit). The dashboard query grouped historical JSON archives and opened a new database connection for most individual reads.

This backend-only change:

- Reuses one consistent read snapshot/connection per overview, with rollback on exit.
- Uses latest experiment metadata and indexed strategy/vintage point lookups instead of grouping every historical research JSON archive.
- Sends the existing stored dashboard summaries without expanding the separate lossless audit archive. Full historical audit readers remain lossless by default.
- Preserves exact evaluation-version and data-fingerprint checks, every strategy trial, all paper safeguards and historical records. It introduces no response cache, data writes, migration or hosting upgrade.

291 backend tests pass. Regression coverage verifies rollback, connection reuse, lossless historical reads, exact-vintage selection and each unselected variant's own metrics. Three concurrent candidate calls against live TiDB used SELECT-only cursors and rollback; all returned 105 scored pairs and five twins per fund in 5.1–5.8 seconds, without the memory errors. These are local candidate measurements against production SQL, not results from a deployed Render process.

This change requires one separately approved Render deployment. The current Netlify frontend needs no additional build. Deployed latency and all five authenticated pages must be checked after that deployment before declaring the repair complete.
