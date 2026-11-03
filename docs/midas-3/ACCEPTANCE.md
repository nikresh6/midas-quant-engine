# MiDAS 3 acceptance and remaining blockers

This is a consolidated implementation with successful local validation, not a claim that every production or research qualification requirement is complete. No merge, production deployment, paper order, infrastructure upgrade, paid provisioning, or execution approval was performed.

Current release decision and blocker classifications: [READINESS.md](READINESS.md). Production TiDB was inspected and backed up read-only in this review; Render lost its database connection after password rotation and recovered after the owner updated its environment and rebuilt main.

## Requirement-by-requirement status

| Requirement | Completed implementation / validation | Remaining blocker or limitation |
|---|---|---|
| Repository and PR audit | Main 45a26d7 audited, valid PR 25 safety/matching and PR 30 provenance integrated on one branch. Source audit in AUDIT.md. | Schema, indexes and consistent backup verified read-only; provider-billed storage/RU remains unavailable. |
| Production configuration audit | Render service/main auto-deploy/free limits and Netlify published site/preview history read. Render health and authenticated research reads now pass after the owner-triggered rebuild; direct TiDB TLS also succeeds. | Published Netlify output has no functions/redirects; explicit adapter and safe-publication guard pass locally. Existing dashboard password retained per owner. Explicit release approval and live migration/deployment acceptance remain prerequisites. |
| Avoid preview builds | Commit and PR-title skip markers; nonproduction ignore command with tests; no hosted development deployments. | Site-wide preview settings were not changed; do not claim they were. |
| Actual ETF coverage | All five real vendor histories locally ingested: SPY 1993-01-29, QQQ 1999-03-10, IWM 2000-05-26, TLT 2002-07-30, GLD 2004-11-18 through 2026-11-02. Incremental overlap/revision handling. | Adjustments are vendor-supplied, independently unverified. Production snapshot already contains 2016–2026 adjusted Alpaca history; extending it requires separate reviewed cohort admission. |
| Long macro regime history | Public descriptive FRED series include Treasury yields from 1934/1953, CPI from 1947, recession dating from 1854, M2 from 1959; separate from tradable ETF history. | Revised/publication-time vintages are not established; these series are excluded from causal matching. |
| Credit spreads / Shiller / stock breadth | Rights and methodological limits evaluated and explicit unavailable states. No pre-inception ETF prices fabricated. | BAA10Y/SP500 ingestion blocked pending rights review. Shiller monthly interpolated/averaged proxy is not a point-in-time daily tradable series. Constituent-level breadth is unavailable; five-ETF breadth is explicitly a proxy. |
| Data quality | Unique chronological timestamps, inception/future/finite/freshness/gap checks; macro publication-time rejection tests; fixed provider cohort and exact input hashes. | Independent split/dividend adjustment and cross-vendor verification requires appropriate source/account access. |
| Full strategy coverage | 21 seeds/seven families x five ETFs =105 pairs locally evaluated. Hourly full-registry coverage regression retained. Adaptive registry remains bounded at 60 additional variants. | Actual production adaptive count and realized coverage cannot be inferred from local fixtures. |
| Scheduling | Ten 45-minute opportunities for hourly-bar research per regular day, separate noon experiment/after-close review; exchange calendar admission, holidays, early closes, catchup, leases, retries. | Current external ticks run every five minutes; v3 completion and free-service sleep behavior must be observed after approval. No successful scheduled activity is invented. |
| Evidence independence | Frozen training dates; fixed-start hourly cohorts; idempotent evidence, experiments and research writes; conservative ESS; repeated inputs cached, not summed. | ESS is a conservative documented heuristic, not proof of independent observations. |
| Protected validation | Train/validation/reporting-only reused holdout separated. Adaptive search cannot consult protected holdout and skips unchanged training input. Exact-model future qualification separate. | Previously inspected historical holdout cannot become untouched retroactively. A reviewed new training cohort requires deliberate admission. |
| 10,000-scenario engine | Existing moving-block engine vectorized in bounded 16-path batches, reproducible seeds, Sharpe bounds/drawdown/negative-outcome/cost summaries. | Block-bootstrap stationarity and block-length assumptions remain limitations; no calibrated profit probabilities claimed. |
| Full-library stress coverage | All 91 eligible pairs locally completed 10,000 scenarios each (910,000 total); 14 fail minimum activity requirements. Pending/running/failed states visible. | Production snapshot run locally has 92 eligible/13 ineligible and 920,000 scenarios because its history differs. Live v3 completion remains unverified. |
| Compute-bounded queue | Persistent FIFO-by-day then priority, three-attempt interrupted lease recovery, 15 CPU-second daily budget plus two-second tick continuation; compact outputs. | Running-only recovery, three-attempt exhaustion and stale-worker completion fencing tested. Budget is nonpreemptive: one bounded task may finish after it. |
| Controlled improvement | Existing six-challenger/day training-only search, unique admission dates/lineage, before/after per-ETF training scores, rejected experiments retained; no inherited forward sessions. | No successful improvement was fabricated in the local validation run. Daily rotation is an internal hypothesis workflow, not autonomous externally sourced discovery. |
| Provenance | Verified repository creation dates/commit links, internal source categories, rules, parameters, expected environments and failures, lineage. PR 30 explanations preserved. | External author/publication attribution remains unknown where undocumented; no Reddit/TikTok/paper sources invented. |
| Research score/status | Documented 25/20/20/15/20 heuristic; confidence, fit, qualification separate; developing/evaluating/established/retired logic tested. | Weights are governance choices, not statistically optimized. |
| Retirement | Weekly maximum ten sufficiently tested weak strategies; sparse evidence and profitable niches protected; records retained; retired candidates excluded from automatic selection. | No actual retirement is asserted without sufficient real forward evidence. |
| Advanced matching | Eight price/volume/cross-asset features when available, frozen scaler/bank, five temporally distinct twins, feature differences, 5/21/63-session subsequent returns, pooled uncertainty. | Macro-vintage and constituent breadth unavailable. Empirical usefulness has not been demonstrated; excluded from paper selection. |
| Matching baselines | Genuine chronological frozen-bank diagnostic vs training-selected fixed rule, buy-and-hold with entry cost, and cash; same delayed execution/cost policy for active strategies. | 0–4 active outcomes in the 252-decision diagnostic is insufficient evidence; no independent program-level qualification. |
| Five-page dashboard | Overview, Strategies/detail, Research lab tabs, Market conditions/twin selection, System; responsive loading/error/empty/stale states; real local API/SQL data. | Screenshots show local validation, not production activity or broker P&L. |
| Paper portfolio UI | Disabled compact card; expanded reconciled sleeve view available only after authorization, positions/return/drawdown/order count from ledger. | No actual verified portfolio exists here; matched SPY benchmark start/trade history remains unavailable pending real fills and a contemporaneous start snapshot. |
| Operations | Real process CPU seconds/peak RSS, database-size method, scheduler/error/freshness/history/queue/safety states. Provider metrics explicitly unavailable in dashboard. | Actual provider CPU utilization/quota/storage cannot be invented; connected audit metrics are observations, not a live dashboard integration. |
| Database optimization | Additive indexed evidence/queue/dedup tables; exact-input caches; lossless compressed raw audit checks plus normal summaries; legacy rows retained; events-only 90-day pruning. | Actual TiDB billed usage and long-run free-tier headroom need authorized provider/database verification. |
| Paper safeguards | PAPER endpoint only, disabled defaults, dual opt-in + exact-model/account approval, 60 sessions, fill reconciliation, risk/position/pending protection, idempotency, kill switch retained and tested. | Real broker/corporate-action/limit-fill verification and new forward qualification are not complete. No live-money trading. |
| Legacy forward correction | Timing-unverified legacy outcomes preserved/excluded; new delayed-v3 decisions require contemporaneous after-close admission and full-bar execution delay. | New genuine forward streams begin at zero; history cannot be backfilled to bypass the gate. |
| Tests and browser QA | 287 backend tests, 31 frontend tests, local Next/Netlify builds, all five desktop/mobile pages through actual adapter, eight HTTP authentication/proxy/private-file checks, known-secret scan. | Real TiDB backup restored with exact hashes locally; native TiDB DDL/restore and broker execution remain unverified. |
| Migration/release | Additive migration plan, SQLite legacy-schema and backup/restore tests, backward-readable summaries, one coordinated release sequence in RELEASE.md. | Explicit merge/deploy approval and production verification still required. No release approval requested while these checks are blocked. |

## Architecture

Existing FastAPI/NumPy/Alpaca PAPER/TiDB backend and Next.js server proxy remain. Research now freezes cohorts, caches exact evaluations, records immutable comparable evidence, derives separate interpretable quality summaries, and queues dependent bootstrap reviews without holding all simulated paths. Daily research persists an explainable market fingerprint; the advanced matcher is deliberately a research output until validated. The browser reads saved results and never submits orders or creates execution approval.

Optional yfinance ingestion stays outside the lightweight Render base runtime; run requirements-research.txt in the authorized ingestion environment. FRED outputs with unknown publication vintages are descriptive only. No paid service, external AI API, new database, scheduler subscription or hosting site was added.

## Validation artifacts and reproduction

- python-tests.txt: actual complete suite output; no skipped/failing test represented as passed.
- frontend-tests.txt and frontend-build.txt: actual 31 successful node tests and successful Next 15.5.28 production build.
- benchmarks.json and stress-benchmark.json: actual local CPU/RSS/SQL metrics with cautious 0.15-CPU projections.
- history-ingestion.json: actual fetched coverage, provider hashes and explicit blocked sources.
- market-matching-baselines.json: actual frozen-bank diagnostic, activity counts and failure to demonstrate value.
- screenshots/browser-results.json plus 17 captures: real browser -> local Netlify middleware/function -> local API -> real local SQL cache; no fabricated successful jobs or forward data.
- bundle-security-check.json: known synthetic token and server-credential marker scan, not an exhaustive security audit.

```sh
PYTHONPATH=engine python -m pytest engine/tests -q
cd web
npm ci --no-audit --no-fund
npm test
npm run build
```

Use engine/scripts/ingest_history.py, validate_v3.py and benchmark_stress_queue.py with an isolated MIDAS_SQLITE_PATH for reproduction. Actual vendor history is not committed or publicly redistributed. Browser verification uses localhost, a synthetic preview-only password and MIDAS_LOCAL_VALIDATION=true; never set that flag in production. No credentials or raw account records belong in artifacts.
