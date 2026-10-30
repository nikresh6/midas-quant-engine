# Adjacent-block acceleration, October 30, 2026

Decision: reject for qualification. None of five selected ETF variants passes all gates. This is an unmerged source proposal, not deployed, with no orders, promotion, or forward observations created.

## Hypothesis

For h equal to 21, 42 or 63 completed bars, define recent return as P[t]/P[t-h]-1 and previous return as P[t-h]/P[t-2h]-1. Hold long only when recent return is positive and exceeds previous return. Otherwise hold cash. Comparisons use a fixed 1e-12 numerical tolerance so constant compound growth does not trigger on rounding. The signal has a finite 2h+1-close window and no retained state. Parameters were fixed before evaluation and selected only on the first 55% of prices.

This tests whether acceleration adds information beyond positive momentum. It differs from the registry's dual-positive-horizon rule, return-sign counts, serial reversal and the open horizon-consensus and drawdown-recovery proposals. Two paths with equal endpoint return can generate opposite acceleration signals; a unit test demonstrates this distinction.

Primary motivation: Diego Ardila-Alvarez, Zalan Forro and Didier Sornette, [The acceleration effect and Gamma factor in asset pricing](https://doi.org/10.1016/j.physa.2020.125367), Physica A 569 (May 1, 2021). The accessible publisher abstract/introduction describes differences between successive returns and links their effects to transient feedback regimes. This motivates the hypothesis but does not establish profitability for a daily, single-ETF, long/cash implementation. This is an adaptation, not a replication. No paper performance is attributed to MiDAS.

## Actual validation

Base main: e62cfc7cb434018e914724ba241c83f303da3fd7.
The full backend suite passed: **123 tests in 5.84 seconds**. Thirteen new cases cover adjacent-block arithmetic, positive momentum with deceleration, accelerating negative returns, constant returns, warmup, causal prefix invariance, finite replay, scale invariance, equal-endpoint path distinction, one-bar return alignment and costs, training-only selection, immutable registry, and parameter validation.

Actual Alpaca SIP connector prices: **2,722 closes per ETF**, January 4, 2016 through October 29, 2026. Cached responses through October 22 were supplemented by new October 23-29 responses. Price adjustments and consistency across data vintages are unverified. Performance is diagnostic only. The runner avoids the pipeline's assumed adjusted-data label.

The first 1,497 prices train; the final 1,225 returns are chronological OOS diagnostics. The historical holdout is reused across daily ideas and is not an independent program-level test. Overlapping training windows and bootstrap scenarios do not add independent observations.

| ETF | h | Holdout return | Max drawdown | Stress Sharpe p05 | Training |
| --- | ---: | ---: | ---: | ---: | --- |
| SPY | 63 | 6.75% | -17.39% | -0.68 | Fragile |
| QQQ | 63 | 25.81% | -19.24% | -0.39 | Robust |
| IWM | 42 | -18.27% | -29.39% | -1.10 | Fragile |
| TLT | 63 | -25.85% | -25.85% | -1.68 | Fragile |
| GLD | 63 | -8.12% | -28.27% | -0.81 | Fragile |

Every selected ETF had sufficient activity for **10,000 ten-session block-bootstrap stress scenarios**. All fail stress, drawdown and baseline-Sharpe gates; only QQQ passes robust training. Exact gate failures, trade counts, input hashes and metrics are recorded in the adjacent JSON.

A separate paired bootstrap compares each selected rule with positive recent momentum at the same selected h and same warmup, holdout and turnover costs. These controls are not independently tuned and the intervals are unadjusted diagnostics, not significance claims after multiple research attempts. The 5th-to-95th percentile annualized arithmetic excess interval is wholly negative for SPY and GLD, crosses zero for QQQ and IWM, and is positive for TLT. TLT still loses 25.85% over its holdout. Relative improvement alone is insufficient to qualify.

Results use 8-bps turnover costs and the existing close-to-next-close model. Shifting positions prevents using the return being predicted, but does not prove that an order can fill at the signal close. No claim is made about achievable fills, total returns, dividend treatment, or sleeve P&L.

## Reproduction and safeguards

Run from the repository root:
```sh
PYTHONPATH=engine python -m pytest engine/tests -q
PYTHONPATH=engine python engine/scripts/validate_acceleration.py INPUT_DIR OUTPUT_JSON
```

INPUT_DIR must contain actual connector JSON responses sip-SPY.json, sip-QQQ.json, sip-IWM.json, sip-TLT.json, sip-GLD.json and latest-sip.json. Raw input responses are not committed. Normalized hashes identify the evaluated snapshot. The runner writes only its report, not engine state.

The immutable October 16 entry is unchanged; unmerged historical proposals are not silently added to main. No UI, hosting, secrets, scheduler or risk-controller changes. Main's execution freeze, dual paper opt-ins, $1,000 paper cap, no shorting/margin, 8%/10% operational drawdown rules, 60 independent forward sessions and permanent live-money prohibition remain intact. The existing 15% historical research drawdown gate is distinct from operational sleeve limits. No orders enabled.
