# What the v5 audit found

Date: 22 December 2026. Method: reading the code, running the v4 engine and testing its rules on real history (S&P 500 and Nasdaq Composite, 1999 to 2018, then the five ETFs, 2006 to 2026). Production data and the live Alpaca account were not inspected.

## Working, and kept

- Versioned fund records with immutable session journals, leases and compare-and-swap writes.
- Next-open simulated fills with costs. No same-day execution.
- SEC Form 4, USAspending, SEC 8-K and congressional ingestion, with first-seen times.
- Broker controls: paper only, off by default, two switches required.
- 953 engine tests passed before any v5 change.

## Problems

**The ETF fund's model trails buy-and-hold.** `analog-v1` finds similar past windows and follows what came next. Its evaluation also charged a full 16 bp round trip on every invested day, about 40% a year. Fixing that did not rescue it: with costs charged only on trades, it still trailed buy-and-hold in all 8 test windows.

| Sharpe ratio, corrected costs | Window 1 | Window 2 | Window 3 | Window 4 |
|---|---|---|---|---|
| S&P 500, `analog-v1` | -0.04 | -1.24 | -0.83 | 0.05 |
| S&P 500, buy and hold | 0.17 | -0.43 | 1.42 | 0.54 |
| Nasdaq, `analog-v1` | -0.18 | -0.74 | -0.75 | -0.03 |
| Nasdaq, buy and hold | 0.31 | -0.27 | 1.34 | 0.72 |

Later the same day the model was run on the five ETFs it really trades, in two ten-year windows each. It trailed buy-and-hold in all ten.

**Similar history did not predict the next month.** Tested alone, the ten nearest past states forecast worse than a plain average (out-of-sample R² of -0.22, -0.16 and -0.13).

**The company fund could hardly buy.** Its 75-point gate was nearly unreachable. A contract worth 10% of a company's revenue scored 76 only on the first day with no price move, and 74 two days later. An empty portfolio looked like discipline but was mostly arithmetic.

**Too many tries, not enough correction.** About 230 strategy and ETF combinations were compared, and holdout periods were reused. Nothing adjusted the winner's score for the number of attempts.

**Other gaps**

- No institutional ownership data of any kind. v5 adds new 5% owners from Schedule 13D.
- Old ledgers use raw prices, so they miss dividends and splits.
- The pool of historical analogues stops at the first 55% of history.
- No price charts, trade markers or intraday research.
- The README described hosting and missing features that had since changed.

## Faults in the main company fund, found later

Checked against live SEC and USAspending data on 23 December 2026. **Both are now fixed**, with the owner's approval, under `alternative-ingestion-v4`.

**It cannot read the SEC's daily index.** The file's heading says `File Name` and its dates look like `20261218`. `alternative_ingestion.parse_index` expects `Filename` and `2026-12-18`, so it rejects every file. The files of February 2024 and December 2025 have the same format, so this is not new. The fund still sees filings through the SEC's latest-filings feed while the engine is awake. Whatever it misses while asleep is never picked up.

**It is almost blind to defence contracts.** The Defense Department's awards appear on USAspending 90 days late. The fund searches only the last 30 days. Over one check, 2 to 9 defence awards of $1 million or more were visible for each 15-day window inside 90 days, then 10,885 for the window just after.

The v5 reader for 5% owners had the first fault too. That is fixed, and it then read 17 of 27 real filings from six days. The other ten were refused with a reason: eight name companies with more than one listed ticker.

**After the fix.** The live daily files for 21 and 22 December gave 837 and 743 matching filings, where none could be read before. One full read of eight award dates found 98 defence awards at followed companies. The delay is real, so the model treats those awards as old news. The Pentagon often announces them sooner.

## What was left alone

The old funds' rules and records. They keep running as controls. The main funds have since moved to the v5 strategies in one recorded handover, so the comparison that shows whether v5 is any better still exists.
