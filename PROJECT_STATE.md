# SENTINEL - PROJECT_STATE

Updated: 10 Dec 2026, ~16:25 IST (after first laptop acceptance run)
Deadline: 13 Dec 2026, 18:00 IST. All files on D:\sentinel; database `sentinel`, tablespace `sentinel_ts` = D:\sentinel\pgdata.

## Status
| Module | Status | Evidence |
|---|---|---|
| A - sources + live ingestion | PASS: A1-A10 10/10 (laptop PG 17.12, run 2 at 16:13 IST, incl. sp_jira natural run) | logs/ingest.log, logs/module_a_report.json, SOURCE_REGISTRY.md |
| B - analytics + engines | PASS (mandatory B1-B7, B9: 8/8, run 2 at 16:13 IST); B8 INFO; B10 BLOCKED (live negative test not machine-recorded) | 48/48 tests in the cloud sandbox (PG16), see below |
| C - Streamlit | BUILT; sandbox tests PASS; laptop + cloud acceptance PENDING (owner steps) | see Module C section |
| D - Power BI | BUILT (views, assets, PBIP, tests); Desktop verification PENDING (owner) | see Module D section |
| E - docs/release | DRAFTED (README, BRD, KPI + data dictionary, As-Is/To-Be, business case, competitor gap); acceptance (fresh clone, screenshots, demo, pitch) PENDING | docs/ |

## Module A evidence so far (observed in logs, no manual substitution)
- Setup verified: venv on D:, DB `sentinel` ts=`sentinel_ts` (13:35).
- Runs 1-2 manual (13:36, 13:39): 15/15 sources ok. Scheduled runs: 13:43 (run 3) and 13:58 (run 4): 15/15 ok each.
- Watchdog scheduled 13:50:30: "healthy (last ok run 7 min ago)".
- NVD `hasKev` bulk enrichment (13:43 scheduled run): 1,821 KEV CVEs, 1,782 newly enriched in 4.4 s, remaining 0.
- RBI/FBIL official rate: parser added; scheduled runs 13:58, 14:13, 14:28, 14:43, 14:58 each parsed 6 currencies, USD/INR 92.7148 as at 10 Dec 2026 (source FBIL via RBI home page). ECB rate 92.5 kept as labelled fallback.
- Mid-check 15:05 IST: scheduled runs 5-8 (14:13, 14:28, 14:43, 14:58) all 15/15 ok; watchdog 14:50:31 healthy. Fix deployed 15:06: FX upserts now log new vs changed correctly (was logging every upsert as new; DB had no duplicates).
- Checkpoint 15:52 IST (from logs/ingest.log): scheduled runs 3-11 at 13:43, 13:58, 14:13, 14:28, 14:43, 14:58, 15:13, 15:28, 15:43
  = 9 of 9 slots, every run 15/15 sources ok, 0 ERROR/WARN lines, no skipped (lock) runs. Watchdog 13:50:30 and 14:50:31 healthy.
  module_a_report (15:43 run): kev 1,821; vulnerabilities 8,914; EPSS 1,818; components 824; incidents 258; fx 8; all sources OK.
- Still to verify with the DB (owner command): duplicates, KEV/incident traces, Windows task results (A2-A9).

## Module B built (files on D:\sentinel)
config/stack.yaml (labelled sample), config/assumptions.yaml (example assumptions), config/sla_catalog.yaml (AWS EC2 + GCP Compute
published terms with source links; Azure UNVERIFIED; SaaS UNKNOWN), config/playbooks.yaml, sql/analytics.sql, src/engine.py,
src/sentinel_engine/{graph, observe, scoring, clock, counterfactual, sla, money, blast, playbook, config, data}.py,
docs/FORMULAS.md, docs/HAND_CHECKS.md, tests/*.py, tests/run_acceptance.ps1.

Engines: Business Digital Twin + cascade (AND/OR, loops, shared deps, paths, confirmed vs inferred), Client Blast Radius (SLA clock),
Vendor Trust (MTTR, frequency, severity mix, history window; uptime UNKNOWN), impact score with contributions, KEV prioritisation +
Patch Deadline Clock, scenario exposure in INR, counterfactual decision engine (break-even, sensitivity, approval + rollback, never
executes), SLA recovery (tiers, credit, claim deadline, evidence pack), playbooks + preventive recommendations.

## Test evidence (cloud sandbox, not the laptop)
- 39 unit tests + 1 aggregation test: PASS (pure Python 3.13).
- 8 DB tests on PostgreSQL 16 with the real CISA KEV catalogue (1,821 rows) + labelled fixtures: PASS (analytics.sql idempotent;
  Module A schema re-apply after analytics.sql OK; schema-mode cleanup leaves nothing behind).
- Hand checks: scores 82.2 / 92.2 / 55.1; rankings payments (fallback 1,90,000 < partial 3,02,500 < wait 6,00,000) and cicd
  (wait 13,875 < runner 27,750); SLA credits AWS INR 32,375 (claim by 2027-02-28) and GCP INR 2,03,500 (claim by 2027-01-29). PASS.
- Production is PostgreSQL 17 on Windows: every DB-dependent result above is UNTESTED there until run_acceptance.ps1 runs.

## Findings / blockers
1. Atlassian umbrella status page has 0 components and newest incident Mar 2025 -> Jira leaf is UNKNOWN, so Delivery Tracking and
   two sample clients show UNKNOWN (honest, but weak for the demo). Candidate jira-software.status.atlassian.com: blocked from
   Claude's network; acceptance check B8 tests it from the laptop. Add only after it passes and owner approves.
2. Azure VM SLA tiers: official global SLA is a download-only document; not verified -> Azure credit UNKNOWN. Owner can download
   the WW SLA (1 Dec 2026) and confirm tiers, then status can become PUBLISHED.
3. AWS RSS has no start/end times -> AWS observed downtime UNKNOWN unless entered by the user (by design).
4. Sample stack matches 264 KEV CVEs, all past their CISA due date (old CVEs). Recommendations aggregate per service and say
   "past federal deadline does not prove unpatched". Module C should let the user mark patch status.
5. Unattended code execution on the laptop is not authorised (owner decision 13:52): DB acceptance needs the owner to run one command.

## Next command (owner, PowerShell)
    powershell -ExecutionPolicy Bypass -File D:\sentinel\tests\run_acceptance.ps1
Then share the SUMMARY block (or say done; Claude reads logs\acceptance_A.json, acceptance_B.json).

## Remaining time plan
Dec 10 evening: fix anything acceptance shows; Module A + B PASS. Dec 11: Module C (Streamlit). Dec 12: Module D (Power BI live,
3D visuals). Dec 13: Module E + release by 18:00 IST.

## Laptop acceptance run 1 (10 Dec 15:56 IST, PostgreSQL 17.12) - evidence: logs/acceptance_A.json, acceptance_B.json
Module A: 9/9 PASS. 11 runs (9 scheduled slots 13:43-15:43, runs 1-2 manual), all ok, no gaps; 0 duplicates; KEV
CVE-2026-131530 traced to the live CISA catalogue; GitHub incident 53t083fsgv4t traced to the live API; both tasks LastTaskResult 0,
watchdog 13:50/14:50 healthy; official FBIL USD/INR 92.7148 preferred, ECB fallback kept.
Module B: B1, B3-B7 PASS; B8 INFO (Jira Software Statuspage reachable: HTTP 200, 12 components).
B2 FAIL: negative_durations = 2.
Root cause: some feeds publish no start time (the OpenAI feed has no started_at); ingest stores created_at (publication time)
as the start. Incident 01M8PEZ6ST0071XMVZ4067FTR0 was posted at 14:50:30Z after being resolved at 14:07:00Z (30 Nov 2026), so
resolved - start < 0. The second row will be named by B2's new evidence list.
Fix (analytics.sql only, Module A untouched): start_basis column (source start vs publication time); resolution before
start/publication -> duration UNKNOWN + quarantined in new view v_incident_quality (raw timestamps shown); MTTR counts
publication-based durations. B2 kept (negative = 0) and made stricter: every quarantined row must be proven anomalous in the raw
source JSON. Regression: new DB test fails on the old view and passes on the fix; 49/49 sandbox tests pass; v1 -> v2 view upgrade
and Module A schema re-apply verified.
Next: owner re-runs tests/run_acceptance.ps1.

## Proposal awaiting owner approval: Jira source
Add Statuspage source sp_jira (https://jira-software.status.atlassian.com, same adapter as GitHub) as vendor 'jira'; keep
sp_atlassian. Map the stack's Jira leaf to components "Viewing content" and "Create and edit". Not deployed yet.

## 16:10 IST - sp_jira integrated (owner approved 16:04)
- ingest.py: Statuspage source sp_jira (https://jira-software.status.atlassian.com), vendor 'jira'; sp_atlassian kept. 16 sources.
- stack.yaml: Jira leaf -> vendor jira, components "Viewing content" + "Create and edit" (worst state of the two).
- sla_catalog: jira_cloud UNKNOWN (plan/contract SLA). SOURCE_REGISTRY.md updated.
- Sandbox regression 50/50 PASS (adapter idempotent on a Statuspage-shaped fixture: 2nd run new=0; started_at used, not created_at;
  stale jira source -> UNKNOWN; unmapped Jira components ignored).
- Deployed 16:06 IST, before the 16:13 run. First natural scheduled run with sp_jira = 16:13 IST (verify: acceptance A10).
- Laptop run 1 summary (15:56): unit tests 0, db tests PG17 0, Module A 0, load-config 0, engine run 0, Module B 1 (B2, now fixed).
- New in run_acceptance.ps1: read-only role sentinel_report for Power BI (password in report.cred, owner-only), wait for the next
  natural scheduled run (never triggers one), A10 (16 sources, sp_jira ok, no cross-vendor duplicates), pytest JUnit XML evidence.

## Laptop acceptance run 2 (10 Dec 16:13 IST, PostgreSQL 17.12) - verified
- pytest_unit.xml 41 tests 0 failures; pytest_db.xml 9 tests 0 failures (temporary schema, dropped).
- Module A 10/10 PASS. A10: 16 sources, sp_jira natural scheduled run 13 (16:13:01) HTTP 200, 50 incidents, 12 components; mapped
  "Viewing content" and "Create and edit" present (both degraded_performance at 16:13 - live Jira issue); no duplicates.
- Module B 8 PASS / 0 FAIL / 1 BLOCKED / 1 INFO. B2 now PASS: negative durations 0; 2 quarantined incidents, both proven anomalous
  in the raw source: github dnslv7xdl4fj (raw started_at 20:21:53Z after resolved_at 08:00Z, 27 Oct) and openai
  01M8PEZ6ST0071XMVZ4067FTR0 (created 14:50:30Z after resolved 14:07Z, 30 Nov). B7: no UNKNOWN leaves (Jira observable).
- B10 BLOCKED: role script hit PowerShell 5.1 stop-on-stderr during the (correctly rejected) write attempt, so the summary shows
  'report role 1' and nothing was recorded. Role itself verified read-only by catalog (B9). New tests/report_role_negative_test.ps1
  (no postgres password) records the live test for B10.
- Next: Module C (Streamlit) and Module D files.

## Module C - Streamlit app (built 16:25-16:55 IST) - status: BUILT, sandbox tests PASS; laptop + cloud acceptance PENDING
Files: streamlit_app.py (8 pages: Today, Client Blast Radius, Vulnerabilities, Vendor Trust, Counterfactual Decision Engine,
SLA Recovery, Incident Playbook, Data Health), ui/style.py, .streamlit/config.toml, src/dataset.py (laptop: read-only
sentinel_report -> SQL views; cloud: live), src/live_fetch.py (cloud path reusing Module A parsers), src/sentinel_engine/pyanalytics.py
(Python twins of the SQL views), engine scenario mode (user what-if failures labelled SCENARIO, never observed).
Sandbox evidence: 62/62 tests (AppTest renders all 8 pages with no exception; sidebar scenario on cf_cdn changes Blast Radius;
decision ranking changes with expected outage and matches hand check 1,90,000 / 3,02,500 / 6,00,000; SLA page = 99.5968 %, 10 %,
INR 32,450.18 at 92.7148, claim by 2027-02-28; SQL vs Python parity on PG16 incl. real KEV catalogue). Screenshots reviewed.
PENDING (owner): tests/run_module_c.ps1 on the laptop (AppTest + PG17 parity + DB-vs-live smoke + local app), GitHub push,
Streamlit Community Cloud deploy, open URL on phone + second browser.

## Module D - Power BI live command center (built 16:55-17:35 IST) - status: BUILT; Desktop acceptance PENDING
- sql/powerbi.sql: star-style pbi_* views (dim date/vendor/node/state, facts incident/KEV/node state/blast/decision ranking/SLA/
  source health/ingest runs, vendor live state, vendor MTTR, KPI row) + tables asset_svg, cfg_cf_options, cfg_exposure.
  Applied twice on PG16 (idempotent); read by sentinel_report.
- src/svg_assets.py: 21 original isometric 2.5D SVGs (7 page, 10 provider, 4 risk) -> data URIs (max 6,825 chars); contact sheet reviewed.
- powerbi/build_pbip.py -> powerbi/SENTINEL (89 files): TMDL model (18 DirectQuery tables, 3 what-if tables, 11 relationships,
  ~45 measures incl. ImageUrl image switching and counterfactual cost/rank/break-even), PBIR report with 7 pages, alt text and
  descending tab order on every visual, custom midnight theme. Built on D: at 16:39.
- tests/test_pbip.py 6/6: every visual field and DAX reference exists in the model (proven to fail on a broken reference).
- src/register_engine_task.ps1: 'SENTINEL Engine' every 15 min so Power BI shows a fresh snapshot (owner registers via run_module_d.ps1).
- UNTESTED until Desktop opens it: PBIR/TMDL acceptance by Power BI Desktop, credentials, auto page refresh, image rendering,
  card values vs logs/powerbi_expected.json, page 5 hand check (6,00,000 / 1,90,000 / 3,02,500).
Sandbox regression after Module D: 68/68 tests PASS.
Owner steps: docs/OWNER_CHECKLIST_1930.md

## 17:00 IST - consistency + Module E drafts
- Streamlit vendor live state now uses the same rule as Power BI view pbi_vendor_live (parity test on PG16 PASS: CRITICAL/DEGRADED).
- Docs drafted: README.md, docs/BRD.md, KPI_DICTIONARY.md, DATA_DICTIONARY.md, AS_IS_TO_BE.md, BUSINESS_CASE.md,
  COMPETITOR_GAP.md (StatusGator, PagerDuty, ServiceNow, Datadog - from their public docs; honest limits stated),
  POWERBI.md, DEPLOY_STREAMLIT.md, OWNER_CHECKLIST_1930.md. .gitignore keeps *.cred, logs, data, pgdata, .venv out of git.
- Sandbox regression: 69 tests PASS + parity PASS.
- Ingestion: runs every 15 min with 16/16 sources ok (latest checked 16:28).

## 19:20 IST pre-return check (from logs/ingest.log)
- Scheduled runs 15-25 (16:43 to 19:13): 11 of 11 slots, every run 16/16 sources ok, 0 ERROR/WARN, no skipped runs, no gaps.
- Watchdog 16:50, 17:50, 18:50: healthy.
- Owner steps: docs/OWNER_CHECKLIST_1930.md.

## 19:42 IST - run_module_d.ps1 results (owner) and fixes
- OK: load-config + assets 0, engine run 0, engine task 0, PBIP build 0, expected Power BI values written.
- PBIP tests: 6 errors, all at setup: pytest could not create its temp folder C:\Users\<user>\AppData\Local\Temp\pytest-of-<user>
  (WinError 5 Access is denied). Not a model/report defect. Fix: tests/conftest.py puts pytest temp in D:\sentinel\.pytest_tmp
  (also keeps SENTINEL off C:). Sandbox: 69/69 with the new conftest.
- B10: script's logging helper was named R, which PowerShell resolves to the Invoke-History alias, so no evidence was written and
  the script still exited 0. PostgreSQL did reject CREATE TABLE and INSERT (owner observed). Fix: helper renamed Write-Evidence;
  exit 1 if the read fails, either write is not rejected, or the 4 evidence lines are not written. Same helper fixed in
  create_report_role.ps1. Read-only restrictions unchanged.
- Status: Module D and B10 NOT passed yet - re-run: tests\rerun_d_fixes.ps1

## 19:46 IST - rerun_d_fixes.ps1 (owner)
- PBIP static tests 6/6 PASS on the laptop (pytest_pbip.xml) after the D: basetemp fix.
- B10: read OK (1,821 KEV rows), CREATE TABLE and INSERT denied ("cannot execute ... in a read-only transaction"), but the
  script's own evidence check failed: it counted physical log lines (expected 4, found 14) and PowerShell's multi-line
  NativeCommandError text was logged. Evidence check, not the database, failed.
- Fix (evidence logging/validation only, permissions unchanged): unique run id; RAW lines keep full psql stdout+stderr per check;
  one structured B10RESULT line per check (expected, exit code, status); validation re-reads the log and needs exactly one PASS line
  for read/create/insert of this run (create/insert must exit non-zero with a read-only / permission-denied error), else exit 1.
  Acceptance B10 now parses the latest structured run (parser checked on pass / fail / no-evidence cases).
- B10 still BLOCKED until the rerun records a structured PASS.

## 19:57 IST - B10 PASS (verified) -> Module B 9/9 mandatory PASS
- logs/report_role_test.txt run 20261210T195401-6a9ef6: read exit 0 (1821 rows); CREATE TABLE exit 1 "cannot execute CREATE TABLE
  in a read-only transaction"; INSERT exit 1 "cannot execute INSERT in a read-only transaction"; B10SUMMARY PASS. Acceptance B10
  parser on this log: PASS. Module B: B1-B7, B9, B10 PASS; B8 INFO.
- Module D evidence so far: load-config/assets/engine/task/build 0; PBIP static tests 6/6 (laptop); SENTINEL Engine task ran on its
  own at 19:48 (eng_run_id 4); powerbi_expected.json read via sentinel_report (16/16 sources, 264 KEV, 5 active incidents, 21 assets).
- Bug found in validation and fixed: pbi_vendor_live / Streamlit showed Slack NO_REPORTED_ISSUE while it had an open incident (Slack
  gives no severity). Now: open incident of unknown severity -> DEGRADED; only informational incidents -> AT_RISK. Parity test
  extended (Slack-style row), sandbox 69/69. Needs `engine.py --load-config` on the laptop (in run_validation_cd.ps1).
- Module D still PENDING: Power BI Desktop open, auto page refresh, card values vs SQL, image switching, page 5 hand check.

## 20:12-20:45 IST - Module D: Power BI Desktop validation (computer control, owner's Desktop)
- Open 1: "Required property 'layoutOptimization'" -> report.json + generator emit "layoutOptimization": "None". Opened: 7 pages, 18 tables.
- All visuals "Error fetching data": exact error "PostgreSQL: No password has been provided but the backend requires one
  (SASL/SCRAM-SHA-256)". Root cause: Desktop data-source credential for localhost;sentinel saved without a password. Fixed in
  Data source settings > Edit credentials (Database, user sentinel_report, password typed by the owner). Role, grants and
  read-only setting unchanged; no static/synthetic data.
- Issues found in Desktop and fixed in powerbi/build_pbip.py (PBIP regenerated, reopened without saving over it):
  count cards showed (Blank) for 0 (KEV Due 14d, Runs Not OK 24h ...) -> `+ 0`; Option Rank was 1 for every option and a
  whole-table ALLSELECTED rewrite failed in DirectQuery ("Table column types should match for 'union all'") -> rank by option_id
  within the selected service (ALLEXCEPT service_id); Decision Label -> "Select one service" unless one service is selected;
  break-even blank for infeasible / unsafe options; service_id column added to the options table; card category labels off,
  full INR figures (no K); row image height 36 px (page hero images 110 px); automatic page refresh 1 minute on all 7 pages
  (format PT1M captured from a Desktop save). Static PBIP tests 7/7 in the sandbox (new test: page refresh + measure rules).
- Desktop results (live DirectQuery via sentinel_report):
  P1 Command Center: 0/3 clients, 0 services impacted, 6 active incidents, 16/16 sources, KEV added 30d 0; node + action tables OK.
  P2 Vendor: vendor slicer switches provider + risk images (Cloudflare DEGRADED, GitHub HEALTHY, none -> UNKNOWN), MTTR card, trust table.
  P3 Cascade: node states with risk images; "services not OK" chart empty because 0 services are not OK.
  P4 Cyber: 264 KEV matches, 264 past CISA due, 0 due in 14 days, 81 known ransomware.
  P5 Counterfactual (payments): wait Rs 6,00,000; fallback_gcp Rs 1,90,000 rank 1, break-even 0.72 h; partial_queue Rs 3,02,500
  rank 2; label "Fallback beats waiting". What-if slider moved -> wait Rs 5,64,000, fallback Rs 1,81,000, break-even 0.74 (recalculates live).
  P6 SLA: estimated credit Rs 0, 12 SLA rows UNKNOWN, GCP rows OK / NOT ELIGIBLE with claim deadlines.
  P7 Reliability: 30 runs 24 h, 0 not OK, 2 quarantined timings, source table 16 rows OK.
- Live refresh verified without pressing Refresh: P7 "Queried at" 20:33:59 -> 20:36:34; P1 "Last ingestion" 20:28 -> 20:43 after
  the scheduled run 31 (ingest.log: status=ok ok=16 failed=0).
- Known, not fixed: slicers show a "(Blank)" item (DirectQuery unknown member; selecting it returns no rows); the CRITICAL risk image
  cannot be shown live until a real vendor is critical; slider value text is dark on dark.
- Module D: PASS in Desktop. Pending owner step: re-run `pytest tests/test_pbip.py` on the laptop after this rebuild.

## 21:00-21:40 IST - GitHub + Streamlit Cloud
- Publish script failed once on a scanner self-match (the GitHub fine-grained-token prefix written inside publish_github.ps1) -> pattern rewritten with a character class; detection re-proved on 5 synthetic tokens. Re-run: AUDIT PASS, PBIP tests 7/7, pushed d64c3f2 to https://github.com/Sanjayrajan11/SENTINEL.
- Streamlit Cloud: https://sentinel-business-intelligence.streamlit.app/ - 8 pages open, live fetch (15 adapters), Refresh works, decision/SLA hand checks match. See docs/ACCEPTANCE_REPORT.md (15 vs 16 sources explained; public no-login test pending owner).
