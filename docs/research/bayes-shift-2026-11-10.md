# November 10, 2026: Bayesian single-break drift, failed candidate

Family bayes_shift, variant bayes_shift:21:126. Asset keys prefix the variant
with SPY, QQQ, IWM, TLT or GLD. Research-only, no promotion.

## Source, mechanism and distinctness

Ryan Prescott Adams and David J.C. MacKay, Bayesian Online Changepoint Detection,
preprint submitted October 19, 2007: https://arxiv.org/abs/0710.3742
Abstract accessed November 10, 2026. Full paper not read. The source models
uncertainty about changes in a sequence's generating process and current run
length. It does not establish ETF trading profitability.

This is an original finite-window zero/one-break Gaussian adaptation, not a
replication of the paper's online run-length recursion. Hypothesis: a newly
established positive mean-return regime may persist enough to cover costs.
Unlike CUSUM's threshold counters, it compares integrated model evidence across
all eligible splits and a no-change explanation. Unlike adjacent-block
acceleration, no single break date is selected or fixed. Unlike moving averages,
OU equilibrium, variance ratios, ordinal patterns or harmonic cycles, it measures
posterior uncertainty about regime segmentation. It has bounded replay rather
than state inherited from an arbitrary historical start.

Failure cases: heavy tails, variable volatility, multiple breaks, transient
regimes and a wrong fixed noise scale can invalidate the posterior. The posterior
is conditional on those assumptions, not calibrated odds of trading profit.

## Repository review and compatibility

Verified nikresh6/midas-quant-engine, ID 1421413475. Main was
c7c88840e29a28336facf53932a3e5521b5abf8f, incorporating the staged November 14
score-explanation UI. Render still served f8a1b0fb76292e3c1471ebe8a316b587b8254a2b.
All baseline engine blobs matched main. Reviewed the 12 registered families,
dated hypotheses, 17 open PR summaries, recent OU/MAX reports and current
registry/provenance/pipeline contracts. Existing UI release changes are preserved,
not overwritten or deployed to Netlify by this backend-only research change.
No schema migration, dependencies, new input type or storage/API format change.

## Exact rule fixed before evaluation

Fast=21 is BOTH minimum segment length and prior mean precision in observation
units. Slow=126 is the trailing count of completed log returns, requiring 127
closes. Assume independent returns with known sigma=0.01 per bar. Each segment
mean has prior N(0,0.0001/21). These choices are arbitrary predeclared modeling
assumptions, not empirically validated noise estimates.

Prior probability 0.5 on no change; remaining 0.5 divided uniformly over split
positions k=21..105, 85 possibilities. Each split has independent mean priors on
its two segments. Integrate the unknown means analytically. For segment length
n and return sum S, the log marginal term, omitting shared constants, is
-0.5*log(1+n/21) + S^2/(2*0.0001*(n+21)).
The no-break score uses n=126; break scores sum both segments' terms and subtract
log(85). Common prior 0.5 and global squared-return terms cancel. Normalize via
max-shifted exponentials. Conditional latest-segment mean posterior is normal
with mean S/(n+21) and variance 0.0001/(n+21).

Enter or retain long only if posterior probability of any break is >0.5 AND
model-averaged P(current mean >0.0016) is >0.8. Otherwise cash, including ties and
insufficient history. The mixture includes the no-break hypothesis. No shorting,
margin or persistent position state. Decisions apply to subsequent returns only.

Only seed (21,126) is registered. No thresholds changed after viewing results.
Local inference uses completed data available at each close, including earlier
OOS observations. It is a causal indicator, not a globally frozen fitted model.
First-55% parameter selection and acceptance scoring are preserved. Holdout
performance never tunes the priors, noise, thresholds or split selection.
Daily hypothesis; hourly use is exploratory with the same fixed 1% per-bar scale,
which is particularly likely to be misspecified. Timeframes remain separate.

## Tests and actual historical evidence

379 backend pytest cases passed, one existing Starlette/httpx warning. Fourteen
new cases cover an independent full Gaussian covariance marginal-likelihood
oracle, positive/negative/flat states, prefix and future mutation, bounded replay,
scale invariance, next-return costs, invalid inputs/parameters, training invariance
under holdout changes and variant-specific metadata/parent lineage.
Eleven current frontend score/provenance tests and 25 new runtime-metadata
adapter assertions passed. No Next.js build or production browser QA claimed.

Actual Alpaca SIP: 2,729 daily bars per ETF, January 4, 2016 through November 9,
2026. Cached history through November 6 extended using a fresh November 5-9
request. Two overlapping closes matched exactly per ETF; one new session was
appended to each. No interpolation. Envelope SHA-256 hashes are in the JSON.
Overlap agreement is NOT independent corporate-action adjustment verification.
Connector adjustments remain unspecified and unverified.

First 1,500 closes for training; chronological OOS starts December 16, 2021.
The holdout is reused across prior research and is not pristine program-level
evidence. No independent forward sessions or actual broker fills were generated.

| ETF | OOS cumulative return | Buy/hold | New entries | Bootstrap paths |
| --- | ---: | ---: | ---: | ---: |
| SPY | 0.00% | 59.81% | 0 | 0 |
| QQQ | -1.80% | 70.96% | 8 | 10,000 |
| IWM | -1.54% | 29.74% | 1 | 0 |
| TLT | 0.00% | -45.13% | 0 | 0 |
| GLD | -8.49% | 128.25% | 2 | 0 |

All five fail overall qualification and robust training. QQQ's actual 10,000
block-bootstrap paths have fifth-percentile Sharpe -1.223, block size 10, seed
2026. Other ETFs correctly skip stress for insufficient OOS entries; no fake
10,000-path confidence is attached to an inactive or sparse strategy.

At 32bps costs the three active ETFs remain negative. One extra-bar delay turns
their point estimates positive, highlighting timing sensitivity rather than
robustness; all qualification gates remain unchanged. The no-change ablation
uses the same prior, fixed noise and 0.0016/80% mean-probability threshold but
removes break inference. It beats this candidate on QQQ, IWM and GLD, with both
rules inactive on SPY/TLT. The new segmentation adds no convincing value here.

The JSON records full fold aggregates, chronological OOS, controls, ETF/SPY
benchmarks, 16/32bps costs, delay, historical windows and actual stress results.
Repeated training scenario details are omitted with a count and reproducible.
Buy/hold pays 8bps at entry; existing pipeline baseline amortizes that across
the period. No separately added dividends, cash interest or forced end sales.
These are modeled strategy returns, not dollar sleeve returns or fills.

Reproduce: PYTHONPATH=engine python engine/scripts/evaluate_bayes_shift.py CACHE OUTPUT
CACHE contains actual Alpaca connector sip-SYMBOL.json envelopes for five ETFs.

## Provenance, safety and release

Durable registry engine/midas/provenance.py explains exact rules, assumptions,
source access, parameters, timeframe, favorable/failure regimes and lineage.
Coverage for new work: 1/1 variant, five ETF identities; not a claim of complete
legacy coverage. No accepted adaptive challenger is created by this run.
Pre-release authenticated runtime: 12 families, 26 variants, 130 comparisons,
no errors. Staged addition: one family, one variant, five ETF comparisons.
Verify exact deployed commit and authenticated new IDs/provenance after publishing.

Use [skip netlify]. No frontend changes or new preview builds. Pending UI
visibility cannot be inferred from adapter tests. Preserve the November 14
release work and hosting quota restrictions. No trading flags, orders, approval
records, risk controls, schema, scheduler or unrelated infrastructure changed.
The 60 genuine forward-session gate and all paper-only limits remain intact.
