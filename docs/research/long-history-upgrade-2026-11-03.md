# MiDAS long-history research upgrade

Research-only scope. No broker orders and no authorization to activate paper trading.

## Evidence and data provenance

- Public FRED graph CSV is ingested in bounded, retriable, one-series daily steps. GS10 (10-year Treasury yield) and CPIAUCSL (consumer-price index) support **retrospective** historical regime comparison. The analytics compare inflation year-over-year and the 10-year yield over available overlapping months, selecting up to five disjoint historical episodes. Dates and distances are displayed with source and vintage limitations.
- FRED values are **latest revised observations**, not archived release-time vintages. They are explicitly **ineligible** as causal selection, training, backtest, or paper execution inputs. No unverified observation should ever be interpreted as available to a historical decision maker.
- Restricted FRED series stay blocked for rights review. Failed feeds are retried after a five-day cooldown so another series can progress; the last sound data are retained.
- Inception-to-present Yahoo Finance ETF history is staged as a **separate provider cohort**, one ETF per daily cycle. Validation rejects pre-inception returns, stale and duplicate bars, gaps and truncated inception histories. Metadata are lightweight for dashboard reads.
- Staging never changes the existing live Alpaca SIP-adjusted 2016-onward strategy/forward history. Yahoo vendor adjustment remains independently unverified, and a deliberate reviewed cohort switch is required before historical strategy results can be requalified. Hourly IEX data are unchanged.
- Market-state price fingerprints run from completed bars, with a separate immutable bank namespace to avoid borrowing a previous provider cohort. The displayed 60-decision comparison uses frozen training and reports matched versus fixed-rule and buy-and-hold controls. It is **not independent forward evidence** and does not authorize paper orders.
- The 60 genuine forward-session threshold, broker reconciliation, risk guardrails and paper execution opt-ins are unchanged.

## Operations and rollout

The updated backend integrates the bounded historical ingestion into completed daily research, rather than loading a large feed on every API request. Initial FRED and ETF backfills therefore take multiple eligible daily cycles. A code deployment alone does **not** establish that data were fetched, that five market twins exist, or that 50 years of data appear in production.

The Netlify Market Conditions page displays actual retained macro and ETF coverage, contemporary price fingerprints, and separately labeled retrospective macro analogues and frozen-rule comparisons. Missing evidence must remain visibly unavailable.

### Validation checklist

1. GitHub Actions Python engine tests, Node frontend tests and production web build must all pass at the exact reviewed PR head SHA.
2. Confirm Render deployed the merged commit and /health returns storage connected, with no new research or scheduler errors.
3. Confirm the existing Netlify site published the new frontend and Market Conditions renders the added macro/ETF/control sections without client errors.
4. Confirm FRED actual observation first/last dates, staged ETF actual first/last dates, completed research jobs and model hashes from authenticated production evidence, not synthetic fixtures.
5. Confirm paper execution remains disabled and no unapproved vendor switching occurred.

If rollout checks cannot be performed from available credentials, report that limitation instead of claiming verified completion.
