# Midas roadmap

## Foundation (implemented in starter)
- Broker paper account adapter / price bars with finite retries and measured HTTP errors
- Honest dashboard, state-aware empty states, no generated NAV
- Python pure signal/backtesting/risk primitives
- Train/holdout evaluation, 10,000 block-bootstrap resamples for final candidate
- Date-triggered research worker with recoverable service and TiDB summary-only writes
- Manual deployment packaging, no GitHub Actions

## Next: production safety and integrated paper execution
- Broker reconciliation, account cash constraints, minimum lot sizing, idempotency persistence
- Signal aggregation and regime-controlled multi-strategy allocations
- Drawdown guards, stale-feed handling, overnight market schedules, order auditing
- Request batching and shared cache for bars, proper token bucket rate limiter
- Multi-sleeve paper execution only, with canary sizing

## Next: stronger research and discovery
- Purged walk-forward windows with embargo and correct corporate action availability
- Daily online search ingest with provenance, human-readable hypothesis cards
- Reinforcement learning sandbox constrained by real transaction-cost models
- Consistent 10k stress methodology and uncertainty-aware composite ranking
- Regime-specific model selection, simple baselines and correlations/portfolio contribution
- Efficient parquet cache, audit logs and bounded storage with archive/restore

## Later: real trading readiness
- Only after monitored paper outperformance and explicit user authorization
- Broker permissions, PDT/margin restrictions, risks, policies, operational monitoring
- External key rotation, alerts limited to critical incidents, secret manager
