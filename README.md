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

Hourly and after-close research compare up to 12 predeclared variants from the newest reviewed strategy, the daily rotating family, and independent trend/mean-reversion controls. Noon remains a dedicated test of the newest reviewed strategy. The comparison pool is chosen **before** reading returns. Every parameter is scored only within the earliest 55% training prefix using two chronological training validation folds, with no holdout selection leakage.

At least **three distinct entries** in training, including **one entry in each validation fold**, and at least ten active validation bars are required to label a parameter selection informative. A holdout needs **five new entries** and **20 active bars** to enable bootstrap stress tests. Sparse/no-trade strategies receive `INSUFFICIENT_HOLDOUT_TRADES`, zero bootstrap simulations, null bootstrap quantiles, and fail the research gate. At the daily final, 10,000 scenarios run only if any candidate meets the holdout activity criteria. These are research screening criteria, not proof of an edge or permission to paper trade. Old historical records are never overwritten, and 60 genuine forward sessions are still mandatory for eventual paper consideration.

## Paper controls
Automatic paper trading defaults OFF and requires BOTH Render environment variables MIDAS_PAPER_ORDERS_ENABLED=true and MIDAS_AUTO_PAPER_ENABLED=true after smoke tests and user authorization. Default dedicated paper budget $1,000 within a larger $100k sample account; max new position 20% of paper budget, max gross 60%, 8% sleeve drawdown pauses new risk and 10% triggers exit review, with an emergency kill switch. Orders use paper-only Alpaca, strict pending-order controls and idempotent client IDs. This prototype needs monitored fill/reconciliation testing before paper execution should be enabled. No live-money API endpoint exists.

## Important limitations
There is NO guaranteed always-on 24/7 process or future alpha guarantee on Render Free; it can sleep or restart. There is no genuine reinforcement-learning network, novel daily LLM deployed in the engine, 12-fold purged walk-forward research, international exchange order routing, politician/insider filing feed, or interactive LLM chat yet. The ChatGPT 5:30 AM coding automation may create a reviewed strategy if tools allow, but cannot guarantee a successful daily GitHub edit. A connection indicator alone does not prove the research worker is executing.

See docs/SCHEDULER.md to enable and verify runs, docs/DEPLOYMENT.md for credentials and local tests. No Oracle, Google Cloud, GitHub Actions or paid service is required.
