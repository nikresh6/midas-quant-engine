# November 12, 2026: negative-spell termination, failed qualification

Family spell_hazard, stable variant spell_hazard:8:126. Five asset IDs prefix
this with SPY, QQQ, IWM, TLT and GLD. Research-only. No promotion or orders.

## Source and distinct hypothesis

Rui Menezes and Sonia Bentes, Hysteresis and Duration Dependence of Financial
Crises in the US: Evidence from 1871-2016. Preprint submitted October 2, 2016.
Verified source: https://arxiv.org/abs/1610.00259
Abstract accessed November 12, 2026. Full paper not read. The authors model the
termination of consecutive monthly index declines and report duration-dependent
hazards. This does not establish a daily ETF trading edge.

Our original adaptation tests whether selling pressure exhausts at characteristic
negative-spell ages. It estimates a discrete conditional next-return distribution,
not the source's monthly continuous-time survival model. It is different from
three-return ordinal permutations: ordering within a fixed three-bar pattern is
irrelevant here, while the entire consecutive negative-run age matters. Unlike
lag-one correlation, it estimates a nonlinear age-specific termination rate;
unlike OU it assumes no price equilibrium. Unlike Bayesian mean shifts, it has
no latent segmentation or Gaussian return model. It is not a renamed pullback
threshold. The control removes age matching to test its incremental contribution.

Failure cases: long-spell samples are sparse; temporary selling may become a
structural decline; historical termination rates can change; a high termination
probability does not guarantee a positive mean payoff. Large adverse tails,
frequent entries and costs can overwhelm the apparent reversal pattern.

## Predeclared exact rule

Slow=126 completed simple returns, requiring 127 closes. At each decision close,
identify consecutive strictly negative returns. A zero or positive return resets
age to zero. An initial negative run with no observed preceding reset is
left-censored and excluded until a reset appears. If the current age is positive,
collect the already observed next returns after prior endpoints with exactly
that age. The current endpoint has no next label and is never included.
An unfinished historical spell can contribute an observed next outcome at an
earlier age; it is not falsely marked terminated. Zero ends a spell but contributes
zero, not a positive payoff, to the conditional mean.

Fast=8 minimum observed age-matched next outcomes. Termination estimate is
(number of nonnegative next returns + 1)/(sample count + 2), fixed Laplace
smoothing. Enter or retain long only if current age > 0, sample count >=8,
termination estimate >0.60 and mean next simple return >0.0016. Otherwise cash,
including unknown starts, warmup and empty samples. Strict inequalities.
All thresholds were fixed before evaluation and not changed after failure.

Signals apply only to subsequent returns. The rolling estimator can use earlier
holdout observations once they exist in time, but never future labels. This is
a causal rolling indicator, not a globally fitted frozen model. Parameter
selection and qualification remain restricted to first-55% training. Daily bars
are the hypothesis; hourly application is exploratory and kept separate.

## Review and schema compatibility

Verified nikresh6/midas-quant-engine, ID 1421413475. Main and initial Render
health both reported bf28453d0d5d8d22df3b635f72b7eb96b5c2623b.
Reviewed the 14 registered families, immutable dated hypotheses, latest report,
all 17 open PR summaries, core/registry/provenance and existing pipeline behavior.
Every baseline engine blob was verified against current main before editing.
Initial authenticated registry: 28 variants and 140 ETF comparisons, no errors,
paper execution false. New seed totals: 15 families, 29 variants, 145 comparisons.

Only core, dated registration, provenance, new tests, diagnostic runner and
report files change. No schema, migration, dependency, scheduler, API shape,
execution flags, limits or frontend changes. The existing provenance adapter
uses exact variant IDs, with unknown fields remaining explicitly undocumented.
The pending frontend release is preserved, without a redundant Netlify build.

## Actual tests and historical evidence

410 backend pytest cases passed, including 16 new cases. New tests use an
independent backward-scanning oracle; test left and right censoring, exact
age matching, zero-return endings, count minimums, invalid inputs/parameters,
prefix/future mutation, bounded replay, scaling, next-return costs, first-55%
training invariance after holdout mutation and adaptive provenance lineage.
One existing Starlette deprecation warning remains. Six frontend provenance
tests and 25 metadata-adapter assertions passed. No production visual QA claimed.

Real Alpaca SIP input: 2,731 daily bars per ETF, January 4, 2016 through November
11, 2026. Cached history through November 6 extended with fresh November 9-11
observations; two overlapping closes matched exactly per ETF. No interpolation.
Input-envelope SHA256 hashes are recorded in JSON. Raw provider data not committed.
Corporate-action adjustment consistency is NOT independently verified, and the
connector has no explicit adjustment option. The report overrides the generic
pipeline source label so it does not falsely claim adjusted data verification.

First 1,502 closes are training; chronological OOS begins December 20, 2021.
The holdout has been reused across earlier ideas, so this is retrospective
research, not an independent program-level holdout. No new forward observations
or actual fills were created by this run.

| ETF | OOS cumulative return | Buy/hold | Entries | Stress paths | Sharpe p05 |
| --- | ---: | ---: | ---: | ---: | ---: |
| SPY | -16.66% | 65.09% | 45 | 10,000 | -2.141 |
| QQQ | -12.31% | 79.22% | 82 | 10,000 | -1.464 |
| IWM | -10.07% | 31.48% | 70 | 10,000 | -1.522 |
| TLT | -8.08% | -46.39% | 47 | 10,000 | -2.000 |
| GLD | 2.48% | 117.45% | 127 | 10,000 | -0.862 |

All five fail robust training, stress positivity and the two-positive-fold gate.
Actual 50,000 moving-block-bootstrap scenarios total, block 10, seed 2026.
Resampling does not add independent market sessions or certainty of profitability.
At 32bps costs all five lose: -32.90%, -40.89%, -35.78%, -26.85%, -44.21%.
An extra full-bar delay gives 0.78%, 17.60%, 11.34%, -8.29%, -3.42%, indicating
large timing sensitivity. This is not a next-open or broker-fill simulation.

Control: pool all observed negative-spell ages instead of matching the current
age, keeping censoring, minimum count and thresholds unchanged. Control returns
are -5.37%, -5.92%, -2.89%, 3.74%, 1.50%. Age conditioning loses to this simpler
control on four of five funds. No retuning or promotion follows the failure.

JSON includes training folds, historical windows, ETF/SPY baseline comparisons,
16/32bps cost stress, delay and controls. Buy/hold pays 8bps initially; pipeline
baseline amortizes entry cost. No separate dividends, cash interest or forced
end liquidation. Modeled returns are not dollar sleeve P&L, forward returns or fills.
Reproduce: PYTHONPATH=engine python engine/scripts/evaluate_spell_hazard.py CACHE OUTPUT
CACHE contains actual Alpaca sip-SYMBOL.json envelopes for the five ETFs.

## Provenance and release

Durable registry engine/midas/provenance.py records source type, title, URL,
authors, publication/access dates, original adaptation, mechanism, exact rules,
parameters, timeframe, markets, data requirements, regimes and parent lineage.
Coverage for new work: 1/1 variant and 5/5 ETF identities. No accepted adaptive
challenger is created, and no claim of full legacy provenance coverage is made.

Publish only these reviewed research files with a main-head concurrency check
and [skip netlify]. Verify exact backend commit and authenticated new IDs after
publication; a successful push alone is not a deployed release. No new frontend
build or unrelated hosting change. Preserve all paper-only safeguards, including
60 genuine forward sessions and the permanent live-money prohibition.
