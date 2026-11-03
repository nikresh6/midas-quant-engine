# Market matching and paper readiness

This proposal implements the previously missing historical market-state matching layer. It does not establish a profitable strategy or enable paper orders. Main remains frozen pending explicit release authorization and evidence.

## What changed

- A frozen reference bank is built from the first 55% of history. States use 20- and 63-session returns, 20-session volatility and 63-session drawdown.
- Today is matched to at most 12 historical states within a standardized distance of 2. Matches are separated by at least 10 sessions and all five-session labels must already be complete. Fewer than eight matches means cash.
- Five fixed rules compete: trend, reversion, breakout, momentum and volatility. The score is matched mean net return minus one standard error. It is an uncertainty penalty, not a calibrated profit probability. A nonpositive best score also means cash.
- No knobs were tuned to the displayed holdout or a 50% annual return target. The model can be wrong; the first diagnostic evaluation rejected it.
- Reference features, scaler, labels, training boundary and configuration are persisted once per model version and symbol. The model does not continually retrain on the reused holdout. Any change to rule definitions, features or execution assumptions requires a VERSION bump, revalidation, and a fresh forward journal.
- The daily research job calls matching and stores results. Catchup/manual verification can evaluate history but cannot backdate decisions. No hourly duplicate run creates new evidence.
- The independent forward journal saves decisions once, observes an entry close one full bar later, and resolves a return at the following close. The new model starts at zero sessions. Old seed-strategy observations are not transferable.
- Overview and Research lab show current choice, reason, features, matching historical dates, rule scores, historical metrics, independent forward evidence, and explicit blockers.
- A read-only paper ledger reconstructs the $1,000 logical sleeve from owned broker fills and attributable dividends. Order submission no longer saves requested quantity as an actual holding. Partial fills, cancellations, duplicate activities, unknown corporate actions, ambiguous intents, external overlapping trades, missing fills and position mismatches are handled or blocked explicitly.
- A separate gated paper policy uses fresh quotes, limit orders, confirmed cash only and 20% maximum allocation per ETF. It sells before spending proceeds, blocks pending/unowned orders, cancels owned pending orders before risk reductions, and never retries an ambiguous submission automatically. A reviewed approval record with exact model IDs and account ID is mandatory in addition to both opt-ins. No approval was created and no flags were changed.
- The monitor persists an observed high-water mark and reports half allocation at 8% drawdown and zero at 10%. These are monitoring outputs while execution is frozen, not a claim that exits have been executed.

## Actual validation, October 30, 2026

Base main: e62cfc7cb434018e914724ba241c83f303da3fd7.

- 163 backend tests passed in 4.68 seconds.
- 21 existing frontend tests passed.
- Next.js production build passed.
- Browser visual/interaction testing could not run because Chromium downloads were truncated/invalid. No screenshot or visual-pass claim is made.
- The initial isolated checkout accidentally retained tests from the separate, unmerged acceleration proposal. Those unrelated files caused 11 unknown-family failures. They were removed from this proposal. Two legacy tests that forbade even reading storage were updated to assert that flags and a nominal cap cannot bypass the new approval gate. The final full suite passed.
- Actual Alpaca SIP connector closes: 2,722 per ETF, January 4, 2016 through October 29, 2026.
- First 1,497 prices form the training prefix; 1,223 delayed holdout returns are evaluated.
- 10,000 ten-session block-bootstrap scenarios per ETF. The full five-ETF diagnostic took approximately eight seconds locally; this is not a Render runtime guarantee.
- No independent forward sessions, broker fills, broker reconciliation success or orders were fabricated.

| ETF | Holdout cumulative return | Annualized return | Max drawdown | Qualified |
| --- | ---: | ---: | ---: | --- |
| SPY | -17.72% | -3.94% | -26.14% | No |
| QQQ | -3.36% | -0.70% | -14.18% | No |
| IWM | -16.07% | -3.54% | -33.91% | No |
| TLT | -5.96% | -1.26% | -8.19% | No |
| GLD | -11.26% | -2.43% | -12.00% | No |

These use a deliberately conservative daily round trip of 16 bps per active session, plus a full-bar execution delay. They are not turnover-only costs for a continuous holding strategy. The same cost model applies to the five fixed-rule controls; buy-and-hold is separately reported with a single entry cost. The diagnostics are not performance estimates for an enabled execution policy.

The historical holdout has been inspected repeatedly across research ideas, so it is not an independent program-level test. Cached connector history and newer bars have unverified adjustment/vintage consistency. Requesting adjusted bars in production is not independent verification of dividends and splits. The report is explicitly blocked from promotion for that reason.

## Remaining release and trading requirements

1. Review and authorize merging/deploying this proposal to the existing Midas services. No hosting changes, environment flags or automatic deployment were performed.
2. Visually verify the new dashboard on desktop/mobile. The build passing is not visual verification.
3. Verify the activities API and ledger against the actual PAPER account. This environment's Alpaca connector exposes market data, not account activities or positions. Unit tests use synthetic broker fixtures only.
4. Audit price adjustment and corporate actions using consistent source snapshots. Do not convert the current false verification field to true without evidence.
5. Find a model that passes historical controls and stress checks. This initial matching specification did not.
6. Observe at least 60 genuine forward sessions with passing results for that exact model version.
7. Validate the implemented execution policy against the verified broker ledger and the model execution assumptions, then explicitly approve the named model IDs and paper account and authorize both existing opt-ins. Both flags alone still cannot clear the freeze. Research and dashboard endpoints never create the approval record.

The remaining account/data verification and production execution-policy verification are not claimed complete. This PR makes shadow research and the accounting checks concrete and testable; it does not make the system paper-trade-ready today. There is no deadline or promise for achieving 50% annual returns.

## Ledger limits

The adapter fetches all account activities in bounded pages, looks up each known intent by its client ID, verifies cumulative fills against order snapshots, and compares owned quantities with broker positions. More than 1,000 intents or 2,000 activity records blocks reconciliation rather than silently truncating. Unsupported or unattributed fees/actions require manual review. Dividends without verifiable ownership block as well. Positions sharing a ticker with external trading are not assumed attributable to MiDAS.

Account equity and external deposits are not used to fabricate sleeve P&L. The logical starting allocation is $1,000; the monitor submits nothing. Persisted observed peaks are not an intraday high-water guarantee. Corporate-action attribution and concurrent/live broker snapshot consistency must be tested before this ledger is allowed to govern execution. The approval record is bound to the reviewed paper account ID.

## Reproduction

```sh
PYTHONPATH=engine python -m pytest engine/tests -q
PYTHONPATH=engine python engine/scripts/validate_matching.py INPUT_DIR OUTPUT_JSON
cd web
npm test
npm run build
```

INPUT_DIR contains actual connector JSON named sip-SPY.json, sip-QQQ.json, sip-IWM.json, sip-TLT.json, sip-GLD.json and latest-sip.json. Raw data are not committed. Per-symbol normalized input hashes are saved in market-matching-validation-2026-10-30.json.

## Design audit

The new view uses the existing flat off-white/charcoal palette and IBM Plex typefaces, no decorative icons, gradients, pills, motion, or generic promotional copy. The misleading existing “pause entries at 8%” label was corrected to “reduce allocation at 8%” to match the risk scale. Shadow outcomes are explicitly distinguished from broker fills. Unavailable forward metrics display as unavailable rather than zero. Visual contrast and mobile rendering remain subject to browser verification.

## Reviewed execution approval

The frozen default is retained through absence of an approval record. The reviewed gate uses the existing engine_state table key paper-execution:approval:v1 and requires release matched-paper-v1, approved=true, broker_reconciliation_verified=true, price_adjustments_verified=true, execution_policy_verified=true, a nonempty verification_reference, the exact account_id and the exact per-symbol model_ids. The policy independently rechecks historical gates, 10,000 stress scenarios, at least 60 forward sessions, at least 20 active sessions, positive forward excess return, positive forward return, Sharpe above 0.5 and drawdown below 10%, plus the latest prior exchange-session date. It never inherits seed-strategy observations.

No such approval record is written by this proposal or its validation scripts. Credential/environment activation and deployment require explicit authorization. A paper kill switch blocks all automation and requires manual review of existing positions. A limit order is not a guaranteed fill, including during risk exits. Fresh quote, regular market clock, cash/ownership and reconciliation failures block orders. Broker support for fractional day limit orders and observed fill/cancel behavior must be verified in PAPER before recording execution_policy_verified.
