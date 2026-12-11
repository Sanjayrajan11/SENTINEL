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

## UI/UX correction phase (10 Dec 2026, night) - owner rejected the first redesign
Backup of the previous working implementation: `D:\sentinel_backup_pre_redesign_20261210` (powerbi, ui, streamlit_app.py, svg_assets.py, docs). Data layer, DAX measures, DirectQuery, ingestion, security untouched; new measures only added (`powerbi/measures_extra.py`).
| Item | Status | Evidence |
|---|---|---|
| Power BI: all 7 pages re-laid out (1280x720, black canvas, charcoal cards, header + 7-button navigation bar, KPI strips, donut/bar/column/line/scatter charts, compact tables) | BUILT, static tests PASS (9 PBIP tests incl. in-canvas / no-overlap check, no decorative images in tables, 7 nav buttons, no navy hex); **Desktop rendering UNTESTED** - owner must open the rebuilt PBIP and report what looks wrong | I cannot drive Power BI Desktop's authoring UI reliably; the report is generated as PBIR from `powerbi/build_pbip.py` |
| Page 3 layered dependency view | BUILT (scatter: 4 columns = layers, nodes coloured by state, click filters the details table). Power BI has no native edge lines or 3D, so affected paths are listed in the table below; the true 3D is in Streamlit | UNTESTED in Desktop |
| Status colours in tables | status glyph badges (green/amber/red/grey circles) in measures; chart colours by state via data-point rules | UNTESTED in Desktop |
| Incident 7/30/90 day window, SLA unknown shown separately, KEV unknown CVSS counted not plotted | BUILT (DAX), UNTESTED in Desktop | |
| Streamlit 3D redesign | PASS (sandbox render, 1500-1920 px): four translucent layer planes with labels, structured barycentre ordering, symbols per node type, amber failing path, focus path, client SLA stems, "Replay propagation" animation, rotate/zoom/reset/fullscreen via Plotly toolbar, camera presets, radial architecture tab, 2D map preserved | docs/screenshots/desktop_today.png, desktop_blast-radius.png |
| Shareable what-if link `?scenario=cf_cdn` | PASS (used for the screenshots) | |
| Multiselect chips unreadable (white on white) | FIXED | screenshot |
| Sandbox regression | PASS 74 tests | |

## Power BI Desktop acceptance round (10 Dec 2026, 22:30-22:45 IST) - real Desktop inspection
Method: generated PBIP (`python powerbi\build_pbip.py`) opened in the real Power BI Desktop, every page viewed at actual size after the DirectQuery visuals loaded, navigation/slicers/simulator exercised by hand. The report is rebuilt from the generator each time, so none of these fixes is a manual Desktop edit. Real Desktop screenshots were viewed during the session but are NOT stored in the repo (capture them with `tests\capture_screenshots.ps1` or Win+Shift+S).

### Defect register (found in Desktop -> corrected in generator)
| # | Page | Defect | Severity | Root cause | Correction | Re-verified in Desktop |
|---|---|---|---|---|---|---|
| 1 | All | 7 nav buttons drawn as empty outlines | High | actionButton `text/fill/outline` need a `default` state selector plus a selector-less `show` entry | selector + show entries; labels Overview / Vendors / Digital Twin / Cyber Risk / Decisions / SLA Recovery / Data Health, active page highlighted | PASS (Ctrl+click Vendors opened page 2) |
| 2 | All | no live-data context | High | none existed | global status strip from `pbi_kpi` measures: LIVE/DEGRADED/STALE/OFFLINE/UNKNOWN computed from data age and source health, last ingestion, engine run, query time, intervals, next expected ingest | PASS (showed LIVE, 5-15 min ago) |
| 3 | 2 | white placeholder card + blank frequency chart | High | `Incidents in Window` measure referenced a measure inside a table filter (error: PLACEHOLDER in True/False filter) | cutoff held in a VAR | PASS (142 = sum of vendor bars) |
| 4 | 2 | window filter showed "All"; (Blank) vendor | Med | multi-select, blank DirectQuery member | single-select default 30, not-null filter | PASS |
| 5 | 1 | empty client table, misleading service bar (state rank) | High | no empty state; rank not a count | status message card, service status table with badges, vendors sorted descending, no totals | PASS |
| 6 | 3 | layer 1/4 nodes clipped; depth chart showed disruption depth 0 for all | High | auto axis range; wrong measure | axis 0.5-4.5 / 0-15, "Modelled nodes per layer" via calculated `Layer` column, disruption-status card | PASS |
| 7 | 4 | severity not coloured, raw headers | Med | no point colours; raw names | `CVSS Band` column coloured critical red / high orange / medium amber / low grey; readable headers; sort by impact score | PASS |
| 8 | 5 | slider value boxes blank, service not defaulted, reasoning unreadable, plain-INR text | High | what-if slicers without selection | dropdown slicers with persisted defaults (250000 / 0.8 / 3), single default service `payments`, current-value cards, wrapped reasoning table, Indian grouping | PASS (outage 0.5 h gave cost 1,00,000 vs best option 77,500, label "Fallback beats waiting") |
| 9 | 6 | (Blank) vendor/deadline/eligibility, ₹0 unexplained | Med | blank members | blank excluded, `Unknown / insufficient data` label, "Unknown, not zero (12/16 rows)" card | PASS |
| 10 | 7 | no empty state for errors, raw headers, truncated engine time | Med | - | "No current source errors reported." card, readable headers, shorter engine-run format | PASS |
| 11 | All | black bars, 1280x720 | Low | canvas not 16:9 | 1328x747 canvas | PASS |
| 12 | 2/6/others | History coverage shows 2,774.00; eligibility legend truncated | Low | column formats | - | OPEN (cosmetic) |

### Live refresh evidence (Desktop, auto page refresh PT1M, no Refresh click)
22:35:40 -> 22:41:15 -> 22:43:39 query time advanced by itself; last ingestion advanced 22:28 -> 22:43 after the scheduled task ran. Upstream status pages may not change between runs, so only the timestamps (not the incident counts) are claimed as proof. Desktop monitoring needs the local PostgreSQL, scheduler and credentials running; Streamlit Cloud uses its own fetch cycle.

### Not verified / open
Streamlit redeploy and mobile check of this build, fresh-clone test, GitHub push of this batch, stored Desktop screenshots: UNTESTED (owner steps). No 100-point score is claimed.

## Final correction round (11 Dec 2026, 11:33-12:05 IST)

Verified in the real Power BI Desktop build (opened from `powerbi/SENTINEL/SENTINEL.pbip`, all 7 pages navigated and inspected after the final rebuild unless noted).

| # | Defect found in Desktop | Fix | Re-verified |
|---|---|---|---|
| 1 | Header textbox scrollbars / clipped subtitle | Single two-paragraph header textbox | Yes, all pages |
| 2 | Live strip not dynamic | 8 data-driven tiles (status, last ingestion IST, freshness, engine time, query time, sources healthy, intervals, next ingestion); status derived from data age, not hardcoded | Yes, advanced live |
| 3 | Duplicate / truncated KPIs | De-duplicated, renamed | Yes |
| 4 | Decisions reasoning showed non-lakh "₹ 200,000" | Manual lakh grouping in DAX (FORMAT en-IN does not group) | Yes: "₹ 2,00,000/h" |
| 5 | Reasoning named the wrong best option (Queue orders) and break-even card 0.30 vs table 0.72 | Best option/break-even now selected by TOPN over option names | Yes: Fail over payments, 0.72 h |
| 6 | SLA "Not eligible" bar green | Neutral grey | Yes |
| 7 | No dependency edges in Power BI | Config-derived 'Dependency Edges' table (not live data; labelled) | Yes |

Independent arithmetic check (payments, 2.5L/h, 0.8, 3 h): wait = 2,00,000 x 3 = 6,00,000; best option 1,90,000; saving 4,10,000. Matches card, chart and reasoning.

Live evidence: unattended ingestion at 11:43 and 11:58 (freshness reset to 0 min, open vendor incidents 3 to 2, next ingestion 12:13); dashboard query time advanced without clicking Refresh; 16/16 sources, 46 runs in 24 h (1 historical partial). Engine and ingestion run only while the laptop is awake with local PostgreSQL and Task Scheduler (overnight gap visible).

Tests: 75 passed (sandbox PostgreSQL 16).

Known limitations: Cyber scatter points overlap (EPSS clusters near 1.0, markers not severity-coloured); no native Power BI graph/3D (3D is in Streamlit); history-quality column truncated at the table edge; not yet done in this round: Streamlit re-verification, push, redeploy, fresh-clone test (owner-run scripts).

## Release acceptance round (11 Dec 2026, 12:14-12:45 IST) - defect register

Every "Verified" entry was checked in the real Power BI Desktop build opened from `powerbi/SENTINEL/SENTINEL.pbip` after the final rebuild.

| # | Issue | Correction | Evidence | Status |
|---|---|---|---|---|
| 1 | Wide side margins, content narrower than canvas | Content now spans the 1366-wide canvas (16 px margins), strip, nav and body rescaled | Desktop, all pages | Verified |
| 2 | Redundant empty impacted-client table | Removed; one message card names impacted configured (hypothetical) clients or says none | Overview | Verified |
| 3 | Vendors: duplicate "Vendor" card; MTTR KPI took MAX of vendor medians (misleading for "All") | MTTR card shows a value only for one selected vendor ("Select one vendor" otherwise); history table widened | Vendors | Verified |
| 4 | Digital Twin: scattered dots and overlapping labels | Four layer cards (tables with state badges), click-to-filter; dependency tables bound to the real configured edges; selecting Payments filtered both path tables to Payments; other layers stay visible | Digital Twin | Verified. Native Power BI cannot draw edge lines; 3D and 2D graph remain in Streamlit |
| 5 | Cyber scatter overplotting | Replaced by a risk matrix (CVSS band x EPSS percentile band), real data only, EPSS described as a percentile rank not a probability | Cyber Risk | Verified |
| 6 | Decisions listed only 3 services | Slicer lists all six configured services; AI Assist shows "Not configured", Auth shows "No approved option" (its only option is flagged unsafe), Payments shows full comparison | Decisions (3 services checked) | Verified |
| 7 | Chart listed other services' options; option rank was global | Wait-cost series blank when no option for the selected service; rank computed per service | Decisions | Verified |
| 8 | Blank KPIs | "Not configured" / "No approved option" / "N/A" text measures, lakh formatting | Decisions | Verified |
| 9 | SLA: "Estimated credit INR 0" implied a result | Card reads "INR 0 on 4 evaluated rows"; coverage card "25% evaluated (4 of 16 rows)"; unknown stays unknown | SLA | Verified |
| 10 | Data Health truncated headers; overnight gap connected by a line | Shorter headers, whole-number minutes; duration per run as separate bars so the gap stays visible | Data Health | Verified |
| 11 | Streamlit had no real status indicator | `live_state()` derives LIVE / DEGRADED / STALE / OFFLINE / UNKNOWN from data age, source health and refresh errors; only LIVE pulses (CSS, respects reduced motion) | Unit test; not yet viewed in the deployed app | Code tested, deployment UNVERIFIED |
| 12 | Power BI animation | Not supported for a pulsing indicator; status tile is data-driven without animation | - | Documented limitation |

Live evidence this round: unattended ingestions at 12:13 and 12:28 (freshness reset, next-ingestion tile advanced to 12:43), engine at 12:18 and 12:33, query time advanced with no manual refresh. No upstream record change was fabricated.

Regression: 76 tests passed (sandbox PostgreSQL 16). Secrets audit over 370 tracked/untracked non-ignored files: no matches; `config/sentinel.cred` is git-ignored.

Open blockers (owner-run, cannot be done from this session): `tests\publish_github.ps1`, verifying local HEAD equals origin/main, Streamlit Cloud redeploy check (desktop, mobile, 3D twin, pulse), `tests\fresh_clone_test.ps1`, `tests\capture_screenshots.ps1` for stored full-page screenshots. Still untested: all 7 pages were inspected live in Desktop, but I did not click through every slicer combination or fit-to-page view.

## Final verification round (11 Dec 2026, 12:53-13:05 IST)

Evidence: owner publish f8a5475 (370 files), local HEAD == origin/main, fresh-clone test 42/42, no credential/db files tracked.

| Check | Result | Evidence |
|---|---|---|
| Deployed Streamlit: LIVE pill + pulse | PASS | iframe DOM: class `s-pill live`, animation `s-pulse` 2 s, "data 24 min old" |
| Deployed Streamlit: auto-refresh | PASS | selector "every 30 min", last refresh + next-in countdown shown |
| Deployed Streamlit: mobile 375x812 | PASS | stacked layout, sidebar drawer |
| Deployed Streamlit: 2D map, 3D twin | PASS | layered nodes/edges render; 3D layer planes render |
| Streamlit radial 3D tab, camera, replay on cloud | UNTESTED on cloud (verified in laptop screenshots only) | |
| Power BI Decisions: Payments, Auth, AI Assist | PASS | earlier round |
| Power BI Decisions: CI/CD | PASS | cost 2,93,907; saving 3,06,093; break-even 1.09 h (formula: 6,00,000 - saving) |
| Power BI Decisions: Team Collaboration | PASS | "Not configured" / N/A, cost of waiting 6,00,000 only |
| Power BI Decisions: Delivery Tracking | UNTESTED interactively (same no-model path as Team Collaboration/AI Assist) | |
| Power BI Vendors: window 7 / 30 | PASS | 7 d = 50 incidents, 30 d = 143 |
| Power BI Vendors: vendor select (Cloudflare) | PASS | 28 incidents (matches bar chart), DEGRADED, MTTR 0.87 h; all-vendor charts unaffected |
| Power BI Vendors: window 90 | UNTESTED | |

Note: repo screenshots `docs/screenshots/live_*.png` are Streamlit captures; Power BI pages were verified live in Desktop and are not stored as image files.
