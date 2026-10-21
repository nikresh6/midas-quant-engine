# 2026-10-21: volatility-managed trend

Status: **rejected, research only**. No paper promotion, orders, deployment, or risk-setting change.

## Predeclared hypothesis

Require a positive 126-session price trend, then size the next session's long-only
exposure to a fixed 10% annual volatility target using the trailing 20, 40, or 60
completed close-to-close log returns. Exposure is capped at 100%, so the rule
cannot use leverage or shorting. The parameter winner is selected only on the
first 55% of observations.

The hypothesis combines two documented but distinct research observations:
time-series momentum has historically appeared across liquid futures, while
inverse-volatility scaling has improved risk-adjusted results in some factor
portfolios. This ETF implementation is an original, deliberately conservative
adaptation, not a replication and not evidence that either paper's result will
persist. Published counterevidence on volatility management is a reason to demand
strict out-of-sample and forward gates.

Primary references:

- Moreira and Muir, *Volatility-Managed Portfolios*, Journal of Finance (2017): https://doi.org/10.1111/jofi.12513
- Moskowitz, Ooi and Pedersen, *Time Series Momentum*, Journal of Financial Economics (2012): https://doi.org/10.1016/j.jfineco.2011.11.003
- Cederburg et al., *On the Performance of Volatility-Managed Portfolios*, Journal of Financial Economics (2020): https://doi.org/10.1016/j.jfineco.2019.11.003

## Point-in-time data and method

- 953 completed Alpaca IEX daily bars per ETF, 2023-01-03 through 2026-10-20.
- Universe fixed in advance: SPY, QQQ, IWM, TLT, GLD.
- Candidate volatility windows fixed in advance: 20, 40, 60 sessions. Trend horizon: 126 sessions.
- First 55% for training and chronological fold selection. Final 45% for reporting only.
- 8 bps turnover cost in the primary test; 16 and 32 bps sensitivity checks.
- 10,000 moving-block bootstrap simulations for selected candidates with sufficient trade activity.
- Reproduction script: `engine/scripts/validate_volatility_managed_trend.py`.
- Normalized source SHA-256: `bfb9e7abcb697a38b1f8751d5e4fa2702c7446dfb0b6080d1b5ccf7aa85142f7`.

## Actual selected-candidate results

| ETF | Window | Holdout return | Sharpe | Drawdown | Entries | Stress Sharpe p05 | Verdict |
|---|---:|---:|---:|---:|---:|---:|---|
| SPY | 20 | 6.14% | 0.43 | -11.13% | 7 | -0.84 | Failed |
| QQQ | 20 | 10.11% | 0.62 | -8.89% | 8 | -0.60 | Failed |
| IWM | 40 | -0.87% | -0.02 | -8.53% | 6 | -1.27 | Failed |
| TLT | 60 | -6.66% | -0.92 | -7.76% | 12 | -2.59 | Failed |
| GLD | 20 | 26.71% | 1.33 | -14.23% | 1 | N/A | Failed: insufficient trades |

No asset passed every research gate. SPY and QQQ failed stress positivity,
baseline Sharpe, and active-selection checks. IWM and TLT had negative holdout
returns. GLD's attractive point estimate came from one holdout entry and is not
statistically testable under the engine's minimum-activity rule. No result has
independent forward sessions yet.

## Decision

Register the dated hypothesis so the research engine can observe it honestly,
but do not promote it. The immutable rejection record prevents the same idea
from being rediscovered later as if it were new. Any future reconsideration must
use genuinely new forward sessions, retain the 60-session gate, and cannot alter
this historical evaluation.
