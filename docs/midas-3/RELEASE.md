# One coordinated release — approval required

Nothing in this branch deploys, merges, changes trading flags, or provisions resources. Production remains on the user's existing Netlify site and Render service. Render's configured main/on-commit auto-deploy was verified. Netlify recently generated PR previews; its connector does not expose build settings. [skip netlify] is used in every new commit and in the consolidated PR title. Root netlify.toml also cancels nonproduction builds before dependency installation; tests verify ignore exit codes. Never use build hooks during development.

## Release prerequisites

1. User explicitly approves the reviewed consolidated commit for merge and the one coordinated research-only release. Paper execution approval is a different authorization and is not requested by this release.
2. Finish production TiDB schema/index/storage inspection and migration rehearsal using authorized access. Local SQLite migration and backup/restore tests are not a TiDB production rehearsal. No credentials belong in chat, commits, artifacts or logs.
3. Review current provider settings and exact published commits immediately before release. Confirm the production Netlify base is web, npm run build, publish .next, using the existing Next adapter. Do not create a site or change plans.
4. Verify a consistent database backup and a tested recovery path within existing authorized infrastructure. Preserve all legacy research, shadows, intents and engine state. Record backup location and checksum privately.
5. Check that the existing external cron caller continues targeting /v1/jobs/tick with its existing secret. A regular session now has ten 45-minute opportunities for hourly-bar research (09:35–16:35 ET); an external tick every 15 minutes can observe them. Exchange holidays and early closes reduce opportunities. Free Render sleeping/capacity may miss slots. This is a target, not a guarantee of ten actual runs.
6. Keep both paper opt-ins false, create no execution approval record, retain the kill switch and the exact-model 60-session requirement. No live-money endpoints or infrastructure purchases.

## Database migration and compatibility

`PYTHONPATH=engine python engine/scripts/migrate_v3.py` prints a plan without connecting. Storage initialization/--apply creates three new tables: research_evidence, stress_queue and research_write_keys; adds four nonunique lookup indexes; adds strategy_shadows.evidence_policy with default legacy. Existing rows remain unchanged and timing-unverified forward rows remain queryable as history. Only delayed-v3 observations count for new registry qualification. DDL is idempotent but MySQL/TiDB DDL is not assumed transactionally reversible.

No existing columns, prices, research summaries, experiments, decisions, fills or intents are dropped. New large research records retain backward-readable aggregates plus a lossless compressed audit payload. Current readers reconstruct every original check; old readers can still read ordinary aggregate fields. Operational events alone have the existing 90-day retention policy. Research history has no automatic deletion policy.

Do not perform a destructive down migration to roll back code. Older code ignores the new tables, indexes and evidence-policy column and can read the normal summary fields. Keep the new evidence tables for later recovery. If data itself is corrupted, stop jobs and use the verified consistent backup with a separately approved recovery procedure; an application rollback does not restore database state.

## Coordinated sequence after approval

1. Recheck main/head, passing checks and backup. Merge the single consolidated PR with both [skip netlify] and [skip render] in the merge/squash commit message. This suppresses automatic builds for that commit. Do not merge subsequent commits during the release window.
2. Apply the additive migration using the approved authenticated connection and backup reference. If needed, ingest approved historical caches with engine/requirements-research.txt in the local ingestion environment, writing directly to the authorized TiDB connection. This is data ingestion, not another feature deployment. Never commit or publicly upload vendor raw datasets. Source/rights review remains mandatory. No paid runtime is added.
3. Trigger exactly one Render deploy of the reviewed merged SHA on srv-db8mhpt9fdbs7390dlf0 in My Workspace. Keep the current frontend live. Wait for the specific deploy to become live; check /health, authenticated read endpoints, database connectivity, disabled execution, and scheduler admission. Configure a real HTTP health check only within the approved release; the current service uses TCP checks. No paid pre-deploy step is assumed.
4. Trigger exactly one production build/deploy for the existing Netlify site from that merged SHA after backend verification. Do not request a Deploy Preview, branch deployment, agent run, retry, or additional production build. Verify all five pages, authenticated proxy, current data timestamps, known unavailable metrics and unchanged execution flags. The old frontend remains compatible while the backend starts; Netlify publication is atomic. Render normally replaces healthy services without downtime, but free-service cold starts and failed health checks are not a downtime guarantee.
5. Record both provider deploy IDs and commit SHA as one release. Observe a subsequent real scheduler tick without manually manufacturing a research success or forward observation. Resume monitoring at the existing cost level.

If either stage fails before publication, stop the release; retain the prior published version and diagnose before requesting any additional deploy. A published bad frontend should be fixed forward with a reviewed revert under separate explicit approval; do not silently spend another credit or restore an old Netlify deploy. Backend recovery also requires a separately authorized action and database compatibility check. One-release budget is not permission for unlimited retries.

## Trading readiness

Not ready for execution. No PAPER account fill reconciliation, corporate-action entitlement, price-adjustment verification, fractional limit/cancel behavior, or exact-model 60-session forward qualification has been established by this work. The new multivariate matcher showed 0–4 active outcomes in the 252-decision diagnostic and does not demonstrate value. It remains outside paper selection. Registry status and research score cannot override approval gates. The paper portfolio comparison against SPY remains unavailable until a verified, contemporaneous portfolio-start snapshot exists.

## Primary references checked

- [Netlify build skipping](https://docs.netlify.com/build/configure-builds/ignore-builds/)
- [Render deployment behavior](https://render.com/docs/deploys)
- [Render readiness checks](https://render.com/docs/health-checks)
- [FRED vintage periods](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html)
- [yfinance research/personal-use scope](https://ranaroussi.github.io/yfinance/)
- [Alpaca Python client calendar implementation](https://github.com/alpacahq/alpaca-py/blob/master/alpaca/trading/client.py)
