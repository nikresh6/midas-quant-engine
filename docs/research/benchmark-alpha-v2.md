# Benchmark-aware strategy research, v2

Goal: prefer strategies with repeatable, risk-controlled outperformance, while
keeping historical research and paper approval separate. This is an explicit
heuristic policy, not proof of predictive returns.

## Research score / 100

- 20% historical risk-adjusted return (Sharpe).
- 10% historical market-regime consistency.
- 15% training stress robustness.
- 10% historical maximum drawdown.
- 10% effective evidence, active entries and observed regimes.
- **25%** positive annualized CAGR excess versus the same fund held passively
  and SPY held passively, each with 50% of this component. +10 percentage
  points per annum earns full respective credit; <=0 earns none.
- **10%** positive information ratio of session-by-session strategy returns
  against those same two passive benchmarks; IR >=1.5 earns full respective
  credit.

Holdout returns are net of the strategy's 8-basis-point position-change costs.
Buy-and-hold has one 8-basis-point purchase cost at the start of the exact
evaluation window. To avoid accidental misleading SPY comparisons, SPY bars
must align exactly by session date. Missing SPY alignment earns no alpha points
and caps the score at 39; underperformance against both benchmarks caps it at
59. No scores are calibrated probabilities.

These historical scores are recomputed for *each* candidate from that
candidate's own held-out returns. The resulting 45% chronological holdout is
reused across research versions, not genuinely untouched since strategy ideas
have been inspected.

## Training-only candidate selection

Candidate parameters are selected using only the initial frozen 55% price
prefix. Existing worst-execution-scenario robustness remains central, with an
additional bounded score adjustment of up to +/-0.35 for the weakest of two
separate training validation folds' annualized excess returns versus the
fund's passive benchmark. Candidates not beating the ETF in both training
folds cannot satisfy robust training selection. No SPY holdout or model future
returns inform parameter selection. The cache evidence version is bumped to
invalidate older selected-parameter summaries. Existing outcomes are retained.

## Forward evidence

The real shadow ledger already tracks returns net of costs against the fund's
gross buy-and-hold close-to-close return. It now also reports SPY gross
buy-and-hold returns for the exact same already-resolved decision dates,
using existing resolved SPY shadow observations. Missing dates are explicitly
unavailable; they are never interpolated or backfilled. This adds no new
independent forward sessions and does not by itself qualify orders.

## Paper-trading readiness

No paper execution opt-ins or policies are enabled or relaxed by this change.
Genuine forward sessions must be at least 60, with >=20 active, positive
excess versus the underlying ETF, risk/stress controls, verified broker
reconciliation, matching model qualification and explicit account/model
approval. The system's portfolio-level SPY performance is not yet measurable
without executed paper orders. Beating SPY on every TLT/GLD sleeve is not a
necessary condition for diversified risk management, but aggregate portfolio
performance versus SPY is an essential evaluation once simulated or paper
portfolio observations are available.

Code changes alone do not establish that Netlify has published its new
frontend. Verify the active deploy and Render's running SHA separately.
