# SENTINEL - Enterprise IT Disruption & Business Impact Intelligence Engine

When a cloud or SaaS vendor has an incident, or a vulnerability is being exploited in the wild, SENTINEL answers the business
questions: **which client projects and SLAs are exposed right now, what to do today, what waiting would cost, and which SLA
credits can be claimed** - from live public data, with every number labelled observed, assumption or scenario estimate.

Owner: Sanjay Rajan S (GitHub Sanjayrajan11) · Repo: https://github.com/Sanjayrajan11/SENTINEL · Status: release in progress (see PROJECT_STATE.md) · Live app: https://sentinel-business-intelligence.streamlit.app/

## What it does
- **Business Digital Twin + cascade**: vendor components -> shared layers (AND / OR redundancy) -> services -> client projects,
  with root-cause paths, depth and confirmed vs inferred labels; loops and shared dependencies handled.
- **Client Blast Radius** with SLA clock and a client message drafted from live facts.
- **Vulnerabilities**: CISA KEV matched to the stack, CVSS (NVD), EPSS, Patch Deadline Clock, impact score.
- **Vendor Trust**: live state, incidents, MTTR median/p90, history window stated, uptime UNKNOWN by design.
- **Counterfactual Decision Engine**: wait vs fallback vs partial continuity ranked by transparent scenario cost, break-even,
  sensitivity, named human approval and rollback - never executed automatically.
- **SLA Recovery**: published AWS / Google Cloud SLA tiers, credit estimate in INR, claim deadline, evidence pack.
- **Incident Playbook**, **Data Health**, and a **Power BI live command center** (DirectQuery, auto page refresh, isometric 2.5D visuals).

## Screenshots
Taken from the labelled test fixture (not live data); the live app is linked above. Re-capture live with `tests\capture_screenshots.ps1`.

![Today - 3D digital twin](docs/screenshots/desktop_today.png)
![Vulnerabilities](docs/screenshots/desktop_vulnerabilities.png)
![Mobile](docs/screenshots/mobile_today.png)

Interactive 3D views (Streamlit): digital twin, dependency network, cascade + client impact, KEV risk landscape, incident surface,
financial-exposure surface. Power BI has no native interactive 3D; it keeps isometric 2.5D visuals (see docs/POWERBI.md).
Auto-refresh: sidebar interval (5-60 min or off) while a tab is open; background ingestion runs on the laptop. More: docs/ARCHITECTURE_AND_PITCH.md, docs/ACCEPTANCE_REPORT.md.

## Architecture
```
Public sources (CISA KEV, NVD, FIRST EPSS, Statuspage APIs, Slack, AWS/Azure RSS, GCP, FBIL via RBI, ECB fallback)
   |  src/ingest.py  (Windows task every 15 min :13/:28/:43/:58, watchdog hourly, lock, logs)
   v
PostgreSQL 17 'sentinel' (tablespace D:\sentinel\pgdata)  --  sql/schema.sql, sql/analytics.sql, sql/powerbi.sql
   |  src/engine.py (task every 15 min :03/:18/:33/:48) -> eng_* snapshot
   +--> Power BI Desktop PBIP (DirectQuery, read-only role sentinel_report, auto page refresh)
   +--> Streamlit app on the laptop (read-only role)
Streamlit Community Cloud: same adapters fetch live (no laptop DB), 30-minute cache; 15 adapters (the laptop DB adds nvd_recent = 16, see docs/ACCEPTANCE_REPORT.md)
```

## Run it
1. Python 3.12, PostgreSQL 17. `py -3.12 -m venv .venv` and `.venv\Scripts\pip install -r requirements.txt`.
2. `tests\setup_env.ps1` (creates role, D: tablespace, database; asks for the postgres password once).
3. `src\go.ps1` (schema, first ingestion, scheduled tasks). 4. `tests\run_acceptance.ps1` (Modules A + B).
5. `tests\run_module_d.ps1` (Power BI views, assets, engine task, PBIP). 6. `tests\run_module_c.ps1` (app tests + local app).
Cloud deploy: docs/DEPLOY_STREAMLIT.md. Power BI: docs/POWERBI.md.

## Honesty rules built in
Zero synthetic data (the stack is a labelled sample: real vendor names, hypothetical relationships). Unknown never becomes zero.
Money is always a scenario estimate with currency and dated rate (RBI/FBIL first). Missing incidents are not proof of availability.
Source anomalies (e.g. an incident posted after it was resolved) are quarantined, never shown as negative durations.

Docs: FORMULAS, HAND_CHECKS, KPI_DICTIONARY, DATA_DICTIONARY, BUSINESS_CASE, AS_IS_TO_BE, COMPETITOR_GAP, SOURCE_REGISTRY.
NVD notice: this product uses the NVD API but is not endorsed or certified by the NVD.

## Power BI report notes and limitations
- Seven DirectQuery pages over read-only `pbi_*` views, auto page refresh every minute; the status strip is driven by data age, not hardcoded.
- Power BI has no native dependency-graph or 3D visual: the Digital Twin page shows four state-coloured layer cards plus the configured dependency paths. The 3D twin and 2D network are in the Streamlit app.
- Client projects and mitigation options are configured hypotheticals (`config/`); decision figures are scenario estimates and are never executed.
- Ingestion needs the laptop awake with local PostgreSQL and Task Scheduler; gaps are shown, not interpolated.


## Power BI screenshots (Desktop, live data)
![Overview](docs/screenshots/powerbi_1_overview.png)
![Vendors](docs/screenshots/powerbi_2_vendors.png)
![Digital Twin](docs/screenshots/powerbi_3_digital_twin.png)
![Cyber Risk](docs/screenshots/powerbi_4_cyber_risk.png)
![Decisions](docs/screenshots/powerbi_5_decisions.png)
![SLA Recovery](docs/screenshots/powerbi_6_sla_recovery.png)
![Data Health](docs/screenshots/powerbi_7_data_health.png)

## Verification and limitations (final)
- 96 automated tests (decision engine vs an independent derivation, failure/duplicate/stale/recovery paths on a throwaway database, status-indicator rules, PBIP structure). Details: `docs/ACCEPTANCE_REPORT.md`.
- Architectural limits: ingestion runs on a laptop (Task Scheduler + local PostgreSQL), so freshness depends on it being awake; the cloud app uses 15 live sources, the laptop path 16; only Payments, Auth and CI/CD have mitigation models (Auth's only option is excluded as unsafe); client projects are hypothetical; Power BI cannot animate the LIVE indicator or draw a native 3D/dependency graph (Streamlit provides those).
- Decision figures are scenario estimates from assumptions in `config/assumptions.yaml`; nothing is executed automatically.
