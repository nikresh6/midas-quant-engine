# Source connectivity recovery

Production evidence Dec 10, 12:30 CT: defense RSS and Lockheed investor RSS
timed out; previous SEC requests HTTP 403, cooldown until 20:35 UTC.
The Render service is free, single instance, Virginia. No shell access.
Official provider references:
- https://www.war.gov/News/Contracts/
- https://news.lockheedmartin.com/rss?rsspage=20295
- https://news.lockheedmartin.com/news-releases?pagetemplate=rss
- https://open.gsa.gov/api/get-opportunities-public-api/
- https://www.sec.gov/about/webmaster-frequently-asked-questions
- https://render.com/docs/outbound-ip-addresses

Repair: give slow HTTPS providers 8s connect/15s read timeouts and keep
stream/body limits. On a genuine timeout or connection error use the
official defense listing or independent issuer-owned newsroom feed.
Never switch sources in response to an explicit access denial, rate limit
or TLS verification failure. Honor Retry-After. Enable successful source
scan logs through configured Uvicorn logger. Support genuine official
contract announcement wording "is being awarded." Keep exact issuer
matching, timestamps, and evidence controls unchanged.

SEC remains restricted by provider; contact webmaster@sec.gov with
error and actual outbound IP (Render Dashboard > Connect > Outbound).
No proxy, evasion, new paid service or forced retry. SAM keeps existing
daily scan cadence and credential protections. Congressional alternative
not established. Fresh backup/restore and broker flag values unavailable.
No changes to paper funds, Netlify, schema, or execution permissions.
Acceptance: exact CI green; actual production scan confirms returned
records; no simulated fixture can establish live access.

Update Dec 24: the Pentagon's article pages answer HTTP 403 and SAM.gov now has a
second official route. See docs/v5/RELEASE.md, last section.
