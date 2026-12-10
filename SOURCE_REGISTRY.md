# SENTINEL source registry (Module A)

Live-tested on 10 Dec 2026 from the owner's laptop (`tests/feasibility.ps1`: 16/16 endpoints HTTP 200) and in production
ingestion runs from 13:36 IST (15/15 sources OK in runs 1-11). From 16:13 IST: 16 sources (sp_jira added). Evidence: `logs/feasibility.json`, `logs/ingest.log`,
`logs/module_a_report.json`, table `source_fetch_log`.

| Source id | Endpoint | Format / adapter | Auth & limits | Timestamps | History depth seen (10 Dec 2026) | Status |
|---|---|---|---|---|---|---|
| cisa_kev | raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json (official CISA mirror; cisa.gov feed also 200) | JSON catalogue, full file each run; sha256 skip when unchanged | none | dateAdded, dueDate (dates) | full catalogue: 1,821 CVEs, catalogVersion 2026.12.09 | PASS |
| nvd_recent | services.nvd.nist.gov/rest/json/cves/2.0 (lastModStartDate/EndDate, 2,000 per page) | JSON 2.0; cursor advances only after a complete window | optional NVD_API_KEY; without key 6.5 s between pages | published, lastModified (UTC) | rolling: first window 3 days = 7,045 CVEs | PASS |
| nvd_kev_enrich | same API with `hasKev` filter | bulk: all KEV CVEs in one request; per-id fallback kept | as above | as above | 1,821/1,821 KEV CVEs have an NVD record (run 3, 13:43 scheduled) | PASS |
| epss_kev | api.first.org/data/v1/epss?cve=... (100 ids per call) | JSON | none | score date | daily; 1,818 of 1,821 KEV CVEs have a score (3 not scored by FIRST -> shown UNKNOWN) | PASS |
| sp_github / sp_cloudflare / sp_openai / sp_zoom / sp_atlassian | <status page>/api/v2/summary.json + /incidents.json | Statuspage v2; components + last 50 incidents | none | started_at, resolved_at, updated_at (UTC) | GitHub 50 incidents from 23 Oct 2026; Cloudflare 51 from 10 Nov; OpenAI 25 from 12 Nov; Zoom 50 from 25 Sep | PASS |
| sp_atlassian (limitation) | status.atlassian.com | umbrella page: 0 components, newest incident 4 Mar 2025 | - | - | stale history | PASS (fetch) / LIMITED (content): kept as a source; Jira is now observed through sp_jira |
| sp_jira | jira-software.status.atlassian.com/api/v2/summary.json + /incidents.json (Atlassian's Jira-specific public Statuspage API; approved by owner 10 Dec 2026) | Statuspage v2, same adapter as GitHub; own vendor id `jira`, own incident ids (no overlap with sp_atlassian, checked by acceptance A10) | none; robots.txt disallows generic crawlers, the /api/v2 status API is for programmatic status consumption; one summary + one incidents request per 15-minute run | started_at, resolved_at (true source start, not publication time) | laptop test 10 Dec 2026: HTTP 200, page "Jira", 12 components incl. "Viewing content", "Create and edit" | Added 16:06 IST; first natural scheduled run 16:13 IST - verified by A10 |
| slack_status | slack-status.com/api/v2.0.0/current | Slack own API; active incidents only | none | date_created, date_updated | current only | PASS |
| aws_rss | status.aws.amazon.com/rss/all.rss | RSS; each item = feed event, no resolve time | none | pubDate (PST/PDT parsed with explicit offsets) | 38 events, Mar-Sep 2026 | PASS (no durations -> AWS downtime UNKNOWN) |
| azure_rss | rssfeed.azure.status.microsoft/en-us/status/feed/ | RSS | none | pubDate | feed empty at test time (valid) | PASS |
| gcp_incidents | status.cloud.google.com/incidents.json | JSON with begin/end, affected_products | none | begin, end, modified | 8 incidents, Feb-Oct 2026 | PASS |
| probe_rbi_fbil | www.rbi.org.in home page, 'Exchange Rates' box (Source: FBIL) | HTML parser `parse_rbi_fx`; date from 'As at' line; starred rows use the starred date | none | 'As at 1.00pm of <date>' | daily | Parser PASS on saved page (USD 92.7148, 10 Dec 2026); first production run after 14:00 IST - verify in acceptance A6 |
| fx_usd_inr | api.frankfurter.dev (ECB reference) | JSON | none | date | daily | PASS - labelled fallback, NOT RBI/FBIL |
| fbil.org.in | www.fbil.org.in | JavaScript app, no rates in HTML | - | - | - | snapshot only |

Rules applied in code: timeouts (10 s connect / 60-180 s read), 3 retries with backoff on 429/5xx, idempotent UPSERT with row hash,
failed source never deletes or zeroes data, every fetch logged in `source_fetch_log`, scheduled maintenance kept separate
(`impact='maintenance'` excluded from MTTR), lock file + 12-minute limit + IgnoreNew on the task.

Notices: NVD - "This product uses the NVD API but is not endorsed or certified by the NVD." EPSS - FIRST.org, free use with attribution.
Vendor names are used only to label public status data; no logos.
