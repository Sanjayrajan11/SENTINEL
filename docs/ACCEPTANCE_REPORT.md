# SENTINEL acceptance and regression report

Date: 10 Dec 2026 (IST). Evidence rule: PASS only with a log line, screenshot or recorded output; otherwise UNTESTED / BLOCKED.
Public app: https://sentinel-business-intelligence.streamlit.app/ · Repo: https://github.com/Sanjayrajan11/SENTINEL (commit d64c3f2 at first publish)

## Results

| Area | Result | Evidence |
|---|---|---|
| Module A ingestion (10 checks) | PASS | logs/module_a_report.json, scheduled runs 16/16 ok (e.g. run 31 at 20:43 IST) |
| Module B engine (B1-B7, B9, B10) | PASS (B8 INFO) | tests/acceptance.py; B10 run 20261210T195401-6a9ef6: read ok, CREATE/INSERT denied in read-only role |
| Python tests (sandbox, PG16) | PASS 69/69 (last full run before the Power BI changes) | pytest |
| PBIP static tests on the laptop | PASS 7/7 | publish_github.ps1 transcript, 10 Dec 21:0x |
| Power BI Desktop, 7 pages, live DirectQuery | PASS | PROJECT_STATE.md 20:12-20:45 |
| Power BI automatic page refresh | PASS | Queried-at 20:33:59 -> 20:36:34 and Last ingestion 20:28 -> 20:43 without pressing Refresh |
| Security audit before publish | PASS | 189 files staged, 0 private paths, 0 token-like strings, 0 files containing either role password; false positive in the scanner's own pattern fixed (github_pat[_]) |
| GitHub publish | PASS | local HEAD = origin/main d64c3f2 |
| Streamlit Cloud deployed, 8 pages open | PASS | all 8 URL paths opened in the built-in browser on 10 Dec ~21:15-21:35 IST |
| Cloud fetches live without the laptop DB | PASS | Data Health shows each adapter fetched at 15:41 UTC (21:11 IST) from the cloud; the laptop was not involved (no DB credentials in the repo) |
| Cloud freshness / Refresh data now | PASS | "Data as of" moved 21:11 -> 21:18 IST after the button |
| Cloud Counterfactual (auth, Rs 1,20,000/h) | PASS | wait Rs 2,40,000 at 2.00 h; Rs 2,70,000 at 2.25 h (hand check ok); break_glass excluded by safety check |
| Cloud SLA credit (EC2 region SLA, 3500 USD, 100 min) | PASS | uptime 99.7760 %, tier 10 %, USD 350 -> Rs 32,450.18 (350 x dated rate); matches hand formula |
| Cloud what-if scenario (cf_cdn failed) | PASS | a client turns CRITICAL, banner says what-if, not observed |
| Cloud vs Power BI same facts | PASS | KEV matches 264, ransomware 81, Cloudflare DEGRADED in both |
| Public access without any login | UNTESTED | my test browser is signed in to Streamlit; the owner must open the URL in a private window / phone |
| Phone and second browser | UNTESTED (owner step) | |
| Automatic refresh of the cloud page | NOT IMPLEMENTED by design | cache TTL 30 min; data refreshes on new session after TTL or on the button. Power BI is the auto-refreshing view |

## Why the cloud shows 15/15 and the laptop 16/16
The laptop ingests 16 sources: cisa_kev, nvd_recent, nvd_kev_enrich, epss_kev, fx_usd_inr, probe_rbi_fbil, six Statuspage feeds
(github, cloudflare, atlassian, openai, zoom, jira), slack_status, aws_rss, azure_rss, gcp_incidents. The cloud path
(`src/live_fetch.py`) runs the same adapters except `nvd_recent`, the incremental "recently modified CVEs" feed with a cursor that
fills the local vulnerability table. The cloud app has no database or cursor, and takes CVSS from `nvd_kev_enrich`, so no cloud page
needs it. Evidence: cloud Data Health has 15 rows with no nvd_recent row; logs/ingest.log shows nvd_recent ok on the laptop.
It is a design difference, not a failed source. The Data Health page now states it (needs the next push to appear on the cloud).

## Remaining limitations (honest)
- Public no-login access, phone and second-browser checks are owner steps.
- Cloud page does not auto-refresh; 30-minute cache; first load takes about 30 s because of NVD pacing.
- Power BI runs only on the laptop (no Service account); CRITICAL risk image cannot be shown live without a real critical vendor;
  slicers show a DirectQuery "(Blank)" member; slider value text is low-contrast.
- Azure SLA tiers UNVERIFIED (UNKNOWN); AWS feed has no end times; SaaS SLAs UNKNOWN unless the user enters a contract.
- Hourly exposure, switching costs and client SLAs are labelled example assumptions; money figures are scenario estimates.
- Not done yet: Module E screenshots, demo video, pitch / resume bullets, fresh-clone test.
