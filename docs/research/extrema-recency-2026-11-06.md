# November 6, 2026: closing-extrema recency gap

## Fixed hypothesis and source

Family: extrema_recency. Seed variant: extrema_recency:5:25. ETF instances:
SPY:extrema_recency:5:25, QQQ:extrema_recency:5:25,
IWM:extrema_recency:5:25, TLT:extrema_recency:5:25, GLD:extrema_recency:5:25.

Hypothesis: renewing highs without renewing lows may identify persistent upward
price discovery. This is a falsifiable, price-only timing hypothesis, not a claim
to observe flows or fundamentals.

Verified source: Tushar S. Chande, "The Time Price Oscillator", Technical Analysis
of Stocks & Commodities V.13:09, pp. 369-374.
https://store.traders.com/-v13-c09-thetime-pdf.html
Accessed November 6, 2026. The freely accessible publisher excerpt discusses
time since reference-period highs/lows and a 25-day reference. The paid full
article was NOT accessed. It does not validate this particular ETF trading rule.

Provenance source_type is "original hypothesis": our thresholds and close-only
rule adapt Chande's timing concept. This is not a replication or a peer-reviewed
alpha claim. Durable variant-specific explanation is provided by
engine/midas/provenance.py, including accepted challengers' actual parameters and
parent lineage. No challenger was accepted during this run.

## Exact frozen rules

Use the most recent 26 completed closes, including today's close.
Count bars since the most recent maximum (H) and minimum (L). Ties reset
the corresponding age to the most recent occurrence.
At a completed close, enter or remain long if H <= 5 AND 2*(L-H) >= 25.
Otherwise exit to cash. All-flat and insufficient windows remain cash.
Use only subsequent returns. The ordinary engine backtest assumes close-to-close
accounting; one additional full-bar delay is separately tested.
Fast means maximum permitted age of the high, NOT a moving average.
Slow means 25 intervals, or 26 closes, NOT a volatility lookback.
Daily ETF research is primary. Hourly evaluations are exploratory, kept separate.
Only the single (5,25) seed was specified before viewing results.

Distinctness: unlike breakout, a new high today is unnecessary. Unlike momentum
or moving averages, strictly increasing transformations preserve this decision.
Unlike pending seasoned_peak, no price-proximity threshold or exclusion of fresh
highs is used, and the age of the low is indispensable. Unlike drawdown_recovery,
there is no retracement size calculation. It has finite memory with exact bounded
replay after warmup, unlike the pending hysteresis/CUSUM proposals.

Failure cases: range-bound whipsaws, stale extrema exiting the rolling window,
overnight gaps, rare losses, corporate-action artifacts and turnover costs.
The fresh-high-only ablation checks whether adding the low-age condition helps.

## Validation and release constraints

Main and production started at d7e5a904a2acd98b586b24101da87de9cc59c44c.
All eight registered families, dated ideas, 17 open PR descriptions, current
pipeline/optimizer/provenance code and recent reports were reviewed.
Schema compatibility: no migration, external package, registry format, identity
format, storage change or new input type is required. Existing variant validation,
causal bounded replay, provenance adapter and full backend regression tests apply.

Selection remains in the first 55%; diagnostic later holdout has been inspected
by earlier research and is not independently untouched. Freshly retrieved
historical bars do not create prospective observations. All paper gates, 60
observed sessions, risk limits, both opt-ins and permanent live-money prohibition
are unchanged. No orders or promotion are authorized by this experiment.

Reproduction:
PYTHONPATH=engine python engine/scripts/evaluate_extrema_recency.py CACHE OUTPUT
CACHE must contain actual Alpaca get_stock_bars envelopes named sip-SPY.json,
sip-QQQ.json, sip-IWM.json, sip-TLT.json and sip-GLD.json.
See adjacent JSON for source hashes, complete training and chronological OOS
results, benchmark/control comparisons, cost/delay stress, block bootstrap
parameters and separate overlapping/disjoint historical-window diagnostics.
Data adjustment is unspecified by the connector and independently unverified.
No missing bars or pre-inception prices are fabricated.

## Actual November 6 validation

323 backend tests passed, one existing Starlette/httpx deprecation warning. The
new synthetic tests cover scalar formula agreement, ties, exact thresholds,
warmup, future perturbation, prefix causality, bounded replay, monotone price
transformation, turnover costs, training invariance under holdout perturbation
and exact variant metadata. Five additional Node assertions verified the current
frontend provenance adapter using metadata from the Python registry. No frontend
source changed, no new UI layout or production frontend build is claimed.

Fresh Alpaca SIP responses: 2,727 actual daily bars per ETF, January 4, 2016
through November 5, 2026. First 1,499 prices are training. Chronological OOS
begins December 15, 2021. Parameters were fixed before retrieval/evaluation.
Each ETF had adequate activity for 10,000 block-bootstrap draws, 50,000 total.
No ETF passed all gates. No forward observations or paper fills were created.

| ETF | OOS net return | Passive ETF | Fresh-high control | Extra-bar delay | Stress Sharpe p05 | Entries |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SPY | 17.21% | 58.07% | 17.78% | 30.64% | -0.440 | 39 |
| QQQ | 40.20% | 66.55% | 32.72% | 46.84% | -0.147 | 32 |
| IWM | -12.48% | 26.42% | -12.61% | -3.89% | -0.966 | 34 |
| TLT | -6.07% | -45.68% | -8.17% | -0.87% | -1.166 | 23 |
| GLD | 39.25% | 126.78% | 46.22% | 42.11% | -0.202 | 38 |

All five failed stress-positive and overall robust-training qualification.
QQQ passed the positive-fold training stress subcheck but failed the separate
training excess-return criterion. Report these separately rather than claiming
QQQ passed the full gate. SPY and GLD lose return versus the fresh-high-only
ablation; the other three improve the point estimate, without establishing alpha.
The passive table uses 8bps at entry; the existing pipeline baseline spreads
8bps across the period. Both conventions are retained and identified in JSON.
Historical windows and regime slices are reporting-only, not independent evidence.

Authenticated pre-release API verified 8 families, 22 registered variants,
110 ETF comparisons and no overview errors. Its current schema already supports
the new metadata. The new source registry adds one family/variant and five ETF
keys. No SQL migration or code path for approvals/orders changed.
Netlify latest production attempt is still skipped for exceeded account credits.
The previously committed frontend provenance support therefore remains pending
frontend deployment. This backend-only commit uses [skip netlify].
Final production revision and authenticated registry verification are reported
separately after publication; this document alone is not deployment evidence.
