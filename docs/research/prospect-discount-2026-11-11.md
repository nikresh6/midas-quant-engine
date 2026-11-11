# November 11, 2026: prospect-distribution discount

Research-only, failed qualification. Family prospect_discount, stable variant
prospect_discount:5:125. Five ETF identities prefix this with SPY, QQQ, IWM, TLT
or GLD. No promotion, forward evidence, broker fills or trading flag changes.

## Source and hypothesis

Nicholas Barberis, Abhiroop Mukherjee and Baolian Wang (2016), Prospect Theory
and Stock Returns: An Empirical Test, Review of Financial Studies.
Verified author-hosted paper: https://nicholasbarberis.github.io/bmw17b.pdf
Accessed November 11, 2026: abstract and sections 1.1-1.2, including equations
3-8. The paper links investor preferences for historical return distributions
to subsequent stock returns. Its empirical construction uses sixty monthly
market-excess returns. Its preference parameters are curvature .88, loss
multiplier 2.25, gain probability exponent .61 and loss exponent .69.

This original ETF time-series adaptation uses raw five-bar outcomes, a shorter
window, normalization and a fixed threshold. It is NOT a replication or evidence
that the published stock result transfers to ETFs. The hypothesis is that
unappealing return distributions discourage demand and may offer a subsequent
premium. Persistent fundamental declines, an inappropriate zero reference,
ETF arbitrage, unstable tail estimates and turnover may defeat the idea.

Distinctness: the full ranked gain/loss distribution enters a nonlinear value
functional. Unlike MAX cooling, changing intermediate losses while holding the
maximum fixed changes this score. Unlike downside balance, it does not use
squared negative-return shares. Unlike reversion or OU, there is no price-level
equilibrium or deviation. This behavioral distribution preference is related
to lottery-demand work but is not another maximum-return threshold.

## Frozen executable rules

Fast=5 return intervals per block. Slow=125 completed return intervals of warmup.
At each decision close take 25 consecutive nonoverlapping five-bar simple returns
ending at that close. For other valid parameters take floor(slow/fast) blocks,
discarding the oldest remainder. At least ten blocks are required. Each block
has equal empirical probability, but overlapping daily decision windows are
NOT independent observations. Hourly application remains exploratory.

Sort outcomes ascending. For losses use cumulative lower-tail probability
weight differences with exponent .69; for gains use upper-tail differences
with exponent .61. Weight function w(p,g)=p^g/(p^g+(1-p)^g)^(1/g).
Value is x^.88 for gains and -2.25*abs(x)^.88 for losses. Normalize the weighted
sum by mean(abs(return)^.88). Flat windows score zero. Enter or retain long
only if normalized value < -1, otherwise cash. Warmup is cash. This threshold
and normalization are our predeclared choices, not published optimal settings.
Signals earn only the following bar's return; there is no shorting or leverage.
No parameter or threshold was revised after viewing the results.

## Repository and implementation review

Verified exact nikresh6/midas-quant-engine, repository ID 1421413475.
Base main and initial Render health revision were
 d31df984c6167c644a22a2108632c45e626bc8cf.
Reviewed registered families, dated hypotheses, all 17 open PR summaries,
latest Bayesian report, core, pipeline, provenance and current integration tests.
All unchanged engine blobs matched this main revision. Source and tests for
November 10 were restored from GitHub, rather than trusting an older local copy.
Initial authenticated registry: 27 variants, 135 ETF comparisons, no API errors,
paper execution false. New seed totals: 14 families, 28 variants, 140 comparisons.
No schema, dependency, migration, input contract, execution policy or API shape
change. Existing provenance adapter accepts the new per-variant metadata.
Frontend source remains untouched, preserving the pending UI release.

## Tests and historical diagnostics

394 backend pytest cases passed, including 15 new cases: grouped-CDF independent
oracle with ties, outcome permutation and scaling, known distributions, exact
block endpoints and remainders, prefix/future mutation, bounded replay, price
scaling, next-return costs, invalid parameters/data, holdout-mutation training
invariance and adaptive-lineage provenance. One existing Starlette deprecation
warning remains. Six frontend provenance tests and 25 new metadata-adapter
assertions passed. An initial frontend test invocation failed because the local
test directory was absent; the exact current-main test was fetched and rerun.
No production desktop/mobile visual validation or frontend build is claimed.

Actual Alpaca SIP: 2,730 daily bars per ETF, January 4, 2016 through November 10,
2026. Cache through November 6 extended with newly retrieved November 9-10
bars; two overlap closes per ETF matched exactly. No interpolation. Connector
adjustment status and corporate actions are NOT independently verified.
Input envelope hashes are recorded in the JSON. No prices are committed.

First 1,501 closes are training. Chronological holdout starts December 17, 2021.
The same historical holdout has been reused across research ideas; this is
retrospective diagnostic evidence, not independent program-level validation.
Daily indicator calculations use only already observed closes. No future
outcomes enter parameter selection or the score. The live forward gate is intact.

| ETF | OOS cumulative return | Buy/hold | Entries | Bootstrap paths | Stress Sharpe p05 |
| --- | ---: | ---: | ---: | ---: | ---: |
| SPY | 12.16% | 60.64% | 21 | 10,000 | -0.662 |
| QQQ | 22.55% | 74.29% | 24 | 10,000 | -0.432 |
| IWM | -0.43% | 31.51% | 31 | 10,000 | -0.736 |
| TLT | -19.83% | -45.81% | 69 | 10,000 | -1.281 |
| GLD | 4.72% | 119.47% | 24 | 10,000 | -1.181 |

All five fail robust training and positive stress Sharpe. Actual stress total
50,000 block-bootstrap paths, 10,000 each, existing block 10 and seed 2026.
These resample historical returns; they are not fresh market observations.
At 32bps costs, returns are respectively 1.37%, 9.18%, -14.26%, -42.46%, -6.69%.
One extra bar of delay produces 19.67%, 9.83%, 28.48%, -22.51%, 3.02%, showing
material timing sensitivity. Delay is a close-based sensitivity, not next-open
execution. The no-probability-weighting control retains loss aversion,
curvature, normalization and threshold. It returns -0.80%, -1.43%, 10.95%,
-20.26%, 7.69%, so the proposed component is not consistently beneficial.

JSON includes folds, gates, baselines, historical windows, costs and delays.
Buy/hold pays 8bps initially; pipeline baseline spreads that cost across bars.
Zero-interest cash, no separately added dividends or end liquidation. Results
are modeled strategy-stream returns, not sleeve P&L, forward outcomes or fills.
Reproduce: PYTHONPATH=engine python engine/scripts/evaluate_prospect_discount.py CACHE OUTPUT
where CACHE contains actual sip-SYMBOL.json Alpaca envelopes for five ETFs.

## Provenance and delivery

engine/midas/provenance.py durably describes source type/title/URL/authors,
access/publication dates, original adaptation, mechanism, exact entry/exit,
parameter meanings, timeframe, regimes, data needs and parent lineage.
New provenance coverage: 1/1 variant and 5/5 ETF identities. This is not a claim
of complete legacy source documentation. Existing source-truth registry and
historical evidence are preserved. No new accepted adaptive challenger.

Research publication uses a main-head concurrency check and [skip netlify].
Backend deployment must be checked for the actual commit and authenticated
new IDs. Successful publication alone is not proof of deployment. No frontend
change or new preview build is necessary. No risk gate or paper flag was changed.
