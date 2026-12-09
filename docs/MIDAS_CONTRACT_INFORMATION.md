# Phase 03: early contract information-advantage hypothesis

Fixed weights: novelty 30%, materiality 25%, market reaction 20%, explicit
incremental funding 15%, source reliability 10%. Candidate threshold 75 with
100% factor coverage. Timely disclosure proxy capped at 80; an empty bounded
news search is NOT evidence of first public disclosure. Date-only/future/
inconsistent timestamps and unknown prior coverage block qualification. No
candidate is trade eligible. No source establishes first public disclosure.

Exact issuer/PIID and compatible modification checks against prior observed
official notices, issuer releases and USAspending records. An action date
never substitutes for a public timestamp. A prior same-award notice with
unknown modification is treated conservatively. GDELT DOC 2.0 bounded exact
ID variants, last seven days before reported disclosure through assessment
cutoff, maximum 50 results. Provider seen date is not publisher publication
time. Possible external reporting blocks a research candidate even without
verified article content. Unavailable/malformed/truncated news cannot imply
absence. No paid service; provider availability and terms must be checked
in production. No private market information.

Price reaction uses completed, time-aligned 5-minute IEX stock and SPY bars,
exchange regular-session boundaries and pre-disclosure to decision-close
returns; no missing mark substitutions, pagination or future data. After-close
disclosure without a completed subsequent regular session is unscored for
reaction, not assumed to have zero reaction. Materiality uses SEC filed annual
revenue before decision day; separately score explicitly identified funding
relative to revenue, never sum award announcements and obligations.

A separate bounded after-close score job freezes actual decision sessions:
eight award/modification groups per session, at most four enriched, with
remaining and unknown observations explicitly counted. Unscored and rejected
groups remain forward cohorts, distinct from research candidates, with
1/5/10/20/60-session next-open-to-close outcomes net of modeled costs and SPY.
No changes to prior fund allocations, original scores, governance or broker
settings. Atomic journal and rolling state; immutable assessments readable
through authenticated /v1/research/contract-information/{session}. Additive
overview projection, no frontend deployment needed for research collection.
Live data and actual edge unverified; Phase 04 must validate real source
availability and operating load. Research-only source labels are cohort labels,
not additional disclosure providers. No retrospective prediction admission.

References:
https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/
https://docs.alpaca.markets/us/reference/stockbars

Admission prioritizes precise timely observations, reserving two of eight slots for older/date-only controls when available. A persistent exact award/modification identity registry retains prior observed disclosures across the 30-day source window, with a 10,000-group hard cap; saturation defers new groups rather than recycling old ones as novel. Pending returns continue to resolve.
