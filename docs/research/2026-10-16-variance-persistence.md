# 2026-10-16: positive drift with return persistence

Status: RESEARCH_ONLY. The SPY holdout check failed. No promotion, broker orders,
fills, or deployment are implied by this source change.

## Prior review and new hypothesis

Reviewed main at `d64c579c637967a6bfd80e93aa8a5c7ab47fb4e3`: core, research,
pipeline, storage, paper controller, Alpaca client, both existing test modules,
deployment instructions and recent commits. The dated override registry was
empty; its five families were trend, reversion, breakout, momentum and
volatility-filtered breakout. This addition is a new family in this repository,
not a claim of a new academic discovery.

Hypothesis: positive drift may be more investable when multi-period return
variance indicates positive serial dependence. Use a heteroskedasticity-robust
variance-ratio statistic to distinguish persistent returns from noise. This
tests the distribution of overlapping returns rather than rotating moving
average, endpoint momentum or breakout parameters.

Evidence motivating a test, not evidence of profit:

- Lo and MacKinlay, [Stock Market Prices Do Not Follow Random Walks](https://www.nber.org/papers/w2168),
  NBER working paper 2168, 1987: variance-ratio tests on historical weekly stock
  returns motivate looking for serial dependence. Those results do not establish
  a contemporary daily ETF trading edge.
- Lo and MacKinlay, [The Size and Power of the Variance Ratio Test in Finite Samples](https://www.nber.org/papers/t0066),
  1988: finite-sample behavior matters. A short rolling window and an asymptotic
  threshold must not be interpreted as a calibrated probability of profit.
- The author-maintained open-source [arch VarianceRatio implementation](https://bashtage.github.io/arch/_modules/arch/unitroot/unitroot.html#VarianceRatio)
  provides a reference for overlapping, debiased and heteroskedasticity-robust
  definitions. This implementation uses NumPy already present in the engine and
  adds no dependency. Tests use a separate exact-rational arithmetic oracle.

## Frozen specification

The immutable `2026-10-16` registry entry contains family `variance_ratio` and
exactly `(q, closes) = (2,126), (4,126), (8,126)`. The same 126-close window
gives all candidates the same warmup. Select q using only the first 55% of price
observations. The one-sided threshold is fixed at 1.6448536269514722. It was not
adjusted after inspecting the holdout.

At each completed close, compute mean log return and the debiased overlapping
variance ratio. Hold long only when mean log return is positive and robust Z
exceeds the fixed threshold. Otherwise hold cash. Flat or effectively constant
return windows stay in cash. There are no shorts, leverage, fundamental-data
joins, future prices or fitted normalization statistics.

For N closes, n=N-1 log returns r, mean mu, and residuals e=r-mu:

```
v1 = sum(e^2) / (n-1)
m  = q * (n-q+1) * (1-q/n)
vq = sum((log(P[i+q]/P[i]) - q*mu)^2) / m
VR = vq / v1
delta[j] = sum(e[j:]^2 * e[:-j]^2) / sum(e^2)^2
se^2 = sum((2*(1-j/q))^2 * delta[j], j=1,...,q-1)
Z = (VR-1) / sqrt(se^2)
```

Centered returns are scaled internally for numerical stability; the common
scale cancels. A signal at close t affects return t to t+1, never t-1 to t.
This is a causal close-to-close research approximation, not a simulation of
an attainable closing-price fill after observing that close.

## Actual historical check

Retrieved 950 daily SPY bars through the connected Alpaca tool on 2026-10-16.
Request: IEX, ascending, limit 1000, start `2023-01-01T00:00:00Z`, end
`2026-10-16T00:00:00Z`. Returned bars span 2023-01-03 through 2026-10-15,
with unique ascending timestamps. Only that returned sample was used.
No 30-year coverage, consolidated feed, dividend adjustment or total-return
coverage is asserted; the connector does not expose an adjustment option.

Training ends at the 2025-01-31 close: 522 prices and 521 returns. The holdout
contains 428 returns ending 2025-02-03 through 2026-10-15. Training picked
q=8 using the existing pipeline Sharpe/drawdown score. All three training
scores and exact output are saved in
[the validation JSON](2026-10-16-variance-ratio-validation.json).

| Measurement | Selected strategy | Existing SPY baseline |
| --- | ---: | ---: |
| Holdout total return | 0.00% | 28.14% |
| Holdout annualized return | 0.00% | 15.72% |
| Holdout Sharpe | 0, undefined convention | 0.972 |
| Holdout maximum drawdown | 0.00% | -18.99% |
| Holdout invested sessions | 0 of 428 | 428 of 428 |

The signal never entered during this holdout. Zero drawdown therefore does not
demonstrate trading skill. Four of five research gates failed; only the drawdown
gate passed. This sample supplies no support for a profitable SPY edge. The
parameters remain frozen, rather than loosening the gate to manufacture trades.
No claim is made about QQQ, IWM, TLT, GLD or intraday performance.

Actually executed 10,000 moving-block bootstrap simulations, block length 10,
seed 2026. The existing bootstrap applies an additional uniform path-level
return penalty, including to cash periods. Its fifth-percentile CAGR was
-2.8314%, and fifth-percentile drawdown was -4.7612%. These describe that stress
assumption, not observed cash losses. Constant penalized paths have undefined
Sharpe; the engine's neutral 0 convention keeps the positive-Sharpe gate closed.
These simulations are not 10,000 independent historical backtests.

## Corrections required by this integration

- Candidate scoring now passes only the training prefix to the backtester.
  Both public research paths use at most the first 55%, including the standalone
  helper that previously defaulted to 70%. The winner alone receives OOS scoring.
- Pipeline holdout starts at `floor(N*0.55)-1` in return coordinates, consistent
  with the price-based split helper. The old return-based calculation could omit
  one boundary return. This was an omission, not observed overlap with training.
- Constant return paths previously produced enormous finite Sharpe scores from
  floating-point residual variance. Near-zero variance now follows the existing
  zero-Sharpe convention. Nonconstant samples retain their usual calculation.
- The paper sleeve is hard-capped at $1,000 even if its environment value is
  higher. Previously $1,000 was only the default. Lower requested caps remain
  respected. No environment values or execution flags were changed.

## Validation and safeguards

Baseline suite: 16 passed. Final command, run locally from `engine/`:

```
PYTHONPATH=. python -m pytest -q
```

Final suite: 47 passed. New checks cover the independent statistic oracle,
degenerate and invalid inputs, positive/negative persistence, alternating
returns, prefix and scale invariance for all three q values, lagged entry,
immutable dated metadata, actual training-prefix calls, holdout perturbations,
split accounting, constant-path metrics, the 10,000-finalist call, dual paper
opt-ins, the hard capital cap and 8%/10% risk allocation thresholds.

A synthetic, isolated SQLite test accumulates 59 forward observations for the
new family and verifies it remains ineligible. Historical bars cannot backfill
those observations. The existing independent 60-session forward shadow gate,
10,000-finalist requirement, 8% new-risk pause, 10% exit threshold, long-only
cash budgeting, dual opt-in flags and permanent paper-only broker URL remain.
Tests never contact a broker. The real-data check reads an export and never
writes to production storage or submits orders.

Reproduce from the same Alpaca connector JSON export, from `engine/`:

```
PYTHONPATH=. python scripts/validate_variance_ratio.py /path/to/export.json
```

The output records the exact input SHA-256 and boundaries. The raw market-data
export is not committed; a later provider response may include corrections.
Without the original export, a new retrieval is a new sample, not a guaranteed
byte-for-byte reproduction. Input SHA-256 used here:
`580bd52f80d10e7badd1e775cf9d345565b1fed5a5fd1f3236f4c84d58d9a4fa`.

Remaining limitations: repeated rolling tests are dependent; the 5% threshold
is not corrected for repeated testing or candidate search. Existing cross-symbol
finalist ranking uses OOS scores, and repeated daily reuse of historical data
means aggregate winners are not an untouched experiment. Forward shadow
observations are still necessary. Sparse IEX activity and unadjusted corporate
actions can distort serial dependence. Hourly metrics currently use the engine's
252-period annualization and are not comparable to daily annualized results.
Close-based costs omit spread variation, slippage and executable next-open fills.
No verified forward performance or profitable edge is established by this PR.
