# MiDAS

An autonomous research laboratory with three $10,000 paper funds. It writes down what it decided and why before the outcome is known, then grades itself, including on the ideas it turned down.

**Paper money only.** No code in MiDAS can place a live order. Broker paper orders are off by default. No strategy here has been shown to beat its benchmark.

![Home](docs/ui/v5-home-dark.png)

![Adaptive Quant, one ETF](docs/ui/v5-quant-dark.png)

*Screenshots use invented demonstration data.*

## What runs

| Fund | Question | Strategy now | Its control |
|---|---|---|---|
| **Alternative Data** | Do insider purchases, contracts and other public records say anything useful? | `thesis-v7`: expected return against SPY. Small test positions let it learn from real entries, and it learns from every rejection too | SPY at the same exposure, and the old points rule |
| **Balanced ETF** (SPY, QQQ, IWM, TLT, GLD) | Can spreading money by risk give a smoother ride? | `adaptive-etf-v5`: a risk-balanced portfolio that timing rules may only reduce after earning trust | The same portfolio without timing, and `analog-v1` |
| **Adaptive Quant** (ten ETFs) | Can trading strategies matched to the market beat simply holding? | `adaptive-quant-v1`: six daily strategies, and one same-day strategy that starts with 5% | A book that buys every setup, and SPY |

Each fund is one account for life. The strategy running it can change. Every trade names the strategy that made it, and past results are never recalculated. [How a strategy earns, keeps or loses a fund](docs/v5/METHOD.md#the-main-funds).

## Three kinds of result, never mixed

1. **Forward simulation.** Decided before the outcome, filled in software at the next open with costs. This is the evidence that counts.
2. **Historical simulation.** A replay on old prices. It can reject an idea but cannot prove one.
3. **Broker paper fill.** Confirmed by Alpaca's paper account. MiDAS produces none unless the owner turns it on.

Neither historical test of the active strategies found an edge. [Results, including the failures](docs/v5/METHOD.md#adaptive-quant-adaptive-quant-v1).

## Layout

```
engine/midas/        FastAPI engine. v5/ holds the new models, isolated from v1 to v4
engine/tests/        Regression tests. v5/ holds the new ones
web/app/page.jsx     The site: Overview, Alternative Data, Balanced ETF, Adaptive Quant, Research Lab
web/app/classic/     The v4 workspace, still served at /classic
docs/v5/             Audit, method and release plan
```

Hosting stays on free tiers: Render (engine), Netlify (site), TiDB (records), cron-job.org (a tick every five minutes), Alpaca paper (prices).

## Run it locally with demonstration data

Needs Python 3.11+ and Node 22. No credentials.

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r engine/requirements.txt pytest httpx
```

```bash
MIDAS_ENV=development MIDAS_SQLITE_PATH=/tmp/v5-demo-local.db PYTHONPATH=engine python engine/scripts/seed_v5_demo.py
```

```bash
MIDAS_ENV=development MIDAS_LOCAL_VALIDATION=true MIDAS_SQLITE_PATH=/tmp/v5-demo-local.db MIDAS_API_TOKEN=local PYTHONPATH=engine python -m uvicorn midas.api:app --port 8000
```

In a second terminal:

```bash
cd web && npm ci && npm run build && MIDAS_LOCAL_VALIDATION=true MIDAS_API_URL=http://127.0.0.1:8000 MIDAS_API_TOKEN=local MIDAS_DASHBOARD_PASSWORD=local npm start
```

Open http://localhost:3000 with any username and the password `local`.

## Test

```bash
PYTHONPATH=engine MIDAS_ENV=development python -m pytest -q engine/tests
```

```bash
cd web && npm test && npm run build
```

CI also drives both sites in a real browser on synthetic data.

## Read next

- [What the audit found](docs/v5/AUDIT.md)
- [How v5 decides, learns and is judged](docs/v5/METHOD.md)
- [How to release it](docs/v5/RELEASE.md)
- [Architecture history](MIDAS_ARCHITECTURE.md) and the [v0.4 to v4 notes](docs/HISTORY_V0_TO_V4.md)
- [Rules for anyone, or any agent, changing this code](AGENTS.md)
