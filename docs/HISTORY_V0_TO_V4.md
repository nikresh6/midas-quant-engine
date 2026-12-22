> Archived README from versions 0.4 to 4.0, kept as research history. Parts are out of date: the site runs on Netlify, not Vercel, and insider and congressional feeds now exist. See the current [README](../README.md).

# MiDAS 3.0 consolidated proposal

Implementation, audit, local validation, migration and release gates are documented in [docs/midas-3/ACCEPTANCE.md](midas-3/ACCEPTANCE.md), [AUDIT.md](midas-3/AUDIT.md), [SCORE.md](midas-3/SCORE.md), and [RELEASE.md](midas-3/RELEASE.md). This branch is research-only and has not been merged or deployed. Explicit release approval is required. Production database/broker verification and independent forward qualification remain separate blockers.

The current proposal retains FastAPI, NumPy, TiDB, Next.js and Alpaca PAPER, integrates PRs 25/30, freezes research cohorts, excludes timing-unverified legacy forward results, adds bounded persistent bootstrap reviews, and redesigns all five workspace pages. Optional local history ingestion uses `engine/requirements-research.txt`; no paid services are provisioned.

The older deployment notes below describe prior platform arrangements; use the coordinated release instructions above for the existing Render/Netlify services.

---

# Midas Quant Engine

Real-market-data quant research with an Alpaca PAPER account. No live-money trading, invented fills, or fabricated research performance.

## Existing free-tier deployment
- Vercel web/: Next.js private dashboard with verified paper balance, positions, candidate history, jobs and forward-shadow validation.
- Render Free engine/: FastAPI + real Alpaca IEX daily/hourly bars; authenticated, cron-triggered jobs.
- TiDB Starter: job leases, chronological research summaries, genuine forward observations, and paper audit state.
- cron-job.org: POST scheduler tick every 5 minutes on trading weekdays; each UTC-hour research cycle, the 12:00 PM Central experimental strategy evaluation, and the 3:45 PM Central after-close daily evaluation are independently deduplicated in TiDB.
- ChatGPT 5:30 AM Central scheduled task: research, review and when possible commit a new strategy hypothesis to GitHub. This separate task is not part of Render's execution loop and may require review or follow-up.

## Implemented research and selection
Five ETFs: SPY, QQQ, IWM, TLT, GLD. Daily idea family rotates among trend, pullback reversion, breakout, dual momentum and volatility breakout. Each family contains parameter variations. Parameters are selected with two chronological training-only folds inside the earliest 55% of historical prices; three later chronological segments are assessed out of sample. An all-cash strategy is reported as NO TRADES / NO SIGNAL, not as an optimized winner. Hourly IEX symbols stale by more than seven days are retried individually and excluded if still stale. Dashboard session dates use America/New_York, preventing UTC-midnight daily bars from displaying as the previous day. OOS costs, baseline and worst-stress bootstrap Sharpe are recorded. The daily finalist receives 10,000 dependent block-bootstrap scenarios, not 10,000 independent backtests. Hourly IEX bars are backtested approximately once per hour, when a real scheduler runs. New bars and actual forward outcomes, not recycled optimistic simulations, drive the incremental evidence.

Daily observation jobs maintain a separate, strictly forward-only shadow ledger for every existing candidate. At least 60 genuine next-session outcomes plus historical validation gates are required before PAPER consideration. Backtests, simulated stress and shadow observation are clearly distinguished in the UI. No claims of discovered alpha or guaranteed returns.

## Activity-gated strategy discovery (v0.4)

Hourly research evaluates **every registered strategy variant** across all five ETFs; after-close daily research audits that same complete registry. Noon remains an additional, separate test of the newest reviewed strategy. This means all registered variants receive the same hourly and daily evaluation opportunities, though the expensive final stress simulation remains reserved for a sufficiently active daily finalist. The comparison pool is chosen **before** reading returns. Every parameter is scored only within the earliest 55% training prefix using two chronological training validation folds, with no holdout selection leakage.

At least **three distinct entries** in training, including **one entry in each validation fold**, and at least ten active validation bars are required to label a parameter selection informative. A holdout needs **five new entries** and **20 active bars** to enable bootstrap stress tests. Sparse/no-trade strategies receive `INSUFFICIENT_HOLDOUT_TRADES`, zero bootstrap simulations, null bootstrap quantiles, and fail the research gate. At the daily final, 10,000 scenarios run only if any candidate meets the holdout activity criteria. These are research screening criteria, not proof of an edge or permission to paper trade. Old historical records are never overwritten, and 60 genuine forward sessions are still mandatory for eventual paper consideration.

## Paper controls
Automatic paper trading defaults OFF and requires BOTH Render environment variables MIDAS_PAPER_ORDERS_ENABLED=true and MIDAS_AUTO_PAPER_ENABLED=true after smoke tests and user authorization. Default dedicated paper budget $1,000 within a larger $100k sample account; max new position 20% of paper budget, max gross 60%, 8% sleeve drawdown pauses new risk and 10% triggers exit review, with an emergency kill switch. Orders use paper-only Alpaca, strict pending-order controls and idempotent client IDs. This prototype needs monitored fill/reconciliation testing before paper execution should be enabled. No live-money API endpoint exists.

## Important limitations
There is NO guaranteed always-on 24/7 process or future alpha guarantee on Render Free; it can sleep or restart. There is no genuine reinforcement-learning network, novel daily LLM deployed in the engine, 12-fold purged walk-forward research, international exchange order routing, politician/insider filing feed, or interactive LLM chat yet. The ChatGPT 5:30 AM coding automation may create a reviewed strategy if tools allow, but cannot guarantee a successful daily GitHub edit. A connection indicator alone does not prove the research worker is executing.

See docs/SCHEDULER.md to enable and verify runs, docs/DEPLOYMENT.md for credentials and local tests. No Oracle, Google Cloud or paid service is required. GitHub Actions runs regression tests, not the research scheduler.


## v0.5 strategy visibility and scheduler recovery

Strategies lists every registered ETF/parameter variant, including newly recorded signals with zero graded outcomes. Each variant has its own training folds and holdout diagnostics. Daily research audits the complete declared registry, while hourly search stays bounded at 12 variants and noon remains the dated hypothesis. Candidate selection is still locked on training folds before any holdout diagnostics are computed. The inspected leaderboard does not choose paper allocations.

Operational readiness now includes the persisted last scheduler tick, latest completed job, failed/stalled periods, and a stale heartbeat warning. The public health endpoint contains operational metadata only. A missed previous daily job can catch up on the next weekday tick without creating backdated forward signals. Failed jobs retry after five minutes, within the existing three-attempt cap. The dashboard proxy tolerates a longer Render cold start and prevents overlapping polls.

## Strategy evidence workspace

The proposed evidence workspace adds transparent historical scores, fund comparisons and per-variant benchmark/cost diagnostics. Selection now ranks each candidate's weakest training fold across base cost, four-times cost and delayed execution. A new training-resilience gate requires positive results in all six fold/scenario combinations. The first-55% boundary and independent forward gates remain. See [scoring rules, limitations and validation](research/evidence-workspace.md). Scores are for inspection and never select orders. These changes require review and deployment of both the frontend and backend.
