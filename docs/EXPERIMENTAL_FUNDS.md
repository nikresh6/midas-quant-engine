# Experimental paper funds

Two isolated, long-only $10,000 virtual sleeves; no Alpaca order submission occurs in this module. Existing broker execution gates are unchanged. The authenticated external scheduler runs the separate daily job after the existing daily research job. No new GitHub Actions runtime or paid services. TiDB stores the latest complete ledger and per-session snapshots. Pending orders are persisted before the next session, use that session's raw IEX open plus 10 bps adverse cost, and expire on missing or missed fills. Prices, not simulated random returns, are used. This is not broker execution or a total-return series: dividends, splits, benchmark and corporate-action reconciliation remain incomplete. Do not treat results as a validated strategy.

Alternative: exact-name matches across nine issuers, award >= $100m with start date within 14 days, or SEC Form 4 direct code P purchases >= $100k. Source scan is bounded; no assumed publication dates or incremental award obligations. 5% starting-cap/equity position target, maximum ten holdings, exit after 28 calendar days at next eligible open. SEC requires MIDAS_SEC_USER_AGENT with real identifying contact email; no default impersonation. Congressional data is not ingested until permitted use and reliable source are established. Quant: current matching model signal, experimental 20% per ETF, separate from approved broker strategies. No profit guarantees.

Paper broker opt-ins are separate from review approval. Never fabricate approval records or waive reconciliation. The dashboard labels both states separately.

## v2 research simulation
See [MIDAS_ARCHITECTURE.md](../MIDAS_ARCHITECTURE.md) for active architecture, policy registry and migration details. The above original launch specification is historical; it is not an accurate description of current data coverage or eligibility. v2 uses independent family jobs, immutable session journals, separate $10k challengers and passive controls. No broker orders are placed by these simulations. Existing live-broker protections are not modified.

## Phase 03 ingestion
See MIDAS_ARCHITECTURE.md. The active pipeline uses bounded EDGAR master-index and companyfacts ingestion, rotating expanded USAspending batches and research-only congressional/8-K data. Source coverage is explicitly partial, not a complete market-wide live feed. SEC requires the existing MIDAS_SEC_USER_AGENT with genuine contact email. Optional MIDAS_FMP_API_KEY is not required to operate other sources. No new paid service or production deployment.

## Phase 04 source-specific research
The primary remains the v1 control until evidence-driven promotion. The new contract, insider and multi-source v2 challengers have separate simulated ledgers, explicit opportunity/confidence/risk and source-specific required features. See MIDAS_ARCHITECTURE.md for exact policy and limitations. No live orders.

## Phase 05 prospective evidence
See MIDAS_ARCHITECTURE.md for the event-horizon cohort, frozen source weight challengers, fixed review windows and research lifecycle. Promotion is a research label, never live order approval or a change to primary allocations. Historical and prospective evidence remain segregated.

## Phase 06 portfolio research
Two risk-managed challengers test volatility sizing, exposure caps, cash reserve and exit rules independently of existing primary funds and controls. Risk reports distinguish mark-to-market drift, missing marks and raw-price quarantines. Attribution reconciles observed simulated equity changes and modeled costs; no automatic corporate action adjustment or live orders.
