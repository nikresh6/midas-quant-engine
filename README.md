# MiDAS

An autonomous research laboratory with two $10,000 paper funds. It writes down what it decided and why before the outcome is known, then grades itself, including on the ideas it turned down.

**Paper money only.** No code in MiDAS can place a live order. Broker paper orders are off by default. No strategy here has been shown to beat its benchmark.

![Home](docs/ui/v5-home-dark.png)

![An investment thesis](docs/ui/v5-thesis-dark.png)

*Screenshots use invented demonstration data.*

## What runs

| | Main fund (unchanged from v4) | v5 models running beside it |
|---|---|---|
| **ETF fund** (SPY, QQQ, IWM, TLT, GLD) | Historical matching, `analog-v1` | `adaptive-etf-v5`: a risk-balanced portfolio that timing rules may only reduce after earning trust |
| **Alt data fund** | 75-point event score | `thesis-v6`: expected return against SPY. It learns when signals matter, alone and together, from every event including rejections |
| **Intraday** | None | `intraday-noise-v1`: SPY and QQQ, separate $10,000, flat every close |

v5 books are shadow portfolios. They never change a main fund. After 60 forward sessions a checklist decides whether a person should review one.

## Three kinds of result, never mixed

1. **Forward simulation.** Decided before the outcome, filled in software at the next open with costs. This is the evidence that counts.
2. **Historical simulation.** A replay on old prices. It can reject an idea but cannot prove one.
3. **Broker paper fill.** Confirmed by Alpaca's paper account. v5 produces none.

## Layout

```
engine/midas/        FastAPI engine. v5/ holds the new models, isolated from v1 to v4
engine/tests/        Regression tests. v5/ holds the new ones
web/app/page.jsx     The site: Home, Alt data, ETFs, Learn, Lab
web/app/classic/     The v4 workspace, still served at /classic
docs/v5/             Audit, method and release plan
```

Hosting stays on free tiers: Render (engine), Netlify (site), TiDB (records), cron-job.org (a tick every five minutes on trading weekdays), Alpaca paper (prices).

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
