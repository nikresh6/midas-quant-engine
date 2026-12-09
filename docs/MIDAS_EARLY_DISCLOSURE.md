# Phase 02: early public disclosure detection

Phase 01 exact-head CI passed. This phase uses the same draft branch; no deployment.
The public announcement registry is separate from the primary and challenger
portfolios, forward scoring and event learning. No policy changes before Phase 03.

Sources and constraints:
- Defense official RSS: https://www.war.gov/DesktopModules/ArticleCS/RSS.ashx?ContentType=400&Site=945&max=10.
  Poll every half hour during weekday 07:00-23:00 ET. At most two official
  article requests per scan. Parse unambiguous exact recipient/contract ID and
  announced value, separate explicit obligation if available. Exclude corrections,
  ambiguous/shared awards. Direct feed and article availability on Render unverified.
- SAM.gov documented public opportunities API:
  https://open.gsa.gov/api/get-opportunities-public-api/
  Optional MIDAS_SAM_API_KEY, at most two pages per 12h, no paid plan assumed.
  Latest notice version only, bounded two-day posted-date window. No key in persisted
  URLs, diagnostics or logs. Setup-required if no key.
- Issuer RSS: Lockheed Martin https://investors.lockheedmartin.com/rss-feeds/
  and Boeing https://investors.boeing.com/investors/rss-feeds/default.aspx.
  Two seed issuers only; hourly metadata scan. Exact ID links only. No news-wide
  search or completeness claim. More issuer coverage can be added with verified feeds.
- USAspending remains unchanged as a separate verification record; preserve raw
  Award ID in provenance, retain existing event identity.

Three clocks: source's reported publication date/timestamp, action date if known,
actual observation timestamp. Date-only records have null publication_at. No
inference that earliest observed source equals earliest public disclosure.
Stable IDs, first-seen retention, explicit revisions, 30-day/500-record bounds.
Exact symbol+PIID groups link multiple observations and verification transactions
without treating them as equivalent modifications, adding monetary values, or
changing the prior record. Unmatched and ambiguous items cannot qualify as novel.
API exposes separate early_disclosure and source status, not new buy signals.
Phase 03 must use verified temporal evidence, no unknown novelty promotion,
price reaction and prior reporting checks before any separate prospective policy.

Real cron ticks poll the public registry before exchange-calendar admission; explicit dated scheduler replays never poll current public data. Source responses are byte/time bounded. Duplicate USAspending event IDs are displayed once per group.
