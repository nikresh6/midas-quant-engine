# Repair 1: source connectivity and acceptance
Baseline: production e5dc6a8, Dec 10 08:35 CT SEC 403 after overnight retry;
SAM, defense and LMT unavailable; Boeing feed empty; Congress empty;
USAspending 60 matching reports. No validated live alternate-data edge.

Targeted corrections: SAM official search endpoint and documented 404 no-data
semantics; timezone-less dates retained at date precision only; report returned
vs matched award notices. No credential-bearing URLs or error bodies are saved.
Allow at most two allowlisted HTTPS redirects for public feeds without query
parameters; never redirect requests carrying API keys. Display parsed article
counts, HTTP codes, invalid/stale feed items, and failure reasons in the existing
source notes. Respect 403/429 cooldowns; no bypass or new hosts for blocked
sources. Serialize all SEC requests in the single-worker Render process;
recheck durable shared cooldown at request time; honor full Retry-After.
Document exact SEC endpoint. Congressional provider matches documented endpoint;
report real returned rows and latest disclosure, not fake records or a
fabricated replacement. No new subscriptions. Existing portfolio logic unchanged.

Sources: https://open.gsa.gov/api/get-opportunities-public-api/
https://investors.lockheedmartin.com/rss-feeds
https://www.war.gov/news/rss/
https://www.sec.gov/about/webmaster-frequently-asked-questions
https://quantengines.com/api-docs

Production acceptance after one authorized backend deployment: examine
midas_source_probe and midas_sec_access log lines; distinguish HTTP 200 with
valid records, successful empty or filtered feed, and actual provider failure.
A source is NOT restored until it returns genuine usable records. SEC 403
requires provider support if persistent. No forced retry while cooldown active.
No genuine congressional replacement selected. No Netlify changes. Preserve
paper flag values, existing funds and TiDB records. Fresh backup/restore
and actual broker flag values remain unavailable through current connectors.
