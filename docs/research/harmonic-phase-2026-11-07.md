# November 7, 2026: fixed harmonic phase, rejected research candidate

Family harmonic_phase, variant harmonic_phase:20:120. Five stable asset keys use
SPY, QQQ, IWM, TLT or GLD followed by :harmonic_phase:20:120.

## Hypothesis, source and distinctness

Recurring liquidity demand might produce a locally stable price cycle.
This is an original, unproven economic hypothesis, not measured order flow.
The reference is the NIST/SEMATECH e-Handbook statistical discussion:
https://www.itl.nist.gov/div898/handbook/eda/section3/spectrum.htm
https://www.itl.nist.gov/div898/handbook/eda/section3/eda33r3.htm
Both pages were accessed November 7, 2026. NIST describes sinusoidal models and
trend removal. It provides no evidence that these ETF prices have profitable
cycles. This adaptation fixes frequency in advance instead of searching peaks.
Source_type is original hypothesis. Individual source author and publication
date were not verified; institutional attribution is NIST/SEMATECH.

Main and production were verified at 566da8c149bb1265c1ac3df0b9cc7cc51ce44c84.
All nine registered families and dated hypotheses, 17 open PR descriptions,
current pipeline/optimizer/provenance schema and recent reports were reviewed.
No existing proposal models a fixed harmonic phase. Unlike trend, extrema,
drawdown, sign pattern, variance-ratio or acceleration rules, this fits and
projects a sinusoidal component conditional on incremental fit beyond a trend.
No old hypotheses, historical evidence or open PRs are overwritten.

## Exact specification, fixed before inspecting results

Fast=20 is cycle period in completed bars. Slow=120 is the trailing count of
completed closes. Fit log prices to an intercept, linear time trend,
sin(2*pi*x/20), and cos(2*pi*x/20), x=0..119.
Separately fit intercept and trend only. Let improvement equal
1 - full-model squared error / trend-only squared error, clipped to [0,1].
Flat/pure linear log prices with trend-only squared error <=1e-16 stay cash.

Enter or retain a binary long position if improvement >=0.35 AND the fitted
log-price difference between x=120 and x=119 exceeds 0.0016. Otherwise exit cash.
Warmup is 120 closes. No shorting, margin or hidden state. Every decision uses
only a trailing closed window. Forecast refers to fitted prices, not a guaranteed
change from the actual last close. This is a fixed indicator, recomputed causally;
no future return labels, holdout optimization or frequency search are used.
Parameter selection and acceptance remain restricted to the initial 55%.
Apply positions only to subsequent returns. Test an extra-bar execution delay.

The 20-bar cycle is an arbitrary predeclared approximate trading-month rhythm,
not calendar month seasonality or evidence of actual fund flows. Hourly uses
remain exploratory and separate. It fails when cycles drift, jumps dominate,
missing sessions distort bar spacing, or in-sample fit mistakes noise for cycles.

## Actual test and data evidence

337 backend tests passed, one existing Starlette/httpx deprecation warning.
New synthetic tests compare an analytical sine-wave forecast and an independent
least-squares implementation, plus future mutation, prefix causality, finite
replay, scale invariance, degenerate trends, invalid parameters, next-bar costs,
training invariance and stable registration/provenance. Synthetic sine waves
prove executable behavior only, not alpha. Five additional Node assertions
checked the unchanged frontend metadata adapter with actual Python metadata.

Actual Alpaca SIP: 2,728 bars per ETF, January 4, 2016 through November 6, 2026.
Reused the November 6 download through November 5, then retrieved November 4-6
bars. Both overlapping closes matched exactly for every fund. One completed
session was appended per fund. This does NOT independently verify historical
corporate-action adjustments or add prospective model observations.
Source envelopes and SHA-256 hashes identify the actual inputs.

First 1,500 prices are training; chronological OOS starts December 16, 2021.
The holdout is reused across prior ideas and not a pristine program-level test.
All five stay cash in both training and holdout. Neither period ever meets the
35% incremental-fit threshold. No thresholds were loosened after the result.
The candidate is unqualified and not promoted.

The actual pipeline correctly reports zero stress scenarios and null stress
quantiles because there are no qualifying entries. Running 10,000 resamples of
all-zero returns would not provide useful trading evidence. The 10,000-finalist
requirement is unchanged; this candidate is not a qualifying finalist.
No independent forward sessions, broker orders or paper fills were created.

The adjacent JSON contains training folds and aggregate scenario checks,
chronological OOS, existing gates, ETF baseline, trend-only ablation,
16/32bps costs, extra-bar delay, and sampled/disjoint historical windows.
The active comparator is trend-only forecast >0.0016, removing the cycle and fit
gate while retaining the forecast threshold. It is reporting-only, not selected.
Passive comparison pays 8bps at entry. Existing pipeline baseline amortizes the
same 8bps across its period; both conventions remain explicitly separate.
Zero cash interest, no added dividends, no forced liquidation. These are
retrospective modeled returns, not fills or independent forward evidence.

Reproduce:
PYTHONPATH=engine python engine/scripts/evaluate_harmonic_phase.py CACHE OUTPUT
CACHE contains sip-SPY.json, sip-QQQ.json, sip-IWM.json, sip-TLT.json, sip-GLD.json
in Alpaca connector envelope format. No synthetic prices or gap interpolation.

## Compatibility and delivery

No migrations, dependencies, API signatures, storage formats, scheduler,
readiness implementation, risk controls or paper flags changed. The bounded
32-entry design cache contains only fixed matrices, never prices or labels.
Existing parameter-neighbor generation still validates each candidate separately.
Each accepted descendant has its own variant-specific provenance and lineage.

Authenticated pre-release overview verified nine families, 23 registered variants
and 115 asset comparisons with no errors. This change adds one family and one
seed variant, five ETF instances. Durable metadata is in engine/midas/provenance.py,
with exact rules, period meaning, source, regimes and parent lineage.
New-variant provenance coverage is 1/1; this does not claim complete legacy coverage.

No frontend source changes are needed. Netlify's latest production attempt still
reports exceeded account credits. Pending frontend changes are not yet deployed.
Use [skip netlify] for this backend-only research commit. Verify the exact Render
commit and authenticated new registry/provenance separately after publication.
