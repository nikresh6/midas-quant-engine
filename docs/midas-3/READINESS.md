# MiDAS 3.0 release readiness — 2026-11-03

**Ready for an approved research-only release, with live migration/deployment acceptance gates still pending.** The owner updated Render's TiDB password and manually rebuilt the existing main release. Read-only verification now confirms Render health 200, connected storage and authenticated research reads. The owner explicitly chose to retain the existing Netlify password; PR #31 preserves it while requiring nonempty credentials and rejecting incorrect authentication. No Netlify environment change was made. MiDAS 3.0 has not been merged or deployed.

## 1. Must complete before the research-only website is live

| Item | Verified evidence | Required resolution |
|---|---|---|
| Release authorization and execution | Existing draft PR #31; local builds/tests pass. Owner-triggered Render deployment dep-dbl07adg1s2s73ducb8g is live on main 45a26d7, with healthy SQL reads. | Explicitly approve the final reviewed SHA, fresh backup, additive migration, one Render deployment and one Netlify production deployment. Native TiDB DDL acceptance and preserved-history checks must pass before backend/frontend publication. No preview deployment. |
| Existing Netlify website still returns 404 | The published site remains the old raw Next output. The SSR/edge/static packaging fix is locally validated in this PR. | Publish the approved v3 build only after backend acceptance, then verify the live authenticated proxy and all five pages. Local results are not live v3 verification. |

The earlier Render credential blocker is resolved after the owner's rebuild. Password replacement is no longer a release prerequisite at the owner's explicit instruction. Missing configuration still fails closed; wrong credentials still return 401. A synthetic short credential passed local production-build authentication checks without using or exposing the real secret.

## 2. May follow launch without compromising research

- Native TiDB restore/DDL rehearsal in an isolated TiDB database remains unperformed. A real consistent production export was verified byte-for-byte after local SQLite restoration, followed by idempotent additive migration and preservation checks. No production restore or DDL execution is claimed. The application rollback retains the additive schema; destructive database recovery requires separate approval.
- TiDB provider-billed storage, RU usage and free-quota headroom require the TiDB Cloud console/API. SQL table statistics are stale (176,348 bytes versus a 220,387,452-byte logical export). The dashboard labels its database value an estimate and does not invent provider quota. No ANALYZE or production data update was run.
- The actual production cohort has 2,724 adjusted Alpaca bars per ETF, January 4, 2016–November 2, 2026. It can launch with those honest coverage dates. The longer Yahoo cohort is separately validated locally and must not be silently spliced into the frozen production cohort. Earlier history admission/refresh requires a reviewed source/cohort plan.
- Vintage-correct macro inputs, rights-restricted credit/Shiller sources, and constituent-level breadth stay excluded/unavailable. They are optional research extensions, not prerequisites for the existing price/volume model.
- Observe actual v3 scheduler completion, queue latency, free-instance cold starts and CPU/RSS after the approved release. Existing external ticks demonstrably run every five minutes; no new scheduler or paid worker is needed. Free hosting provides no uptime or ten-run guarantee.
- Disconnect the obsolete Vercel project's Git repository through its project Settings → Git, once authorized. The branch removes its obsolete cron and sets git.deploymentEnabled=false. GitHub main reports protected=false, required checks off/empty, and no rulesets: the blocked Vercel check is not presently required. Preserve the GitHub Actions validate job; do not disable all checks or uninstall an account-wide GitHub app affecting other repositories. Recheck protection immediately before merge.

## 3. Required only before paper activation

Both opt-ins must remain false; no approval record or order is created. The production API reported execution disabled, and the snapshot contains zero paper intents and positions. All 1,065 legacy shadow rows are preserved; none become new qualifying sessions. Exact-model/account approval, 60 genuine prospective sessions, broker fill/cash/position reconciliation, risk limits, pending-order handling, corporate-action/adjustment verification and execution behavior remain mandatory. Matching has not demonstrated predictive usefulness and remains excluded from paper selection. A paper portfolio/SPY comparison requires a genuine common start and reconciled fills.

These trading requirements do **not** block a safe, explicitly research-only dashboard.

## Netlify root cause and fix

Published deploy 6ae978a38dd73e653a044070 is from main 45a26d7. Its recorded summary says no functions, no edge functions and no redirects; uploaded files include server/app/index.html. Both / and /api/health return the Netlify 404 page. The app was uploaded as raw Next output without the adapter's SSR/runtime packaging; the backend route itself exists.

Root netlify.toml now fixes web/npm run build/.next, Node 22, and explicitly enables the maintained unpinned @netlify/plugin-nextjs adapter. A build plugin runs after its static-directory swap and rejects publication unless the SSR function, authentication edge manifest and safe CDN assets exist, with raw server files absent. Local adapter 5.16.5 generated these artifacts successfully. No SPA fallback was added. Next compression is disabled so transport compression belongs to the hosting proxy; this also fixes a reproduced local double-decoding failure.

For local emulation, run netlify serve from web and use the configured dev publish directory .netlify/static. CLI 27.16.2 incorrectly overrides that dev directory after the adapter restores .next; the local test installation was patched in dist/utils/run-build.js to use `settings.dist || netlifyConfig.build.publish` for settingsOverrides.dist. This changes only the local static-server directory; generated SSR/edge bundles and production publication remain untouched. Unmodified CLI serve reproduces asset 404s. The adapter restores raw .next at onEnd for developer tools; serving that tree directly is not the deployment's post-build CDN directory. Use a gitignored local .env for synthetic credentials: the CLI edge emulator does not inherit shell-only variables. Never put production credentials in that file for browser tests. Clear only generated local blobs-serve caches between builds to avoid stale offline HTML/chunk pairs. All five pages were exercised through the actual local Netlify function/middleware → FastAPI → SQL flow.

API requests use an HTTPS server origin, prohibit credential-bearing URLs and redirects, have bounded timeouts, and remain no-store. Research readiness is independent of brokerage/forward qualification. Storage failure produces a degraded response rather than a false green connection. The production-snapshot overview shrank from 8,868,610 to 2,445,104 bytes while retaining every strategy, experiment trial, displayed metric and assessment summary. Full audit objects remain in SQL.

## Verified data, research and resources

The real TiDB audit used TLS against TiDB v8.5.3-serverless and fixed SELECT/SHOW/EXPLAIN statements, without constructing Storage (which initializes schema). It inspected all eight original tables, column types, primary/index definitions and five query plans/timings. Existing latest-job and state lookups use indexes/primary keys. The additive strategy-history and per-symbol experiment indexes address the observed lookups; production DDL is deferred to the approved release.

The consistent snapshot contains 620 research records, 524 experiments, 126 jobs, 125 events, seven engine states and 1,065 shadows, with zero intents/positions. The private compressed backup is 32,392,087 bytes; every row and archive hash was checked after restoration. Both migration passes preserved counts; all 90 legacy strategy streams had zero new qualifying observations. No raw market data or account records are committed.

Two datasets are deliberately distinguished:

| Validation dataset | Evaluated pairs | Eligible / ineligible | Completed scenarios | Runtime scope |
|---|---:|---:|---:|---|
| Long local vendor history | 105 | 91 / 14 | 910,000 persisted | Previous full benchmark 45.6 CPU seconds; this review rechecked persistence and exact eligibility counts |
| Actual production snapshot (2016 onward), run locally | 105 | 92 / 13 | 920,000 | 19.62 CPU seconds, 74,973,184-byte peak research RSS; not a Render v3 benchmark |

Ineligible pairs have fewer than five training entries and/or 20 active bars; exact per-pair counts are in research-verification.json and visible in Research Lab. They remain registered/evaluated. Simulations add zero independent observations. Tests now cover recovery when the queue contains only interrupted running tasks, three-attempt exhaustion and stale-worker fencing.

All five assets have five distinct twins separated by at least 64 sessions. All 75 displayed 5/21/63-session market returns were independently recomputed from closes. Seven family source files were verified through authenticated GitHub at immutable commits. The UI explicitly distinguishes internal repository history from undocumented external origin; it does not fabricate publications or authors.

Render read-only metrics showed 0.15 CPU and 512 MiB limits, sampled memory of 82.6–137.8 MB and sampled CPU up to 0.0266 cores on the current release. The production-snapshot v3 API peaked near 175.2 MB locally. Linear CPU scaling puts the snapshot research benchmark around 131 seconds at 0.15 CPU; the longer-history benchmark projects around five minutes before IO/contention. Bounded 15 CPU-second review batches plus two-second tick continuations and persistent leases fit this design plausibly. These are capacity estimates, not a production SLA or billing guarantee.

## Verification and limits

Security audit also replaced Next 15.5.27 with 15.5.28, overrode the compatible PostCSS dependency to 8.5.23, and raised cryptography to 50.0.2–<51. npm audit and the isolated backend pip-audit now report zero known vulnerabilities; this is dependency coverage, not a comprehensive penetration test. The audit-only pip tool was updated separately.

287 backend tests; 31 frontend tests; final Next production build and Netlify adapter build; desktop/mobile browser interaction checks; actual production read-only SQL and backup; local production-snapshot migration/API/research; source checks; known-secret scans and safe-static publication guard. GitHub validation at the final pushed SHA is recorded separately in the PR.

The production website remains broken until an approved deployment; the existing backend database connection is now verified healthy after the owner-triggered rebuild. No local result is represented as a successful v3 production deployment.

Primary references: [Netlify Next adapter](https://docs.netlify.com/build/frameworks/framework-setup-guides/nextjs/overview/), [function limits](https://docs.netlify.com/build/functions/configuration/), [TiDB snapshot transactions](https://docs.pingcap.com/tidb/stable/sql-statement-start-transaction/), [Render Free behavior](https://render.com/docs/free), [Vercel disablement](https://vercel.com/docs/project-configuration/git-configuration), [project-scoped disconnect](https://vercel.com/docs/project-configuration/git-settings).
