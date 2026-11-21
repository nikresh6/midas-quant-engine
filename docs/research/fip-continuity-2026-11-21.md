> WITHDRAWN AS DUPLICATE, November 21, 2026. A final cross-check found PR #11 already implements the same sign-participation hypothesis. The earlier assertion of novelty below is incorrect. Commit 428bb98c44d29263be88dd8456ac03633ff636fa was published prematurely and briefly served by Render. Its authenticated response showed no forward evidence for these identities. The correcting release removes fip_continuity from the candidate registry, retains its code/tests/provenance and historical diagnostics for audit, and replaces today's dated discovery with bipower_gap:20:126. No orders or flag changes were made. Do not count this as a new family or a qualified strategy. Prior PR: https://github.com/nikresh6/midas-quant-engine/pull/11

# Information continuity, 2026-11-21

Family fip_continuity. Stable variant fip_continuity:20:126. Research-only, no parent, zero qualified ETFs.

## Source, hypothesis and distinctness

[Da, Gurun and Warachka, Frog in the Pan: Continuous Information and Momentum](https://doi.org/10.1093/rfs/hhu003), Review of Financial Studies, July 2014. Accessed November 21, 2026: publisher abstract, and [university-hosted November 2011 manuscript](https://business.uq.edu.au/sites/default/files/events/files/mitch-warachka-paper.pdf), introduction and equation 1. The source proposes that gradual information can attract less attention. It measures information discreteness using the sign of cumulative returns times the difference between negative and positive session shares, including zero-return sessions in the denominator.

This implementation adapts the measure into a binary ETF time-series test. It does not replicate cross-sectional stock sorts, a twelve-month formation period with a skipped month, or multi-month holdings. The 126-session window, strict 20-percentage-point net sign threshold, no skipped month and daily reassessment are predeclared choices, not academic findings or optimized on holdout.

Hypothesis: gains spread across many sessions may indicate gradual underreaction and more persistence than jump-dominated gains with similar total returns. All 23 main families and dated hypotheses, 17 open PR descriptions, current source registry and November 18-20 reports were inspected. This adds sign participation conditional on positive cumulative returns. It is not two-horizon momentum, return-magnitude efficiency, recent-versus-old rank shift, conditional three-return ordinal matching, or horizon consensus in PR 22. A test gives identical cumulative gains different signals when participation differs. Economic overlap with momentum remains; distinct code does not imply independent alpha.

Data: ordered consistently adjusted positive closes for SPY, QQQ, IWM, TLT and GLD. Favorable regime: gradual gains with underreaction. Failure regimes: highly attended ETFs, sudden reversals, frequent tiny gains hiding rare large losses, shifting regimes and turnover costs. No unavailable data or fabricated news feed is substituted.

## Frozen causal rule

At each completed close use 127 closes spanning 126 returns. Count up/down using strict adjacent-close comparisons. Ties count as neither but remain in the 126 denominator. Enter or retain long only when final close exceeds first close AND 100*(up-down) > 20*126. Otherwise exit to cash, including equality and warmup. Apply to the subsequent modeled return. Fast=20 is the minimum net sign share in percentage points; slow=126 is return count. Daily hypothesis; hourly use remains explicitly exploratory. No hidden position state, no shorting.

Provenance is persisted in engine/midas/provenance.py and the stable-ID audit registry engine/midas/provenance_records.json. Existing adaptive max_cooling:18:126 is preserved, not newly accepted by this run. The records file is not an order authorization or candidate loader. New metadata coverage is 1/1 variant and 5/5 ETF identities. Existing source omissions remain explicitly undocumented.

## Actual historical diagnostics

2,738 real Alpaca SIP bars per ETF, January 4, 2016 through November 20, 2026. One new session appended to cached real data; both overlapping November 18/19 closes match for every ETF. Connector corporate-action adjustments remain unverified. First 55% training only, then 1,233 chronological holdout returns beginning December 23, 2021. This holdout has been reused across research hypotheses and is not untouched confirmation. No parameter changes after results.

| ETF | Holdout return | Entries | Active bars | Drawdown | Buy/hold | Stress Sharpe p05 | Scenarios |
|---|---:|---:|---:|---:|---:|---:|---:|
| SPY | 3.49% | 8 | 103 | -5.95% | 47.38% | -1.117 | 10000 |
| QQQ | 12.25% | 13 | 157 | -6.37% | 54.33% | -0.501 | 10000 |
| IWM | -3.46% | 5 | 12 | -4.60% | 16.40% | N/A | 0 |
| TLT | 0.00% | 0 | 0 | 0.00% | -45.68% | N/A | 0 |
| GLD | 5.68% | 9 | 124 | -18.59% | 91.36% | -0.820 | 10000 |

All five fail robust training. SPY, QQQ and GLD each receive 10,000 finalist moving-block bootstrap scenarios, 30,000 total, and fail positive lower-tail Sharpe. IWM has five entries but only 12 active holdout bars, below the existing 20-bar minimum. Its pipeline label INSUFFICIENT_HOLDOUT_TRADES covers this activity failure, not a claim of fewer than five entries. TLT has no activity. No thresholds or gates were relaxed.

| ETF | 16bps | 32bps | Extra bar delay | Sign-only control | Positive-return control |
|---|---:|---:|---:|---:|---:|
| SPY | 2.09% | -0.66% | -1.73% | 3.49% | 26.81% |
| QQQ | 9.85% | 5.20% | 8.04% | 12.25% | 50.88% |
| IWM | -4.24% | -5.76% | -1.03% | -3.46% | -11.78% |
| TLT | 0.00% | 0.00% | 0.00% | 0.00% | -35.34% |
| GLD | 4.16% | 1.19% | 10.73% | 5.68% | 90.27% |

Sign-only control removes the cumulative-return condition. Positive-return control removes the sign-frequency condition. These are fixed ablations, not optimized strategies. Binary strategy and controls charge 8bps per allocation change; cost stress uses 16/32bps, latency stress delays one extra complete bar. Buy/hold charges 8bps entry. No cash interest, separate dividend cash flows or terminal liquidation. These close-based returns are not next-open fills. JSON contains folds, rolling-window/regime diagnostics, aligned SPY comparisons, source hashes and all failed gates. Bootstrap scenarios do not add independent forward sessions.

## Executed tests, compatibility and release

23 new focused tests passed. Full backend regression: 593 passed in 13.26s, one existing Starlette deprecation warning. The suite used the offline macro fixture and blocked nonlocal connections; no external macro integration claim. Six frontend provenance adapter tests and 25 new-variant adapter assertions passed. No frontend code or build needed, no visual-browser validation claimed.

Tests cover an independent scalar oracle, identical cumulative returns with different participation, strict threshold boundaries including zeros, frequent-gain losing paths, warmup and exits, future mutation, prefix/truncated replay, price-scale invariance, next-return costs, invalid data/parameters, unchanged training after holdout mutation, registry and dynamic parent lineage, durable metadata equality.

Base main 0daa4c6fdead44b9a1c83fc93658db368e321c78. Exact owner nikresh6 and repository midas-quant-engine verified before work. All existing engine files matched main Git blobs before edits. The existing production backend served this base and authenticated registry showed 23 families, 37 seed variants plus one existing adaptive variant, 190 ETF comparisons. Paper execution was disabled. No migration/schema, scheduler, broker, flag, risk, dependency or frontend changes.

Expected after verified release: 24 families, 38 seed variants plus one adaptive variant, 39 registered variants and 195 ETF comparisons. Published commit and runtime revision must be verified separately. No independent forward evidence created, no orders submitted or fills generated by this run. All 60-session and paper-only safeguards, 10,000 finalist requirement, $1,000 sleeve, 20% ETF cap, cash-only/long-only constraints, 8%/10% controls and both flags preserved.

## Reproduction

PYTHONPATH=engine python engine/scripts/evaluate_fip_continuity.py CACHE docs/research/fip-continuity-2026-11-21.json

CACHE contains sip-SYMBOL.json Alpaca envelopes. Input SHA-256 hashes are in JSON. Raw provider bars and credentials are not committed.

Research record timestamp: 2026-11-21T11:39:05.991148+00:00
