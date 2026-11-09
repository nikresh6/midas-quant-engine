# November 9, 2026: lagged OU recovery, failed research candidate

Family ou_recovery. Stable variant ou_recovery:21:126. Asset IDs prefix the
variant with SPY, QQQ, IWM, TLT or GLD. Research only, never promoted by this run.

## Source and falsifiable hypothesis

Tim Leung, Xin Li and Zheng Wang, Optimal Multiple Trading Times Under the
Exponential OU Model with Transaction Costs, preprint submitted April 18, 2015.
Verified source: https://arxiv.org/abs/1504.04682
Abstract accessed November 9, 2026; full paper not read. Source_type: preprint.
The authors analyze trading thresholds under assumed exponential mean-reverting
price dynamics with transaction costs. This rule does not reproduce their
optimal stopping solution or establish that any ETF follows that process.

Original adaptation: estimate a local log-price equilibrium and recovery speed,
then buy a sufficiently depressed price only when the fitted recovery is fast
and its next-bar forecast exceeds a fixed cost hurdle. Mechanism hypothesis:
temporary price dislocations revert toward a stable local equilibrium. Strong
ETF trends, drifting equilibria, AR estimation bias, jumps and costs can defeat it.
An estimated coefficient below one is NOT a stationarity test.

## Review and distinctness

Exact repository nikresh6/midas-quant-engine, ID 1421413475, verified first.
Main and deployed Render backend were 5b399df8f3a05ccaf76bd532b9b0bd84cae77028.
All engine/research-doc local blobs matched main before editing. Reviewed the
11 registered families, dated hypotheses, 17 open PR summaries, recent failed
MAX/harmonic results and current pipeline/provenance/parameter interfaces.
No existing proposal estimates log-level AR equilibrium, half-life and stationary
scale. Existing reversion compares moving averages; pending conditional serial
reversal uses return autocorrelation and last-return sign, not log-price levels.
This is a different estimator and decision rule, not changed MA thresholds.

## Exact rule frozen before historical evaluation

Slow=126 prior closes EXCLUDING the decision close; use 125 adjacent log-price
pairs. Center log prices by subtracting the first prior log close. Regress next
log level on prior log level with intercept by ordinary least squares:
z = a + phi*x + residual. Flat reference variance <=1e-16 fails closed.
Require 0 < phi < 1 and mean squared residual >1e-16.
Equilibrium mu=a/(1-phi); stationary scale s=sqrt(mean(residual^2)/(1-phi^2));
half-life h=-log(2)/log(phi). These are fitted model quantities, not true parameters.

At the decision close use the same log-price origin. Enter or remain long only
if 1 <= h <= fast=21 bars, (current_log-mu)/s < -1, and
(1-phi)*(mu-current_log) > 0.0016. Otherwise exit to cash. Equality at deviation
or forecast cutoffs stays cash. Warmup, degenerate or non-mean-reverting fits
stay cash. Apply the signal only to subsequent returns, never its decision bar.
The .0016 forecast hurdle is a fixed heuristic, not a guaranteed net price return
or the paper's optimal transaction-cost boundary. No end-of-test liquidation.

Only (21,126) is registered. Thresholds were not adjusted after the results.
The rolling coefficient fit is a causal indicator computed on prior observations,
including previously observed OOS bars. It is NOT a globally frozen forecast
model. Parameter selection, strategy selection and acceptance scoring remain
first-55%-only. No future labels or OOS performance tuning enter the indicator.
Daily ETF hypothesis; hourly reuse remains exploratory and separately scored.
Finite replay uses 126 prior closes plus the decision close, with no persistent
position memory. Maximum weight and all execution constraints remain unchanged.

## Actual evidence

365 backend tests passed, one existing Starlette/httpx deprecation warning.
14 new test cases cover independent least-squares reference, lagged estimation,
both states, future mutation, prefix and bounded replay, scale invariance,
degenerate data, invalid parameters, next-return costs, holdout mutation leaving
training selection unchanged, registration and adaptive-child provenance lineage.
25 additional Node assertions passed through the unchanged frontend provenance
adapter for the five new asset IDs. No browser visual QA claimed.

Actual cached Alpaca SIP daily history: 2,728 bars per ETF, January 4, 2016 through
November 6, 2026. Reused actual cached bars, no new bar retrieval this premarket
run. Source-envelope SHA-256 hashes are in the adjacent JSON. Connector price
adjustment and corporate-action history remain independently unverified.
First 1,500 closes are training; chronological OOS starts December 16, 2021.
This holdout has been reused across ideas and is not an untouched program-level
evaluation. All results are retrospective diagnostics, not independent forward
observations, actual fills or paper sleeve P&L.

10,000 existing block-bootstrap paths per ETF, 50,000 total. Block size 10,
seed 2026. All five satisfy OOS minimum activity but fail overall qualification.
Every ETF fails positive stress and robust training. SPY and QQQ additionally
lack sufficient training validation activity. No gates are relaxed.

| ETF | OOS return | Buy/hold | Entries | Stress Sharpe p05 |
| --- | ---: | ---: | ---: | ---: |
| SPY | -14.00% | 56.12% | 29 | -1.176 |
| QQQ | 0.56% | 65.11% | 26 | -0.749 |
| IWM | 0.83% | 25.68% | 39 | -1.065 |
| TLT | -3.57% | -45.16% | 50 | -1.061 |
| GLD | -5.15% | 124.03% | 15 | -1.455 |

All five lose at 32bps costs and with one extra full-bar execution delay. The
control buys below the lagged 126-log-close sample mean minus one standard
deviation, without AR speed/equilibrium/forecast conditions. It outperforms the
new rule on SPY, IWM and GLD; the new rule does better on QQQ and TLT. This mixed
comparison and failed stress do not justify a profitability claim.

The JSON includes training folds and aggregate training scenarios, chronological
OOS, ETF/SPY benchmarks, historical windows, 16/32bps costs, extra-bar delay,
control and actual bootstrap outputs. Individual repeated training scenarios
are omitted with counts and reproducible in the runner. Buy/hold pays 8bps at
entry; the existing pipeline benchmark amortizes that cost across its period.
No cash interest, separately added dividends, interpolated bars or invented fills.

Reproduce: PYTHONPATH=engine python engine/scripts/evaluate_ou_recovery.py CACHE OUTPUT
CACHE contains sip-SYMBOL.json Alpaca connector envelopes for the five ETFs.

## Compatibility and provenance

No new dependencies, migrations, schema, input type, API or registry format.
Only core, dated registration, durable provenance, tests, runner and reports
change. Existing provenance adapter accepts runtime metadata. New coverage is
1/1 variant and 5/5 ETF identities; legacy coverage is not claimed complete.
Every adaptive descendant receives its actual parameters and existing parent
lineage, rather than inheriting a parent's independent evidence.

Pre-release authenticated registry: 11 families, 25 variants, 125 comparisons,
no errors. Staged: one family, one variant, five ETF rows. Use [skip netlify] for
backend-only publication and verify exact deployed revision plus authenticated
IDs and provenance afterward. Frontend source is unchanged. Pending frontend
releases may still be quota-blocked; adapter checks are not production visual QA.

Preserved first-55% selection, chronological reporting, 10,000 finalist stress,
60 genuine forward sessions, $1,000 paper cap, 20% per ETF, 8%/10% risk rules,
dual opt-ins, cash-only funding and permanent live-money prohibition. No trading
flags, approval records, orders, scheduler or infrastructure changed. This run
creates no independent forward sessions and no broker fills.
