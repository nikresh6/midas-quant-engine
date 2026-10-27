# MiDAS read-only audit, October 27, 2026

Repository: nikresh6/midas-quant-engine. Backend: Render service srv-db8mhpt9fdbs7390dlf0. Frontend: Vercel midas-quant-engine-git. The production backend and frontend run main commit e495372e4ebd45f2a786176782b9dfb9f4dd6d9c as of this review. This branch is not deployed.

## Directly observed

- Render backend deployment of October 23: live and succeeded. GitHub CI on main and the October 27 experimental PR passed. A deployment being live does not mean research cycles completed.
- Render application logs showed PyMySQL error 2013, 'Lost connection to MySQL server during query (The read operation timed out)', during authentication of a new TiDB connection in Storage.connect() called by pipeline.tick(). Affected timestamps include October 26 at 13:15:16 and 15:00:19 UTC, and October 27 at 16:45:16 UTC.
- Cron traffic continues to POST /v1/jobs/tick approximately every five minutes, and receives HTTP 202. These are queue acknowledgements, not durable success records. The trace confirms at least one queued background call subsequently failed.
- Render metrics endpoint returned empty HTTP/instance/latency series for the selected window. The protected authenticated /v1/jobs/status, /v1/overview and the direct TiDB research ledger were not accessible for this audit. Completed run count, latest forward observation count, and actual paper P&L therefore remain unverified.
- Historical SIP coverage records show 2,717 bars per ETF (2016-01-04 to 2026-10-22); the October 27 draft experiment used 2,719 through October 26. The production Alpaca adapter explicitly requests adjustment=all, but the separate experimental connector does not expose adjustments and may not guarantee consistent adjustment vintages. Live DB cache provenance and exact adjusted price consistency were not independently verified.
- Repeated strategy hypotheses have consumed the same historical 45% holdout. It is a within-candidate chronological test, not a program-level independent unseen dataset. The mandated 60 genuinely forward sessions is not replaced by those tests or 10,000 bootstrap paths.

## Changes in this branch

1. Retry transient PyMySQL connection/handshake errors once, before a transaction starts. Transactional writes and brokerage operations are never retried by this change.
2. Both authenticated cron trigger paths execute a read-only SELECT 1 against TiDB before responding HTTP 202. If unavailable, return HTTP 503 and do not enqueue. This exposes immediate failures to the external cron operator; a later background failure can still occur and must be verified in the ledger.
3. Add explicit research provenance fields flagging reused holdout dates and unverified independent adjustment status.
4. Fail closed on automatic paper execution even if its two opt-in flags are set. The old implementation used total account-equity changes as purported independent sleeve P&L and saved requested buy quantities before broker fill confirmation. Independent MiDAS-only fills, cash flows, corporate actions, broker quantity reconciliation, persistent realized P&L, deposits/withdrawals and recovery state must be implemented and tested before restoring automated paper orders or exits. Manual review is required for any already held broker paper positions. The project remains paper only.
5. Add regression tests for 503 cron admission, bounded connection retries, provenance disclosure and paper-only blocking.

## Next production checks, not performed here

1. Check TiDB cloud availability, network access rules, connection quotas and database metrics at the times above, without exposing environment secrets.
2. After explicitly approving a deployment, verify /health and authenticated /v1/jobs/status and /v1/overview, including last completed daily/midday/hourly job, failure count, scored assets, cached adjustment/feed metadata and forward observation counts. Cron operators must alert on HTTP 503.
3. Verify that repeated failures are resolved before relying on fresh research; keep this audit's code unmerged and undeployed until review.
4. Establish data-source reconciliation against the exact Alpaca adjustment=all SIP response, and reserve future unopened periods for true forward validation.
