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
| GitHub publish | PASS | 191 tracked files, commit 57aeb54, local HEAD = origin/main (MIT LICENSE preserved, commit 7c157b4) - owner-run script output |
| Streamlit Cloud deployed, 8 pages open | PASS | all 8 URL paths opened in the built-in browser on 10 Dec ~21:15-21:35 IST |
| Cloud fetches live without the laptop DB | PASS | Data Health shows each adapter fetched at 15:41 UTC (21:11 IST) from the cloud; the laptop was not involved (no DB credentials in the repo) |
| Cloud freshness / Refresh data now | PASS | "Data as of" moved 21:11 -> 21:18 IST after the button |
| Cloud Counterfactual (auth, Rs 1,20,000/h) | PASS | wait Rs 2,40,000 at 2.00 h; Rs 2,70,000 at 2.25 h (hand check ok); break_glass excluded by safety check |
| Cloud SLA credit (EC2 region SLA, 3500 USD, 100 min) | PASS | uptime 99.7760 %, tier 10 %, USD 350 -> Rs 32,450.18 (350 x dated rate); matches hand formula |
| Cloud what-if scenario (cf_cdn failed) | PASS | a client turns CRITICAL, banner says what-if, not observed |
| Cloud vs Power BI same facts | PASS | KEV matches 264, ransomware 81, Cloudflare DEGRADED in both |
| Public access without any login | PASS (owner-verified) | owner opened the public URL in a normal and an incognito browser on his phone |
| Phone and second browser | PASS (owner-verified) | phone, normal + incognito browsers |
| Automatic refresh of the cloud page | IMPLEMENTED (sandbox: slot logic unit test PASS); cloud before/after evidence UNTESTED until redeployed | see Enhancement phase below |

## Why the cloud shows 15/15 and the laptop 16/16
The laptop ingests 16 sources: cisa_kev, nvd_recent, nvd_kev_enrich, epss_kev, fx_usd_inr, probe_rbi_fbil, six Statuspage feeds
(github, cloudflare, atlassian, openai, zoom, jira), slack_status, aws_rss, azure_rss, gcp_incidents. The cloud path
(`src/live_fetch.py`) runs the same adapters except `nvd_recent`, the incremental "recently modified CVEs" feed with a cursor that
fills the local vulnerability table. The cloud app has no database or cursor, and takes CVSS from `nvd_kev_enrich`, so no cloud page
needs it. Evidence: cloud Data Health has 15 rows with no nvd_recent row; logs/ingest.log shows nvd_recent ok on the laptop.
It is a design difference, not a failed source. The Data Health page now states it (needs the next push to appear on the cloud).

## Remaining limitations (honest)
- Streamlit auto-refresh works only while a browser tab is open (Streamlit Cloud runs no code for an idle app); continuous background ingestion is the laptop PostgreSQL task. First load takes about 30 s because of NVD pacing.
- Power BI runs only on the laptop (no Service account); CRITICAL risk image cannot be shown live without a real critical vendor;
  slicers show a DirectQuery "(Blank)" member; slider value text is low-contrast.
- Azure SLA tiers UNVERIFIED (UNKNOWN); AWS feed has no end times; SaaS SLAs UNKNOWN unless the user enters a contract.
- Hourly exposure, switching costs and client SLAs are labelled example assumptions; money figures are scenario estimates.
- Not done yet: Module E screenshots, demo video, pitch / resume bullets, fresh-clone test.


## Enhancement phase (10 Dec 2026, evening) - redesign, 3D, auto-refresh
| Requirement | Status | Evidence |
|---|---|---|
| Monochrome palette (#000000 / #121212 / #1C1C1C / #FFFFFF / #B3B3B3 / #333333), navy removed | PASS in Streamlit (sandbox screenshots, 1920 px, `docs/screenshots/`); Power BI: theme rebuilt, test_pbip asserts no navy/cyan hex remains (PASS); visual check in Desktop UNTESTED until the owner reopens the PBIP | red/amber/green only for risk and health |
| Interactive 3D in Streamlit | PASS (build + render) | Plotly Scatter3d/Surface: 3D digital twin and 3D dependency network (Today), 3D cascade + client SLA stems (Blast Radius), 3D KEV risk landscape (Vulnerabilities), 3D incident surface (Vendor Trust), 3D financial-exposure surface (Decision Engine); rotate/zoom/hover/camera presets/focus node; headless Chrome with WebGL rendered the twin. 2D map kept and labelled 2D |
| Click selection inside 3D | LIMITATION | Plotly 3D in Streamlit cannot send click events; selection = "Focus a node" selector highlighting upstream/downstream path |
| Auto-refresh (configurable) | PASS (logic) | sidebar interval Off/5/10/15/30/60 min (default 30, env SENTINEL_REFRESH_MIN); one shared refetch per window; failed refresh keeps last snapshot, 120 s back-off, stale warning; sidebar + page strip show last refresh, next refresh, sources OK x/y. tests/test_refresh_3d.py |
| Cloud auto-refresh before/after | UNTESTED | needs redeploy; procedure in docs/DEPLOY_STREAMLIT.md: set 5 min, wait without clicking, "Last refresh" must advance |
| Power BI native 3D | NOT AVAILABLE | Power BI has no native interactive 3D visual; SENTINEL keeps isometric 2.5D image switching (monochrome) and links to the Streamlit 3D views. No custom/marketplace visual used |
| Power BI slicer "(Blank)" and slider text | FIX BUILT, Desktop check UNTESTED | dimension slicers carry a "not null" filter; slider/list/numeric-input text white on dark; asserted by test_pbip |
| Mobile layout | PASS (sandbox 390 px screenshots of Today and Decision Engine: KPI cards stack, controls readable, no clipped text); real-phone check of the new build UNTESTED | |
| Sandbox regression | PASS | 73 tests (was 69), 0 failures |
| Fresh-clone test, live screenshots, redeploy, push | UNTESTED - owner-run scripts `tests\fresh_clone_test.ps1`, `tests\capture_screenshots.ps1`, `tests\publish_github.ps1` | |
Screenshots in docs/screenshots are taken from the test FIXTURE (marked on screen), not live data.
