# Owner checklist for 19:30 IST (laptop needed) - in this order

Each step is one command or a few clicks. Tell Claude "done" after each block; Claude reads the logs and records PASS / FAIL / BLOCKED.

## 1. Module B leftover - B10 live negative test + Module D build (no password, ~2 min)
    powershell -ExecutionPolicy Bypass -File D:\sentinel\tests\run_module_d.ps1
Applies analytics + Power BI views, loads SVG assets and assumptions, runs the engine, registers the 'SENTINEL Engine' task
(:03/:18/:33/:48), builds the PBIP, runs PBIP static tests, runs the read-only role negative test (B10), writes
logs\powerbi_expected.json.

## 2. Module C on the laptop (no password, ~3 min, leaves the app running)
    powershell -ExecutionPolicy Bypass -File D:\sentinel\tests\run_module_c.ps1
AppTest (8 pages), SQL-vs-Python parity on PostgreSQL 17, DB-vs-live smoke, then opens http://localhost:8501.
Look at Today, Blast Radius (try the sidebar what-if), Decision Engine, SLA Recovery. Ctrl+C to stop.

## 3. Power BI Desktop (about 5 minutes) - docs\POWERBI.md
Open D:\sentinel\powerbi\SENTINEL\SENTINEL.pbip -> credentials: Database, user sentinel_report, password from
D:\sentinel\report.cred -> turn on page refresh (1 min) on each page if needed -> tell Claude any error message.
Claude can then check the pages with you (computer use on Power BI Desktop) against logs\powerbi_expected.json.

## 4. Public link (owner accounts)
- Create GitHub repo `SENTINEL` (https://github.com/Sanjayrajan11/SENTINEL) and push D:\sentinel (the .gitignore keeps *.cred, logs, data, pgdata, .venv out).
  Claude gives the exact git commands when you are ready.
- Deploy on Streamlit Community Cloud (docs\DEPLOY_STREAMLIT.md), open on phone + second browser.

## 5. Keep the laptop awake
Charger on and Sleep = Never during the release window, or scheduled runs are missed (recorded honestly as gaps).
