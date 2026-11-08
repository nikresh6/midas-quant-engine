# November 8, 2026: MAX cooling, failed research candidate

Family max_cooling. Variant max_cooling:21:126. Stable asset keys prefix the
variant with SPY, QQQ, IWM, TLT or GLD. Research-only, no promotion.

## Source, hypothesis and distinctness

Bali, Turan G.; Cakici, Nusret; Whitelaw, Robert F. (March 2009),
Maxing Out: Stocks as Lotteries and the Cross-Section of Expected Returns,
NBER Working Paper 14804: https://www.nber.org/papers/w14804
Accessed November 8, 2026. The NBER abstract was retrieved through web search;
a direct page-open returned 403. The full paper was not read. Source_type is
preprint, with a published journal version noted by NBER. The abstract describes
a negative cross-sectional relation between prior-month maximum daily stock
returns and subsequent returns. This is motivation, not proof of ETF timing alpha.

Our original adaptation compares an ETF's recent positive-return maximum with
its own older history. Hypothesis: relative cooling of extreme positive jumps
may avoid transient exuberance. Broad diversified ETFs may have none of the
lottery demand studied in individual stocks. A more plausible competing
explanation is simply volatility contraction. We test that comparator explicitly.

Main and deployed backend were both 91a5abffa6150ba0e07ede05b08d4cbfaa44b097.
Exact owner/name and repository ID 1421413475 verified before edits. Reviewed
all ten registered families, immutable dated hypotheses, 17 open proposal
bodies, current pipeline/optimizer/provenance and recent November 6/7 reports.
All downloaded engine and research-doc blobs matched current main before edits.

Unlike existing volatility breakout or pending variance cooldown, this measures
the upper return tail, not total variance or a price breakout. It does not require
positive trend, a negative shock, sign-pattern matching, high/low price ages,
a harmonic cycle, or a drawdown recovery. The rule is finite-memory, without
inherited hysteresis. None of the open proposals uses this MAX comparison.

## Exact predeclared rule

At completed close t use 127 closes, giving the last 126 simple returns.
Fast=21 is the recent MAX window and the size of historical reference subwindows.
Slow=126 is total return history, including those recent 21 returns.
The older 105 returns contain 85 overlapping 21-return subwindows. Compute the
maximum in each and their median. Enter or retain long only when the latest
21-return maximum is strictly positive AND strictly below that median.
Otherwise cash, including exact ties, flat history, or insufficient warmup.
Reference subwindows end before the recent segment begins. Their overlap does
not make them independent samples. The thresholds and (21,126) parameters were
fixed before inspecting results and were not changed after failure.

Apply the position to subsequent returns. The production model's next-return
close accounting remains idealized; an extra full-bar delay is reported.
No shorts, leverage, hidden state, new input type, or retrospective labels.
Daily ETF hypothesis; hourly reuse is exploratory and evaluated separately.

Failures expected in rebounds, sudden crashes without positive jumps, volatility
regime transitions and costly whipsaws. Missing sessions and inconsistent
corporate-action adjustments can corrupt measured maxima. This rule could
merely reduce equity exposure rather than identify any mispricing.

## Actual validation

351 backend pytest tests passed, one existing Starlette/httpx deprecation warning.
The 14 new cases cover independent scalar reference, both signal states, strict
reference separation, invalid inputs/parameters, future mutation, prefix and
finite-window replay, scale invariance, next-return costs, first-55% training
invariance after holdout mutation, and stable variant-specific provenance.
25 Node assertions passed for the existing frontend provenance adapter across
five ETF rows. No frontend source changed and no browser visual QA is claimed.

Reused actual cached Alpaca SIP daily bars, 2,728 per ETF, January 4, 2016 through
November 6, 2026. No new bars acquired this Sunday. Source envelope SHA-256 hashes
are in the adjacent JSON. Connector adjustment status and corporate-action
history are independently unverified. These are diagnostic historical results,
not deploy-time performance evidence or verified broker returns.

First 1,500 closes for training; chronological OOS December 16, 2021 through
November 6, 2026. This holdout has been reused across research ideas, so it is
not a pristine program-level holdout. No optimization on this reused holdout.
All five have enough entries for 10,000 block-bootstrap scenarios each,
50,000 actual simulations total, using the existing block size 10 and seed 2026.
Bootstrap scenarios do not add independent forward observations.

| ETF | OOS cumulative return | Buy/hold | Entries | Stress Sharpe p05 |
| --- | ---: | ---: | ---: | ---: |
| SPY | -3.80% | 56.12% | 18 | -0.799 |
| QQQ | 39.50% | 65.11% | 19 | -0.183 |
| IWM | -28.50% | 25.68% | 15 | -1.139 |
| TLT | -23.95% | -45.16% | 23 | -1.265 |
| GLD | 8.82% | 124.03% | 17 | -0.739 |

Every ETF fails robust training, positive stress and the historical drawdown gate.
No candidate qualifies. Positive QQQ/GLD point estimates are not alpha evidence.
The JSON also includes chronological folds, historical windows, 16/32bps costs,
extra-bar delay, ETF/SPY comparisons and the volatility-cooling comparator.
That comparator substitutes standard deviation for MAX in both segments and
retains the positive-recent-maximum gate. It is a diagnostic control, not a
separately optimized or registered strategy. It beats MAX cooling for SPY, IWM
and GLD; MAX does better for QQQ and TLT. This does not establish generality.
Baseline pays 8bps at initial entry. Pipeline's existing benchmark instead
amortizes 8bps across the period, both conventions are preserved and explicit.
No cash interest, added dividends or forced end liquidation. No actual fills.

Reproduce with PYTHONPATH=engine python engine/scripts/evaluate_max_cooling.py CACHE OUTPUT.
CACHE contains sip-SYMBOL.json Alpaca connector envelopes for the five ETFs.
Training scenario aggregates are retained; individual repeated scenario records
are omitted with an explicit count and can be reproduced by the runner.

## Compatibility, provenance and delivery

No migrations, dependencies, data schema, scheduler, accounting or API changes.
Only core signal/parameter validation, dated registry, durable provenance, tests,
runner and report are changed. Accepted descendants get parameter-specific
rules and existing parent lineage. New provenance coverage: 1/1 variant and
5/5 asset IDs. This does not claim complete legacy provenance coverage.

Pre-release authenticated registry: 10 families, 24 registered variants, 120 ETF
comparisons, no reported errors. Staged addition: one family, one variant and
five asset rows. Existing frontend adapter accepts this backend metadata;
actual production UI visibility must not be inferred from an adapter test.
No frontend deployment requested. Backend commit uses [skip netlify].
Verify the exact Render revision and authenticated registry after publication.

The 60 independent forward-session requirement, all first-55% constraints,
10,000 finalist scenarios, paper limits/opt-ins and permanent live-money
prohibition are unchanged. This run creates zero forward observations and zero
orders/fills. Research publication is not qualification or paper activation.
