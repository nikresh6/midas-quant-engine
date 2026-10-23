# Daily history expansion, October 23, 2026

The old daily pipeline requested roughly 900 trading days from IEX. This change
requests daily history from January 1, 2016 using historical SIP, with all
corporate-action adjustments. Hourly research keeps its existing IEX horizon.

## Actual provider verification

The connected Alpaca service returned 2,717 daily bars for each of SPY, QQQ, IWM,
TLT and GLD, January 4, 2016 through October 22, 2026. That is 13,585 bars across
five funds, approximately 10.8 years per fund. The response coverage was checked
for ordering, duplicate sessions, stale endpoints, large gaps and positive finite
closes. All five passed. This is not 50 years of ETF history.

An early-2016 SPY request on IEX returned no bars. The same SIP request returned
six sessions, January 4 through January 11. Increasing the old IEX lookback alone
would not establish the desired coverage.

The connector does not expose the adjustment parameter. Its long-history prices
were used for coverage verification and a 90-variant selection smoke test,
including 9,000 training-window checks. No adjusted investment performance or
qualification claim is made from those prices. The production adapter explicitly
requests `adjustment=all`; evaluating that exact adjusted dataset on the deployed
account remains a deployment verification step. Request details and response
hashes are in history-coverage-2026-10-23.json.

Sources verified October 23, 2026:
- https://docs.alpaca.markets/us/docs/about-market-data-api
- https://docs.alpaca.markets/us/reference/stockbars

Alpaca documents historical equity data since 2016 on Basic, with a restriction
on the latest 15 minutes. Historical SIP requests succeeded on the connected
account. This change adds no paid subscription. Production uses its existing
credentials and will report a feed permission error rather than silently fall
back to shorter IEX history if that account has different permissions.

## Runtime and data integrity

- Daily and midday research use a persistent cache in the existing SQL database.
  There is one current snapshot per symbol, with feed, adjustment, request start,
  completion cutoff and fetch time. Cache entries are overwritten, not accumulated.
- The same completion cutoff reuses the snapshot, including after process restart.
  The next cutoff refreshes the full adjusted snapshot. No mixing old adjusted
  closes with new adjustment vintages across distributions or corrections.
- Multi-symbol pagination is exhausted explicitly. Repeated tokens and page-limit
  exhaustion fail the job instead of quietly accepting truncated data.
- Empty, late-starting, stale, duplicate, invalid or substantially gapped daily
  histories fail validation. This is a coverage screen, not an exchange-calendar
  completeness certification. Missing observations are never synthesized.
- Existing daily forward observations continue on IEX, obtained separately with a
  bounded 320-day request. A saved IEX close is never resolved against a SIP close.
  Historical backfill does not generate forward observations.

Dashboard responses omit the repeated individual historical-check rows while
retaining displayed totals and scores. Full check records remain in SQL.

## Research and UI

The first 55% remains training-only. The 100 varied training checks from this PR
remain intact. A larger history naturally changes the chronological split, so
fresh results may select different parameters. Old results remain versioned.

Every variant records actual first/last bars, bar count, training dates, holdout
dates and feed. Strategy details display those fields. Older tests display
unavailable coverage rather than inferred dates.

2018, 2020 and 2022 diagnostics label each period as training, holdout or mixed.
A 252-return rolling holdout view advances 126 returns at a time, using the frozen
selected parameter set for each variant. These are reporting-only diagnostics,
not nested retraining, additional selection folds, independent trials, or forward
sessions. Benchmark returns and drawdown are shown alongside strategy returns.
The period reports never enter the selection or promotion gates.

## Validation

104 backend tests passed; 21 frontend tests passed; Next production build passed.
Tests cover persistence across storage instances, missing-symbol failure before
cache writes, incomplete history rejection, pagination, forming-session exclusion,
training/holdout isolation, and coverage surviving storage/UI adapters.

Browser visual verification is still outstanding. The preceding PR validation was
blocked by Chromium socket restrictions in this environment. No visual-pass claim
is made. The UI uses the existing flat palette, IBM Plex type and semantic tables.
Audit corrections: full data dates are visible, historical periods distinguish
training from holdout, and old tests never inherit new coverage claims.

No live-money, paper opt-in, allocation or drawdown settings changed. The 60-session
forward gate and 10,000 finalist bootstrap requirement remain intact. Not yet
deployed. Merge and deployment still require the user's explicit authorization.
