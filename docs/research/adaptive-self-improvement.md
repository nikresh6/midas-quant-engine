# Adaptive strategy challengers, research only

MiDAS has two distinct strategy-development mechanisms:

1. The 5:30 AM scheduled GitHub research agent proposes, implements and tests
   genuinely new *families*. Its GitHub merge/deployment state remains
   independent from the market-data scheduler.
2. The after-close research engine attempts to *improve existing reviewed
   families* by creating a bounded one-day training-only parameter challenger.
   It cannot synthesize arbitrary Python, change execution rules or place orders.

## Daily adaptation algorithm

- Run the full registered ETF/variant audit on real completed price bars first.
- Rank prospective parent strategies using their training-fold scores only.
  No held-out return, displayed 0-100 evidence score or forward paper result
  is consulted by the adaptive parameter search.
- For the highest-training-scoring parents, try up to six deterministic nearby
  parameter sets (fast lookback +/-3, slow lookback +/-10) within validation
  bounds and the existing supported family rules.
- Evaluate parent and challenger on the same first 55% of each ETF's price
  history using the existing two chronological training-validation folds and
  cost/delay/history stress checks.
- Admit at most one challenger if at least three ETFs contain usable evidence,
  at least three ETFs improve, the mean training score delta is >=0.15,
  the challenger is training-robust on three ETFs, and no ETF regresses by >=1.
- Record the attempted comparisons and any accepted challenger in TiDB
  `engine_state`. Preserve an idempotent date-keyed decision record. Candidate
  library entries are limited to 60 additional variants to bound free compute.
- Each accepted variant has a new stable family/fast/slow identifier. Hourly
  and daily research then evaluate it alongside all existing variants.
  **Its forward observation count starts from zero**, never inherited.
- The dashboard displays the latest adaptive decision and its research-only
  status. No strategy becomes paper-eligible due to adaptation alone.

## What this does *not* mean

- Historical scores are not independent samples merely because the same
  historical data is reprocessed on multiple days.
- The dashboard's 0-100 score is a **latest saved historical evidence
  assessment**, not a cumulative probability of future profit.
- Optimized parameters may overfit. Reusing a sliding historical training
  prefix creates extra selection risk over time; research-only challengers
  therefore must pass independently observed 60-session forward qualification.
- This is parameter self-improvement, **not** arbitrary code rewriting,
  reinforcement learning or automated paper execution.
- Market-state analogue matching is a separate model proposed in PR #25.
  Nothing here claims it has been merged, deployed or expanded to use all
  adaptive variants.

## Operational verification

After deploying this commit, verify TiDB `adaptive:latest:v1`,
`adaptive:decision:<date>:v1` and `adaptive:variants:v1`, the dashboard
adaptive card, and completed daily and hourly jobs. Missing data or failed
training gates must produce a visible rejection without fabricated progress.
Compare jobs' actual `variants_evaluated` with
`registered_count * number_of_valid_ETFs`; measure Render CPU/time limits.
A passing CI suite does not confirm runtime deployment or actual profitability.
