# Alternative fund evidence and validation

December 7, 2026. Research only. No broker orders, environment changes, approvals, or historical decision rewrites.

## Discovery vs. decision
- USAspending: 30 issuers and selected subsidiaries, positive transaction obligations >= $1m. An action date is NOT a publication date, and an obligation is NOT recognized revenue. The existing v2 rubric requires annual revenue filed as of the decision date to qualify a contract candidate. $25k minimum Form 4 purchases, ten issuers per rotating cohort, bounded filing requests and six-hour successful-scan cache.
- Congressional: QuantEngines first; CapitolStockWatch (https://www.capitolstockwatch.com/, CC BY 4.0, https://creativecommons.org/licenses/by/4.0/) fallback on stale/error. Both are research-only until original filings are verified. No third-party availability or freshness guarantee.
- Buy score >=75, coverage >=75%, watch >=55; unchanged thresholds. Scores are heuristics, not probabilities. Missing revenue blocks contracts; disclose why. A score may be high but ineligible. Keep existing v1 records intact.

## Calibration and learning
Synthetic reachability tests compare the same $500m obligation against $5bn and $500bn revenue. This is a unit test, not historical evidence of alpha. Real historical calibration needs point-in-time first-publication timestamps, filing vintages and corporate-action-adjusted market data. Do not use action dates as publication dates or fabricate backtest observations. The dashboard reports realized five-session excess by frozen decision-time score bucket, as observations mature. For the current rubric, record 5/10/28 trading-session outcomes from next open, net of costs vs SPY; 28 trading sessions is not the actual fund's 28-calendar-day exit. Only nonoverlapping entry cohorts enter weight training and prospective challenger testing. Retain prior rubric records but exclude them from new weight selection. Sparse samples may prevent changes indefinitely.

## Performance
SPY adjusted-close benchmark uses the first common complete fund session as anchor, one adjustment vintage per refresh. Gaps stay missing. Forward simulated corporate-action accounting uses Alpaca market data, pre-ex-date holdings snapshots, ex-date dividend receivables, actual payable dates, split-adjusted quantities/cost basis and idempotent action IDs. The provider can report actions late (https://docs.alpaca.markets/us/reference/corporateactions-1). Late splits, missing historical entitlement, foreign/unknown currency, unsupported actions, incomplete feed and due-bill cases block affected fund simulation rather than guessing. Cash distributions on already-sold holdings use stored prior-session entitlement. Historical snapshots/fills are not rewritten. Fractional split entitlements are simulated; cash-in-lieu and provider corrections are not independently verified. No claim of complete total-return accounting or a verified live corporate action until the source is tested in production.

## Release gates
Full engine and frontend CI, resolve overlap with operational-hardening PR #39, verify Render and Netlify production versions, and inspect actual source statuses after a successful scheduled run. No threshold relaxation, retrospective fills, or live trading. No claim of historical calibration or independent forward performance before evidence exists.
