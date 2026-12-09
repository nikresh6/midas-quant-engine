# MiDAS 4.0 | cumulative research upgrade

## Phase 00: execution audit and baseline (2026-12-08)

Branch: `midas/v4-evidence-engine`. Base: PR 39 head b5f1ed6eb34f7d891ce1029cb6b9e5d67afdc911, not production. Production Render deployment dep-dcb08v49v7es738bjmt0 runs a2ddbea667ad8fe9046922787c4841bd0cc68873. Existing frontend is Netlify, not Vercel. Do not create a new deployment project or merge until validated; do not let the separate automation merge an unvalidated successor.

### Observed evidence
- The supplied Dec 8 dashboard reported the alternative sleeve at $10,000, zero holdings, pending orders and trades, 49 contracts, zero insiders and zero congressional results. Maximum displayed score 45; buy threshold 75 and minimum measured weight 75%. The reported 8 unresolved learning events are not realized outcomes. Dashboard is an observation, not a direct database audit.
- Render application logs show authenticated tick requests returning HTTP 202 every five minutes between 21:30 and 22:55 UTC; overview requests returned 200. Accepted requests do not establish job completion. Application logs retrieved for that window did not include individual research completion or fund decision messages.
- Render hourly CPU averages over 15:00 UTC Dec 8 through 01:00 UTC Dec 9 ranged 0.0023–0.0526 CPU; hourly memory averages 254.6–299.0 MB against 536.9 MB limit. These are hourly averages, not peak usage or load-test results.
- PR 39 CI run 47886000763 failed with 822 passed, 1 failed. RecordingStore lacked the get_state method required by new audit deduplication. Node tests/build skipped. Phase 00 adds the method to the test double; re-run full CI before release.

### Code trace and blockers
1. There are already two local $10k experimental sleeves in experimental_funds.py, separate from the capped Alpaca order controller. Do not overwrite either ledger or conflate the 60-session broker gate with the simulator.
2. Alternative decisions require an unseen non-research-only event, score >=75, measured weight >=75%, required evidence, complete valuation and room below ten holdings. Contract materiality, aging, incomplete corroboration and narrow source coverage explain why the displayed cohort had no buy candidates. Congress is research-only pending verification. Previously seen events are not re-scored; source-specific models and versioned re-evaluation belong in subsequent phases.
3. ETF simulation reads matching reports, NOT the variant leaderboard. A same-day matching report, model and binary signal are required. A valid cash signal is not a failure. Manual/startup fund jobs could consume the once-daily lease before matching results finished, silently skipping ETF allocations. This is a code-confirmed race risk, not proof it caused historical zero trades. Also, a failed matching report could retain old fields and retrospective verification could replace latest reports.
4. Phase 00 defers the shared daily fund lease until the exact daily research job completes or exhausts retries, retaining discovery while waiting. ETF simulated decisions must match an immutable, same-day, after-close saved model decision and cannot use EVALUATION_BLOCKED reports. Failed research must never be turned into fictional signals. This temporary dependency should be replaced with separate idempotent sleeve transitions in Phase 01 so alternatives can continue during prolonged ETF research outages.
5. Explicit per-event and per-ETF decision codes are persisted in the fund snapshot. Pending expiration, missing bars, insufficient cash and simulated fills are also recorded. Existing snapshots are not retroactively modified, and actual historical reasons cannot be reconstructed from unavailable records.
6. Alpaca execution remains separately disabled pending opt-ins, review, verified price adjustments, qualifying 60-session models and clean broker activity reconciliation. No broker orders, account mutations, policy relaxation or database resets. A read-only broker reconciliation error cannot be adjudicated from the supplied dashboard and application access logs alone. Exact current account activity and protected TiDB state are unverified.
7. Existing docs and frontend methodology conflict with current source limits. Generate policy descriptions from versioned backend settings in later phases; no changes to score weights or cash allocations in this phase.

### Validation and release gates
- Added synthetic regression tests covering immutable forward decision validation, exhausted/pending research job admission, and explicit missing-price expiry. Fixed inherited test fixture failure. CI required; do not claim tests pass before green result.
- Read-only authenticated production ledger and exact job details still needed to determine historical ETF-specific reasons and reconcile account activity. Never infer them from an HTTP 202. New decision codes will diagnose future cycles after validated deployment.
- Phase 01 should build on this branch and add independent shadow ledgers and benchmarks, separate sleeve jobs, cash/position conservation and idempotent fill tests. Preserve the existing state keys and snapshots.
- Phase 02: ETF ensembles and correlation. Phase 03: alternative source ingestion. Phase 04: source-specific scoring. Phase 05: frozen challengers and promotion. Phase 06: risk/portfolio attribution. Phase 07: frontend. Phase 08: release.

Research-only. No proven alpha or return target.
