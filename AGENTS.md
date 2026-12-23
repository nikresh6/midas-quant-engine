# Working on MiDAS

MiDAS is a paper-only quantitative research platform. Its value is an honest record. A change that makes results look better but the record less trustworthy is a regression.

## Never, without the owner's explicit approval in the conversation

- Merge, deploy, or change production data or environment variables. Merging to `main` deploys the engine: Render auto-deploys it.
- Turn on `MIDAS_PAPER_ORDERS_ENABLED` or `MIDAS_AUTO_PAPER_ENABLED`, or loosen any order control.
- Put a brand-new strategy in charge of a main fund, or loosen a promotion gate, loss limit or position limit. The steps already written in `v5/funds.py` and `v5/sleeve.py` run by themselves: earned timing, stepping down, loss limits, and the same-day share of Adaptive Quant.

Never at all: live-money trading, committed credentials, or logged secrets.

## Research rules

1. **Records are immutable.** Do not edit, backfill or recompute a saved decision, fill or journal. A changed rule gets a new version string and starts a new record.
2. **No look-ahead.** A decision at close *t* sees data up to *t*, fills at the next open, and can first be learned from after that return exists.
3. **Log every trial.** Any rule, parameter or universe tried on historical data goes in `engine/midas/v5/research_log.py`, failures included. The deflated Sharpe ratio depends on the honest count.
4. **Compare with a fair control**, not only SPY. For timing, that is the same portfolio without timing. For stock picking, it is SPY at the same exposure.
5. **Missing is not zero.** A failed feed, a missing price or a skipped session is shown as a gap. Never fill it in.
6. **Label evidence** as forward simulation, historical simulation or broker paper fill. Never add them together.
7. A main fund's past belongs to the strategy that made it. A change of strategy is a handover at one recorded close, frozen in the same write.
8. Report uncertainty. Do not annualise less than a year.

## Code rules

- `engine/midas/v5/` is isolated. It writes only keys beginning `v5:` through `commit_v5`, `state_once` and `set_state`, and imports no order function. A test enforces the last point.
- Each job in `v5/jobs.py` fails alone. `v5/funds.py` runs Alternative Data and Balanced ETF. `v5/adaptive.py` runs Adaptive Quant; its pure rules in `v5/quant.py` are shared with the historical study. The old v2 funds keep running as controls and are never written by v5.
- Render Free has 512 MB and sleeps. Keep to NumPy, bound every request, response and stored list, and make every job safe to repeat or resume.
- Alpaca's free plan gives live IEX only. Consolidated (SIP) bars must be at least 15 minutes old. Limit: 200 calls a minute.
- Storage keys are at most 120 characters. Hash long ids; do not cut them.
- Site: plain JSX and CSS. The browser never sees the engine token. Every proxied path is allow-listed in `web/lib/v5.mjs`.
- Charts show only values the engine recorded or computed. No decorative lines or metrics.
- Keep the TradingView logo on price charts. The library's licence requires attribution.

## Interface rules

- One plain page that stands alone for a beginner. More detail opens in place, through "Explain strategy" and "View detailed analysis". No global level switch.
- Every fund page answers five questions first: how is it doing, what does it own, why, what is next, what has it learned.
- Label every number that is not a paper trade: signal only, historical simulation or experiment.
- Colours are tokens in `web/app/terminal/terminal.css`. Tokens read by the charts must be six-digit hex.
- Motion answers an action. Everything works with reduced motion, by keyboard, and at 390 px wide.

## Before you say it is done

```bash
PYTHONPATH=engine MIDAS_ENV=development python -m pytest -q engine/tests
```

```bash
cd web && npm test && npm run build
```

Then look at the change in a real browser on `engine/scripts/seed_v5_demo.py` data, and run `web/scripts/v5_browser_smoke.py` and `web/scripts/v4_browser_smoke.py`. CI shows the exact setup in `.github/workflows/engine-tests.yml`. Say what you did not verify.

Read [docs/v5/METHOD.md](docs/v5/METHOD.md) before changing a model and [docs/v5/RELEASE.md](docs/v5/RELEASE.md) before proposing a release.
