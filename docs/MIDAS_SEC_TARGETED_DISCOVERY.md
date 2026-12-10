# Targeted SEC requests

Use public EDGAR submissions JSON (data.sec.gov/submissions/CIK##########.json)
and SEC's Latest Filings Atom feeds (Form 4 and 8-K). Official documentation:
https://www.sec.gov/search-filings/edgar-application-programming-interfaces
https://www.sec.gov/about/rss-feeds
https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data

Existing hourly alternative ingestion lease governs scans: two form-specific
Atom feeds, at most four rotating issuer JSON calls, six-hour per-issuer cache,
bounded live queue, and at most one prior-day master index fetch (historical
archive research remains separate). All use the same global SEC cooldown,
real operator user agent, serialized 2 requests/second limit and response
caps. No bypass of active 403/429, no fake user agent, proxy, or paid API.

Targeted metadata must match exact CIK/form/accession and filing date. A feed
timestamp is not a publication timestamp. Form 4 requires existing verified
ownership XML and financial thresholds. Official submissions JSON 8-K item
metadata can avoid archive downloads; research only. Deduplicate accessions
across caches, never reset first observation times, retain historical cursors.
Issuer map refresh every 14 days; compact financial facts refresh every 14
days when usable, earlier for newer known 10-K/Q or missing revenue.
Retain at most 30-day cache with original filing-date checks. Log safe
error category/reference token only, not raw denial pages or contact info.

Live acceptance still requires actual HTTP 200 and genuine records. A
persistent SEC restriction requires SEC support, not another endpoint to
evade restrictions. Existing scheduled collector cadence, TiDB records and
fund controls retained; no Netlify deployment. No claim of complete
market-wide filing coverage or information advantage. Fresh private backup
and actual broker flag values remain unverified.
