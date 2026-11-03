# Research score and independence

`research-score-v1` is a transparent policy heuristic, not a fitted or statistically optimal forecast.

| Component | Weight | Definition / reason |
|---|---:|---|
| Risk-adjusted return | 25% | Positive reused-holdout Sharpe scaled to 2, clipped; bounded so extreme estimates cannot dominate. |
| Regime consistency | 20% | Profitable sufficiently populated causal trend/volatility buckets, at least three needed for full credit. |
| Training robustness | 20% | Passing existing training windows and execution-cost/delay controls. Monte Carlo summaries remain visible separately. |
| Drawdown | 15% | Linear penalty to 30% drawdown, clipped. Not a guarantee against future losses. |
| Evidence quality | 20% | ESS /252, entries /30, populated regimes /3, each capped at 1. |

ESS uses the positive autocorrelation sequence and a minimum ten-session dependence factor. This conservative policy also means daily research counts are not independent trade counts. Flat returns have ESS zero. Neither repeated windows nor simulation draws add independent sessions. Scores with fewer than five entries or ESS below 30 cap at 39. These thresholds are governance choices, explicitly testable and subject to review, not optimized claims.

A unique SHA-256 identity includes exact strategy identity, period, market-data fingerprint and score version. Repeated inputs are immutable/no-op inserts. A changed data vintage receives an audit row, not an additive confidence bonus. Latest scores are computed from the current unique time series, never sums across overlapping runs. ETF returns remain correlated; the dashboard never calls five ETFs five independent experiments.

Developing: insufficient entry/sample evidence. Evaluating: ESS >=60 and at least ten trades. Established: ESS >=252, >=30 trades, three regimes and >=60 genuine forward sessions. Established does not authorize paper execution. Confidence and current market fit are separate. The matcher remains research-only regardless of its rank.

Weekly retirement requires >=252 effective historical observations, >=30 entries, three regimes, >=120 genuinely weak forward sessions, and negative absolute and excess forward performance. A profitable niche (>3% and Sharpe >0.5) protects specialized strategies. At most ten can retire per weekly review; zero is normal. Retired rows remain in the registry and SQL, but cannot win automated parameter selection.

The first 55% boundary is frozen by actual session date at cohort admission. New bars never shift it into old holdout. Adaptive search skips unchanged training inputs, rather than repeatedly hunting more variants on the same data. A new reviewed training cohort or verified independent training evidence is needed to resume parameter evolution. Reused holdout evidence is never an untouched qualification set. New model definitions require a new model identity and new forward qualification.

Legacy forward rows are preserved with evidence_policy=legacy and excluded from qualification counts. New delayed-v3 decisions must be written after the close on their actual session date; they enter at the following close and first earn the next close-to-close return, with conservative 16-bps costs per active session. These are modeled observations, never broker fills. No prior timing-unverified outcomes are transferred to the new stream.
