# How v5 works

## Balanced ETF: `adaptive-etf-v5`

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
| **SPY, QQQ, IWM, TLT and GLD, 2006 to 2026** | 0.93 / -20.6% | 0.93 / -20.6% | 0.80 / -28.6% |
| S&P 500 and Nasdaq, 2001 to 2018 | 0.50 / -20.4% | 0.49 / -24.6% | 0.34 / -56% |
| Five factor ETFs, 2016 to 2022 | 0.69 / -17.7% | 0.71 / -17.7% | 0.62 / -35.7% |
| Five large US stocks, 1991 to 2022 | 0.90 / -18.9% | 0.90 / -18.9% | 0.75 / -44.2% |

*Sharpe ratio / deepest fall. The stock set has survivorship bias.*

**Supported:** balancing risk made losses much shallower. **Not supported:** timing skill. The first design built positions up from cash and lost to its own control on all three sets, so it was rejected.

The first row is the test that matters: the five ETFs MiDAS trades, run once with every rule already fixed.

- **Timing added nothing.** It cost 0.02% a year, with a likely range of -0.06% to +0.02%. No rule holds any trust today, so the adaptive and no-timing books will match until one earns it.
- **Lower risk cost return.** The portfolio earned 8.7% a year against 10.5% for equal-weight hold.
- **Similar months still did not help.** Forecasts from the nearest past states were worse than a plain average for all five ETFs.

After adjusting for 237 attempts, the chance that the true Sharpe is above zero is 91% on the real five, just short of the usual 95% bar. On the other three sets, scored earlier at 235 attempts, it was 34%, 24% and 99%. The 99% is flattered by survivorship bias. None of this is evidence of timing skill, because the no-timing control scores the same.

Prices for the first row came from Yahoo and include dividends. The engine writes its own replay from Alpaca data after release, so its figures will differ a little.

## Alternative Data: `thesis-v7`

Points cannot say what an event might be worth. This model estimates **return against SPY over 20 sessions**, in basis points, with a range. It asks for the chance of beating a 20 bp cost, and every other test must pass: timely, liquid, enough measured facts, and a price that does not contradict the thesis.

| Kind of position | Needs | Size |
|---|---|---|
| Full | A chance of at least 70% | Up to 5%, ten holdings, 15% in one group |
| Small test | At least 50% | 2% |
| Large insider purchase test | $500,000 or more, and at least 30% | 2% |

Tests together stay under 20% of the fund, ten at once, six from one source. They never use a place meant for a full position. Every event is still followed to its end, bought or not.

**Why the tests exist.** `thesis-v6` bought only above 70%. The study below had made that nearly unreachable, so the fund could not learn from entries of its own. The owner approved small test positions. They are a way to learn, not a claim that they will pay.

**What carried over.** v7 keeps everything v6 learned. Its research book starts again at $10,000, because the rules differ. The fund itself is one account and keeps its value.

`thesis-v5` added a fixed bonus for a second positive source. It never ran outside the lab and was replaced, because two good signs are not automatically stronger than one.

### How it learns when a signal matters

One Bayesian regression holds every belief. Its 83 columns form a family tree, so a rare combination borrows from its relatives instead of being judged on five cases.

| Level | Example | Starting belief |
|---|---|---|
| Signal | An insider bought; how much; how late | Published research where it exists, else zero |
| Context | The same purchase in a turbulent market, a small company, or after a fall | Zero |
| Pair | A lawmaker's purchase and federal funding at one company | Zero |
| Pair in context | That pair when close in time, both large, or neither could copy the other | Zero |
| Repeat | The same news recorded twice | Zero |

**Are two events separate news?** This is decided from dates, people and awards, never from the result.

- The same person or award in both records is the same information, and counts once.
- A company report within five days of a contract action may describe the same news, and counts once.
- Otherwise they are separate. If someone acted after the other record was public, they may only be reacting, and the model records that.

**Three rules against fooling itself**

1. A second signal starts at exactly zero. Not knowing makes the estimate wider, never higher.
2. A positive relationship cannot raise a decision until it is supported. A negative one counts at once.
3. All 76 relationships are fixed in code before any result is seen, and all 76 are judged together.

| Word on the site | Meaning |
|---|---|
| Fact | Recorded in a filing or a price |
| Supported | Passed e-BH across all 76 at a 10% false discovery rate, with at least 30 effective cases, 15 companies and 30 days |
| Possible | At least 10 cases and 90% sure of the direction, or published research not yet confirmed here |
| No effect found | At least 30 cases, and the evidence favours zero |
| Unproven | Anything else |

An e-value measures evidence against zero and stays valid when it is checked every day, which ordinary p-values do not. The e-BH rule holds even when the tests overlap, as these do.

**Counting cases honestly**

- Every resolved event teaches, including the ones it turned down or only watched.
- Events on one day share the market. They are fitted together with one unknown shock, so a hundred filings on one day say little about the general level.
- Records about one company within 20 sessions share most of the same return, so only the new part counts.
- Every day is predicted before it is learned from, three ways: no effect, signals alone, and signals with relationships. The site shows which predicts best. If relationships never help, that will be visible.
- Historical evidence keeps a quarter of its weight and is always shown apart from live evidence.

**Can it be fooled?** `engine/scripts/validate_relations.py` runs it on simulated worlds where the truth is known. These are tests of the method, not market evidence.

- It announced nothing false in 240 worlds. Ordinary regression announced about 17 false relationships in each large one.
- A true effect of 250 bp for one pair was found in 55% of worlds, after about 470 cases.
- A true effect of 100 bp was never found.

So the price of not being fooled is patience. Live data alone will probably support nothing in its first year.

### The historical study

`engine/scripts/build_relationship_history.py` replays 16 years of official records through the same model. Its design was [committed](https://github.com/nikresh6/midas-quant-engine/commit/366e8ec) before any outcome was computed. The result is frozen in `engine/midas/v5/relationship_history.json`.

- **Records:** 74,303 events at 1,923 companies, January 2010 to September 2026. Insider purchases come from the SEC's bulk Form 4 data. Contracts come from USAspending.
- **Timing:** each record counts from the session after it was public. Contracts count 30 days after the action, or 90 for defence, because that is when the site shows them.
- **Placebo:** the same events moved 126 sessions later. Old news should predict nothing.

| Average against SPY, 20 sessions, after costs | Independent cases | Result | 95% range | Placebo |
|---|---|---|---|---|
| Insider purchase | 13,115 | +0.07% | -0.58% to +0.71% | -0.32% |
| Contract | 7,910 | +0.28% | -0.02% to +0.58% | +0.21% |
| Both within 45 days | 563 | +0.16% | -0.39% to +0.71% | -0.09% |

**Nothing passed.** None of the 20 relationships it could test held up. An insider purchase and a contract together were no better than either alone. Predictions from signals scored slightly worse than assuming no effect (log score -4.1), and adding relationships did not help (-4.8).

**A trap it caught.** Contracts that are large for the company leaned positive, +72 bp. The same companies leaned +60 bp six months later. That describes the kind of company, not the news. When the placebo shows at least half of a past lean, history can no longer make that pattern "possible" or "supported".

**What it changed**

- The assumed common daily shock was too small: 900 against 1,317 measured. It is now 1,300, which makes the model slower to believe. The study and the simulations were rerun with it, and the conclusions held.
- The model is harder to convince. A strong insider cluster used to have an 81% chance of covering its costs and now has 65%. The bar is 70%, so expect the company experiment to buy rarely. It still learns from everything it turns down.

**Large insider purchases on their own (A1).** Some large purchases seen live were followed by strong gains, so the idea was tested on every one since 2010, in 13 versions.

| Insider purchases, against SPY over 20 sessions after costs | Cases | Result | 95% range |
|---|---|---|---|
| $500,000 or more | 2,634 | -0.17% | -0.88% to +0.54% |
| The same companies, 126 sessions later | | -0.61% | |

They beat SPY 47% of the time. No version passed: not the size, not who bought, not several insiders together. History does not support the idea. It is still tracked live, as a labelled test.

**Does more confidence mean more winners? (A2)** No. Ideas beat SPY 44% to 54% of the time in every confidence band. The number sets how much to risk. It is not a stock's chance of winning.

**What it cannot say**

- A modest effect could still hide. The simulations found a 250 bp pair only about half the time with this many cases.
- Companies that no longer trade have no prices here, which flatters every result.
- Contracts are matched by the parent company's full legal name. 56 of 172 target companies had no match, some because their federal business is registered under another name.
- The contract signal and its disclosure delay cannot be told apart, because delay is nearly constant.
- Lawmakers' trades, new large owners and company reports have no reliable bulk record that was within reach. Those 56 relationships can only be learned live.

### How each fact is measured

Each becomes a number from 0 to 1. Unknown stays unknown.

| Fact | 0 | 1 |
|---|---|---|
| Insider purchase size, log scale | $25 thousand | $10 million |
| Who bought | Not an officer or director (0.2) | Chief executive or finance chief |
| Several insiders | No other within two weeks | Three others |
| Funding against yearly revenue, log scale | 0.1% | 10% |
| Lawmaker's purchase, low end of range, log scale | $1 thousand | $1 million |
| Large owner's stake | 5% | 20% |
| Slow disclosure | Same day | 10 days (insider, owner), 30 (contract), 45 (lawmaker) |
| Already moved | No rise against SPY in five sessions | A rise of twice its normal noise |
| Small company, by daily dollars traded, log scale | $1 billion | $1 million |
| Close in time | 30 days apart | Same day |

### A thesis stays alive after it is bought

- Each thesis records its exits first: trailing SPY by about twice normal noise, a distress filing, the chance falling below 50%, or 20 sessions passing.
- Each session, new events at the company are linked in and the chance is recomputed. The record keeps what came from new events apart from what came from learning elsewhere.
- The original decision is never edited.
- The alt data fund follows its real holdings this way and acts on those exits. Holdings bought under the old rules also keep their promised 28-day sale.

General 8-K events never open positions. Lawmakers' purchases and new large owners start the same way, but may open one once MiDAS's own live results show that the source alone has a positive effect that holds up. Past data is not enough.

**Pentagon announcements.** Defence awards reach the full spending data 90 days late, but the Defense Department announces them the same day. MiDAS reads that list and judges each clear notice as an ordinary contract that is not late. The announced value is often a ceiling over many years, so only the money obligated now is compared with revenue. Without that figure the size stays unknown, and the event is learned from but never bought. The same award can appear again 90 days later as old news. The Pentagon's website currently refuses automated readers: its feed says that a list exists, but the list itself answers "forbidden". MiDAS does not work around a refusal. It asks once a day, and the page says so.

**Award notices.** SAM.gov is read in two official ways: the search interface twice a day, and GSA's public daily file of all active notices, which needs no key and has no request limit. The file is sorted newest first, so only the last few days are downloaded. A recipient counts only when its exact reviewed name stands alone or before an address. Notices include defence awards within a day or so, but they carry no obligated amount and no exact time. They are only watched and never lead to a trade.

**Large new owners.** Anyone who passes 5% of a company and may seek to influence it must file a Schedule 13D within five business days. MiDAS reads each new one the next morning: the stake, the date it passed 5%, and the stated purpose. It then measures the return against SPY at 1, 5, 10, 20 and 60 sessions.

- It starts from no assumed edge. Published work finds a jump of about 7% around these filings, but it begins before the filing, with no clear drift afterwards.
- Joint filers report the same shares, so stakes are never added together.
- Amendments are counted, not read. Quarterly 13F holdings are not used: they can be 45 days old and show no trade dates.

**Skill against exposure.** A book that is mostly cash beats a falling market without skill. MiDAS therefore also compares the book with SPY held at the same exposure.

"Already in the price" is a proxy: the recent move against SPY, compared with the stock's normal noise. It cannot prove what the market knows.

## Adaptive Quant: `adaptive-quant-v1`

A new $10,000 account, opened at the first close after release that could still be acted on. It has no earlier history and none is shown.

**What it watches.** SPY, QQQ, IWM, EFA, EEM, TLT, GLD, XLK, XLE and XLF, after every close.

1. **Regime.** Each ETF is rising, mixed or falling, from its price, 50-day and 200-day averages. It is also calm or wild, from its volatility against its own last three years. That gives six regimes.
2. **Setup.** Six strategies with standard settings from the literature: trend following, momentum, breakout, buy the dip, rebound and relative strength. A setup counts only on the day it starts.
3. **Evidence.** Six views of the strategy's past trades are combined: all of them, the same direction, the same mood, the same regime, the same kind of market, and the most similar moments. Results are measured against the amount risked. A trade needs at least an even chance of covering its costs.
4. **Size.** Hitting the stop costs 0.25% to 1% of the fund. At most 25% in one ETF, 75% in stock ETFs, six positions, 100% in total. No borrowing and no short positions.
5. **Exit.** Every trade has its strategy's own exit, a stop and a time limit, all written down when it opens. A stop is checked at the close and fills at the next open, so a sudden fall can cost more than planned.
6. **Learning.** Every setup is followed to its end, bought or not. Past trades count for a quarter of a live one. A second book buys every setup without choosing. If choosing does not beat it, choosing is worth nothing.

**Loss limits.** Half size after a 12% fall from its high, no new trades after 20%.

### What the history says

The rules and the study were [committed](https://github.com/nikresh6/midas-quant-engine/commit/135b998) before any result was computed. Ten thousand and fifty past trades start in 1929. Older indexes and mutual funds stand in for ETFs that did not exist yet. They are labelled, and count half. The fund itself was simulated from 1985.

| 42 years, after costs | A year | Worst fall | Sharpe |
|---|---|---|---|
| Adaptive Quant | 7.41% | -29.3% | 0.79 |
| SPY at the same exposure | 7.84% | -42.0% | |
| SPY | 11.04% | -55.2% | 0.67 |
| Every setup, without choosing | 7.26% | -37.6% | |

**It did not beat holding.** It was gentler, not richer. Its difference from SPY at the same exposure has a t-value of -0.43. Four versions of the fund were tried (Q1 to Q4), and all are logged. The changes after the first look mean that even this result is flattered. "Buy the dip" never cleared the bar, so it is only watched.

**Regimes do not predict direction.** In 5,170 tests they helped slightly with how much prices would swing, and not at all with which way (Q5).

**Similar moments do not predict either.** In 2,412 tests, forecasts from the most similar past days were worse than a plain average (R² of -0.18). They stay on the site as a way to think, and are one small voice of six. The site shows how much weight they carry.

The owner approved launching it anyway, honestly labelled, because its job is to find out live which ideas hold up.

## Same-day trading: `intraday-noise-v1`

It buys SPY or QQQ when price leaves its usual range for that time of day, checked each half hour, and sells by the close. Free data arrives 15 minutes late, so decisions come 16 to 21 minutes after the bar. That delay may erase the effect. It keeps its own $10,000 record, and a small share of Adaptive Quant follows it.

## The main funds

Each fund is one $10,000 account for life. `v5/funds.py` runs Alternative Data and Balanced ETF. `v5/adaptive.py` runs Adaptive Quant, which began on its own and has nothing to hand over.

**Handover.** At the first complete close after release, each fund's exact cash and holdings are copied, checked to half a cent, and frozen in the same write that starts the new record. If any holding lacks a trusted price, the handover waits. The old fund's own waiting orders are left with the old rules. The old fund then keeps running by its old rules as a control.

**Why these two skipped the trial.** The owner approved the first two handovers because the old rules are weak: `analog-v1` trailed buy-and-hold in all ten tests, and the points rule could hardly buy. That is not proof that the replacements earn more.

**How a strategy earns a fund from now on**

1. **History.** Beats a fair control after costs, counting every version tried.
2. **Forward trial.** 60 sessions with its own money, without faults, large losses or clearly trailing its control.
3. **Pilot.** A small share for 60 more sessions, then more.

A brand-new strategy also needs the owner's approval once. Learning inside an approved strategy, cutting risk and stepping down need nobody.

**How it loses one.** A strategy is compared with its control over at most the last year. If after 60 sessions it is at least 1% behind, with a t-value of -1.64 or lower, the ETF fund drops timing and the alt data fund stops buying. It returns when it is no longer behind.

**Loss limits**

| Fund | Limit | What happens |
|---|---|---|
| Balanced ETF | 25% below its high | Holds half as much until it recovers or 60 sessions pass |
| Alternative Data | 10% below its high | Stops buying until it recovers or 60 sessions pass. Exits still work |
| Adaptive Quant | 12%, then 20% below its high | Half size, then no new trades. Exits still work |

A tighter brake on the ETF fund was tested once, at 12%. It lowered the return and did not make the worst fall shallower, so it was rejected (trial T6). The 25% limit is deeper than any fall in the tests. It guards against something unlike the past, and no gain is claimed for it. The alt data fund also holds at most 5% in one company when it buys, 15% in one industry, and ten companies.

**News before the open.** From 6:00 AM Eastern the sources are read again. At 9:00 the new events are judged by the same model, tests and limits as the evening's. Orders are recorded before 9:27 and fill at the 9:30 open. If a step runs late, nothing is ordered.

**Same-day trading.** The server replays the exact live rule from January 2019 to November 2026, with the real delay, one month at a time at night. The pass mark was fixed first: earn money after costs, beat holding the same amount without timing, and have at least a 95% chance of not being luck after counting every trial. It starts with 5% of Adaptive Quant, approved by the owner before any result existed, because that fund exists to try active ideas with small amounts. It can reach 10% only after passing the replay and 60 live sessions. It is removed for good if it loses money in the replay, falls 10% live, or clearly loses. The Balanced ETF fund no longer does any same-day trading.

## Records

- Dividends and splits are included in v5 ledgers through adjusted returns.
- After a release, a new model shows what the old one had learned until its own first close. Nothing is written early.
- Each session is written once. A missed session is recorded as a gap: holdings keep earning, and no decision is invented.
- An order decided after one close fills at the opening price of the next session on the exchange's own calendar. The record is written after 16:30 New York time, also on days that close at 13:00, because the official prices are needed. Between the open and that record, the site calls the orders today's trades with the price not saved yet, never plans and never fills.
- If the evening is lost to an outage, orders already decided still fill at the opening price of their own day when the record is caught up.
- All keys start `v5:`. Older records are read, never changed.

## Is timing earning anything?

The site shows three checks for the ETF model. They are information. Passing changes nothing by itself.

1. 60 forward sessions.
2. Ahead of its no-timing control by at least one basis point.
3. Deepest drawdown shallower than 15%, even if it later recovered.

Sixty sessions is enough to find faults, not to prove skill. For a strategy with a true Sharpe of 0.5, telling it from zero reliably takes about 25 years of daily results. That is why the control, the trial count and the reasons matter more than any short winning run.

## Sources

- Wang and Ramdas, [False discovery rate control with e-values](https://arxiv.org/abs/2009.02824)
- Griffin and Brown, [Hierarchical shrinkage priors for regression](https://discovery.ucl.ac.uk/id/eprint/10068477/1/Griffin_Brown_euclid.ba.1453211963.pdf)
- Kolari and Pynnönen, [Event studies when outcomes are correlated](https://ideas.repec.org/a/oup/rfinst/v23y2010i11p3996-4025.html)
- [Lawmakers' trades after the STOCK Act](https://www.nber.org/papers/w26975.pdf) and a [later study of political power and trades](https://cepr.org/voxeu/columns/political-power-and-profitable-trades-us-congress), which disagree with each other. MiDAS therefore starts lawmakers' purchases at zero.
- Bailey and López de Prado, [The Deflated Sharpe Ratio](https://papers.ssrn.com/abstract=2460551)
- Cohen, Malloy and Pomorski, [Decoding Inside Information](https://www.nber.org/papers/w16454)
- Brav, Jiang, Partnoy and Thomas, [Hedge Fund Activism](https://law.duke.edu/sites/default/files/centers/gfmc/session_3/2_brav_et_al-hedge_fund_activism-2008.pdf)
- SEC, [Schedule 13D and 13G rule changes](https://www.sec.gov/files/33-11253-fact-sheet.pdf)
- [Statistical jump models for regimes](https://arxiv.org/html/2402.05272v2)
- [Summary of the intraday noise-area study](https://www.cxoadvisory.com/momentum-investing/complex-intraday-time-series-momentum-strategy-applied-to-spy/). Its reported results are not reproduced here.
- Alpaca, [market data plans](https://docs.alpaca.markets/us/docs/about-market-data-api) and [FAQ](https://docs.alpaca.markets/us/docs/market-data-faq)
- Each timing rule names its source in `engine/midas/v5/engine.py`.
