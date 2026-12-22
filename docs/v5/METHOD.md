# How v5 works

## ETF model: `adaptive-etf-v5`

The default assumption is that **timing does not help**. The model starts from a sensible portfolio and lets timing rules reduce it only after they have earned trust.

1. **Base.** Weight each ETF so it adds a similar amount of risk. Calm markets get more. Target volatility is 10%, with at most 40% in one ETF.
2. **Rules.** Five ordinary rules each want a position from 0 to 1: momentum, trend filter, breakout, pullback and relative strength.
3. **Market state.** Trend and turbulence combine into four probabilities: calm uptrend, turbulent uptrend, quiet decline and stressed decline.
4. **Trust.** For each rule and state, estimate how much standing aside would have saved, after costs, from outcomes already known. Estimates shrink toward zero when data is thin.
5. **Decision.** `target = base × (1 − share of trusted rules standing aside × confidence)`. Changes under 2% are skipped.

Decisions are made after the close and filled at the next open at 10 bp a side. Two controls run beside it: the same base without timing, and an equal-weight hold.

### What the history supports

| Data | Adaptive | Same portfolio, no timing | Equal-weight hold |
|---|---|---|---|
| S&P 500 and Nasdaq, 2001 to 2018 | 0.50 / -20.4% | 0.49 / -24.6% | 0.34 / -56% |
| Five factor ETFs, 2016 to 2022 | 0.69 / -17.7% | 0.71 / -17.7% | 0.62 / -35.7% |
| Five large US stocks, 1991 to 2022 | 0.90 / -18.9% | 0.90 / -18.9% | 0.75 / -44.2% |

*Sharpe ratio / deepest fall. The stock set has survivorship bias.*

**Supported:** balancing risk made losses much shallower. **Not supported:** timing skill. The first design built positions up from cash and lost to its own control on all three sets, so it was rejected.

After adjusting for 235 attempts, the chance that the true Sharpe is above zero is 34%, 24% and 99%. The last figure is flattered by survivorship bias.

**These are not the five ETFs MiDAS trades.** Their price history was not reachable from the build environment. The engine writes its own replay on the real five from the first close after release.

## Company model: `thesis-v5`

Points cannot say what an event might be worth. This model estimates **return against SPY over 20 sessions**, in basis points, with a range.

- `edge = sum(factor × belief)`. Factors include size against revenue, who bought, disclosure delay and how much the price has already moved.
- Beliefs start small, using published research where it exists, with wide uncertainty.
- It buys only if the chance of beating a 20 bp cost is at least 70% and every other test passes: timely, liquid, enough measured facts, and a price that does not contradict the thesis.
- Positions are at most 5%, with ten holdings and 15% in one group.
- Each thesis records its exits before entry: trailing SPY by about twice normal noise, a distress filing, or 20 sessions passing.

**Learning uses every resolved event, including rejections.** Events on the same day share a market, so they count as less than independent. Congressional and general 8-K events start with no assumed edge and cannot open positions.

**Skill against exposure.** A book that is mostly cash beats a falling market without skill. MiDAS therefore also compares the book with SPY held at the same exposure.

"Already in the price" is a proxy: the recent move against SPY, compared with the stock's normal noise. It cannot prove what the market knows.

## Intraday experiment: `intraday-noise-v1`

It buys SPY or QQQ when price leaves its usual range for that time of day, checked each half hour, and sells by the close. Free data arrives 15 minutes late, so decisions come 16 to 21 minutes after the bar. That delay may erase the effect, which is why it has its own book and no path into a fund.

## Records

- Dividends and splits are included in v5 ledgers through adjusted returns.
- Each session is written once. A missed session is recorded as a gap: holdings keep earning, and no decision is invented.
- All keys start `v5:`. No older record is read for writing or changed.

## Review checklist

All three must pass before a person reviews the ETF model. Passing changes nothing by itself.

1. 60 forward sessions.
2. Ahead of its no-timing control by at least one basis point.
3. Deepest drawdown shallower than 15%, even if it later recovered.

Sixty sessions is enough to find faults, not to prove skill. For a strategy with a true Sharpe of 0.5, telling it from zero reliably takes about 25 years of daily results. That is why the control, the trial count and the reasons matter more than any short winning run.

## Sources

- Bailey and López de Prado, [The Deflated Sharpe Ratio](https://papers.ssrn.com/abstract=2460551)
- Cohen, Malloy and Pomorski, [Decoding Inside Information](https://www.nber.org/papers/w16454)
- [Statistical jump models for regimes](https://arxiv.org/html/2402.05272v2)
- [Summary of the intraday noise-area study](https://www.cxoadvisory.com/momentum-investing/complex-intraday-time-series-momentum-strategy-applied-to-spy/). Its reported results are not reproduced here.
- Alpaca, [market data plans](https://docs.alpaca.markets/us/docs/about-market-data-api) and [FAQ](https://docs.alpaca.markets/us/docs/market-data-faq)
- Each timing rule names its source in `engine/midas/v5/engine.py`.
