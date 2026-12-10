# Operational reliability repairs

1. SEC: prior release implements fair-access targeted discovery. Existing
403 cooldown until 20:35 UTC; no forced retry. Support escalation if repeated.
2. SAM: prior release implements network budgets. Check real authorized
responses on scheduled scan; no secret logging or key changes.
3. ETF primary: record simulated next-open fills independently of expensive
research via existing five-minute tick; freeze raw IEX session opening prices
and exact fills in immutable journal under family lock. No daily return,
history, governance, risk stats or close session completion before close.
Read projection uses journal for the current session only. Close consumes
same fills and timestamp, with recorded open used for attribution. Missing
opening prices retry on next tick; if no journal, original close fallback.
No real broker order calls or policy changes; shadows and benchmark still
use original close path. Opening is observed daily IEX open, not auction
price or real execution. No live valuation promise.
4. ETF reasons: exact frozen analog scores and rule conditions for future
decisions; previously absent operands remain missing. No model refit.
5. Congress: documented free CongressInvests endpoint fallback if primary
and optional FMP lack recent data; source provenance, stock filter,
freshness and official links; research only. Actual availability unverified.
Reference: https://github.com/dianahub/congressinvests-api
6. Netlify: current production is older version; prior deploy credit exceeded.
Keep skip-netlify until confirmed available. No upgrade or duplicate site.

Backup/restore and exact broker flags not verified. CI plus production
acceptance required before release and declaring operational success.
