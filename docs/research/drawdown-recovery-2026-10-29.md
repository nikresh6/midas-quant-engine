# Drawdown recovery, October 29, 2026

Decision: reject for qualification. All five selected variants fail both robust training and stress gates. No strategy is promoted; no forward sessions or orders are fabricated. Source proposal only, not deployed.

## Hypothesis and prior evidence

Jaehyung Choi, [Maximum drawdown, recovery, and momentum](https://arxiv.org/abs/1403.8125), revised September 6, 2021, studies cross-sectional stock selection using drawdown and recovery. Its abstract reports differences across weekly contrarian and monthly momentum portfolios. That motivates studying the path of a decline and recovery, but does not establish an edge for this single-ETF, long/cash rule. This is a new, falsifiable adaptation, not a replication or a claim of paper-backed profitability.

Within 126 completed closes, compute running peaks and the earliest trough with the greatest percentage drawdown from its preceding running peak. If that decline is at least 5%, hold long only while the latest close has recovered at least 50%, 65%, or 80% of the peak-to-trough dollar loss and remains below that peak. Otherwise hold cash. These three fractions and the 126-close window were fixed before evaluation. Thresholds are selected using only the first 55% of prices. Full recovery ends exposure. Window rolloff can switch which drawdown is measured; this is an explicit finite-window rule rather than indefinite state.

This differs from the existing and open-proposal moving averages, return-sign momentum, downside variance, serial reversal, trend bands, CUSUM, and multi-horizon consensus. It uses ordered loss/recovery geometry. Units of fast are recovery percentage; slow counts closes.

## Actual diagnostic evaluation

Base main: e62cfc7cb434018e914724ba241c83f303da3fd7.
Actual Alpaca SIP connector history: 2,721 daily bars per ETF, January 4, 2016 through October 28, 2026. Cached history through October 22 was supplemented with newly retrieved October 23-28 bars. Price adjustment and cross-vintage consistency are unverified. Results therefore cannot qualify an investment strategy, regardless of gates.

First 1,496 prices train; the final 1,225 returns are chronological diagnostics. This historical holdout has been reused across research ideas, so it is not an independent program-level test. Training-window tests overlap and bootstraps resample existing returns. Neither adds genuine forward sessions.

| ETF | Recovery threshold | Holdout return | Holdout max drawdown | Stress Sharpe p05 |
| --- | ---: | ---: | ---: | ---: |
| SPY | 50% | 11.89% | -18.40% | -0.61 |
| QQQ | 80% | 0.56% | -6.78% | -1.15 |
| IWM | 65% | 4.94% | -20.48% | -0.83 |
| TLT | 50% | -20.09% | -22.63% | -1.80 |
| GLD | 80% | 11.24% | -4.54% | -0.59 |

Each selected ETF received 10,000 ten-session block-bootstrap stress paths. A separate paired block-bootstrap compares the selected rule with the predeclared 126-close moving-average control, using the same holdout and 8-bps turnover costs. Full metrics, failed gates, input hashes, and paired intervals are in the adjacent JSON. These are strategy-level modeled returns, not $1,000 sleeve or broker P&L.

The close-to-next-close return model shifts signals one bar, but does not demonstrate achievable execution at the signal close. Spread, dividends, corporate actions, market impact, and execution timing need verified production data and independent evidence before any economic claim.

## Validation and reproduction

Synthetic tests cover hand-calculated recovery thresholds, ordered peaks/troughs, incomplete recovery, neutral paths, warmup, future-prefix invariance, finite-window replay, scale invariance, one-bar return alignment, transaction cost, first-55%-only selection, immutable registry, and invalid configurations. The final full backend suite passed: 123 tests. It was run locally with PYTHONPATH=engine. A root-level invocation without that environment initially failed import collection; it is not counted as a passing test.

Run:
```sh
PYTHONPATH=engine python -m pytest engine/tests -q
PYTHONPATH=engine python engine/scripts/validate_drawdown_recovery.py INPUT_DIR OUTPUT_JSON
```

INPUT_DIR must contain actual connector responses named sip-SPY.json, sip-QQQ.json, sip-IWM.json, sip-TLT.json, sip-GLD.json and latest-sip.json. Raw data are not committed; normalized input hashes identify the evaluated snapshot. The runner performs no state writes, promotion, or broker calls.

No hosting, UI, secrets, scheduler, risk-controller, or execution changes. Main's paper freeze remains untouched, as do dual paper opt-ins, $1,000 cap, no shorting/margin, 8%/10% operational drawdown rules, 60 independent forward sessions and permanent no-live-money restriction. The existing historical research drawdown gate remains 15%; it is separate from operational sleeve limits.
