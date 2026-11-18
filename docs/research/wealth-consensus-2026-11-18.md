# Wealth-weighted allocation consensus, 2026-11-18

## Frozen hypothesis and provenance

Stable family: wealth_consensus. Variant: wealth_consensus:11:126. Research-only, rejected for insufficient activity.

Source: Thomas M. Cover, [Universal Portfolios](https://isl.stanford.edu/~cover/papers/universal_portfolios.pdf). Accessed 2026-11-18, abstract and introduction equations 1-6. The accessed Stanford manuscript is dated October 23, 1996. Source type for our trading rule: original hypothesis, adapted from this method. The source weights fixed rebalanced allocations by accumulated wealth. Its guarantees do not transfer to our finite-window, discrete, binary adaptation.

At each completed close, compute 126 simple returns. Evaluate 11 equal-prior fixed ETF/cash weights 0, 0.1, ..., 1 through their frictionless virtual wealth. Use log wealth and normalized exponentials for numerical stability. The wealth-weighted mean ETF weight must exceed 0.55 to enter or retain long; otherwise exit to cash. Warmup is cash. Apply only to subsequent returns. Fast means expert count, slow means return-window length. Cash earns zero. Virtual expert wealth is a feature, not actual traded performance. Actual binary strategy changes incur costs.

Rationale: agreement across allocation experts might be more reliable than selecting a single hindsight winner. Favorable regime: persistent gains. Failure conditions: strong prior averaging suppresses exposure, reversals, missed mild trends, frictionless expert bias, cash carry assumptions and costs. Only positive ordered consistently adjusted closes are required; tested on SPY, QQQ, IWM, TLT and GLD daily bars. No parent strategy.

Distinctness: reviewed all 20 existing main families and dated hypotheses, 17 open PR summaries, and recent November 16/17 reports. This combines allocation experts by wealth, rather than voting across horizons (PR 22), risk scaling (PR 13), fitting news risk, serial returns, ranks or latent slopes. It shares a continuation thesis; no claim of independent returns. Registry metadata in engine/midas/provenance.py supplies stable family/variant rules and adaptive parent lineage.

## Actual historical evaluation

2,735 real Alpaca SIP daily closes per ETF, January 4, 2016 through November 17, 2026. Cached history extended with newly retrieved bars; two overlapping closes per ETF matched exactly. First 55% training, remaining 1,231 returns from December 22, 2021 chronological holdout. Holdout reused across research and therefore diagnostic, not untouched confirmation. No tuning after seeing results. Corporate-action adjustment not independently verified, no separate dividends or terminal liquidation.

| ETF | Holdout strategy | Entries | Buy/hold | Winner-only control | Positive-return control |
|---|---:|---:|---:|---:|---:|
| SPY | 0.00% | 0 | 58.05% | 30.61% | 28.18% |
| QQQ | 0.00% | 0 | 68.66% | 54.44% | 52.72% |
| IWM | 0.00% | 0 | 23.22% | -10.76% | -11.78% |
| TLT | 0.00% | 0 | -46.70% | -36.92% | -35.05% |
| GLD | 0.00% | 0 | 110.87% | 92.39% | 92.06% |

All five remain entirely cash in holdout. Standard 8bps, doubled/quadrupled cost and an additional bar delay all produce zero strategy returns. This is a failed activity test, not successful risk management. Winner-only control chooses the highest-wealth expert and uses the same >0.55 exposure threshold; positive-return control buys when current close exceeds the 126-bar-old close. Both use causal next-return execution and 8bps changes. No source evidence validates our fixed 0.55 threshold.

Finalist block-bootstrap request was 10,000 per ETF; actual scenarios executed: ZERO, because every candidate failed minimum holdout trades. Historical window diagnostics are in the JSON. No independent forward observations were created and no paper fills occurred in this evaluation. No candidate promoted. Existing 60-session requirement and all paper limits remain unchanged.

## Executed checks and compatibility

20 focused tests passed. Full backend suite: 522 passed, one existing Starlette deprecation warning. Full suite used an offline external-macro fixture and denied nonlocal network access; external macro integration was not tested. Six existing frontend provenance adapter tests and 25 new-variant metadata assertions passed. No frontend code changed or frontend build triggered. No actual visual browser test claimed.

Checks cover independent product oracle, strict threshold, permutation invariance, path dependence, extreme log-wealth stability, warmup, prefix invariance, future mutation, finite-window replay, price scaling, next-return timing/costs, invalid inputs, unchanged first-55% selection under holdout mutations, registry and adaptive lineage.

No schema/migration, scheduler, accounting, order, paper-flag or risk-gate edits. Existing authenticated strategy metadata path and frontend adapter support new provenance. Expected registry after release: 21 families, 35 variants, 175 ETF comparisons, up from 20/34/170. New provenance coverage: 1/1 variant and 5/5 ETF identities. Prior evidence is preserved.

## Reproduction

PYTHONPATH=engine python engine/scripts/evaluate_wealth_consensus.py CACHE docs/research/wealth-consensus-2026-11-18.json

CACHE contains original Alpaca envelopes sip-SYMBOL.json. Input SHA-256 digests are in the JSON; raw vendor data and credentials are not committed. Publication and actual deployment revisions must be verified separately from this report.
