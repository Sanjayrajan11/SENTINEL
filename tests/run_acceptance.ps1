# SENTINEL - ONE command: read-only Power BI role, wait for a natural scheduled run with sp_jira, Module A acceptance,
# Module B PostgreSQL integration and acceptance. Asks once for the postgres password (step 0), then runs unattended.
# Review before running. What it changes:
#   - installs pytest into D:\sentinel\.venv (nothing on C:)
#   - creates a TEMPORARY schema 'sentinel_test_b' inside the sentinel DB for DB tests and drops it afterwards
#   - applies sql\analytics.sql (new cfg_*/eng_* tables and v_* views only; Module A tables untouched)
#   - loads config\*.yaml into cfg_* tables and writes one engine snapshot into eng_* tables
# It does NOT touch Project 1, scheduled tasks, credentials or system settings. Full log: D:\sentinel\logs\acceptance_transcript.txt
$ErrorActionPreference = 'Continue'
$env:PYTHONDONTWRITEBYTECODE = '1'
$root = 'D:\sentinel'; $py = "$root\.venv\Scripts\python.exe"
Set-Location $root
Start-Transcript -Path "$root\logs\acceptance_transcript.txt" -Force | Out-Null
function Step($t){ Write-Host "`n==== $t ====" -ForegroundColor Cyan }
$res = [ordered]@{}

Step '0a create/verify read-only role sentinel_report for Power BI (asks postgres password once)'
& powershell -ExecutionPolicy Bypass -File "$root\tests\create_report_role.ps1"
$res['report role'] = $LASTEXITCODE

Step '0b wait for the next NATURAL scheduled ingestion after the sp_jira deployment (no run is triggered)'
& $py "$root\tests\wait_for_run.py" 2026-12-10T10:36:30
$res['scheduled run after sp_jira'] = $LASTEXITCODE

Step '1/7 install test tools into the project venv'
& $py -m pip install -q --disable-pip-version-check pytest
$res['pip pytest'] = $LASTEXITCODE

Step '2/7 unit tests (no database)'
& $py -m pytest -q -rA -p no:cacheprovider "$root\tests" --ignore="$root\tests\test_sql_db.py" --junitxml="$root\logs\pytest_unit.xml"
$res['unit tests'] = $LASTEXITCODE

Step '3/7 database tests in a temporary schema (real KEV catalogue + labelled fixtures)'
& $py -c "import sys,requests; sys.path.insert(0,r'$root\src'); import ingest; open(r'$root\data\kev_test.json','wb').write(requests.get(ingest.KEV_URL,timeout=60,headers=ingest.UA).content)"
$env:SENTINEL_TEST_SCHEMA = 'sentinel_test_b'; $env:SENTINEL_TEST_KEV = "$root\data\kev_test.json"
& $py -m pytest -q -rA -p no:cacheprovider "$root\tests\test_sql_db.py" --junitxml="$root\logs\pytest_db.xml"
$res['db tests (PG17)'] = $LASTEXITCODE
Remove-Item Env:SENTINEL_TEST_SCHEMA, Env:SENTINEL_TEST_KEV

Step '4/7 Module A acceptance (scheduled runs, duplicates, counts, health, traces)'
& $py "$root\tests\acceptance.py" --module A
$res['Module A acceptance'] = $LASTEXITCODE

Step '5/7 engine: validate + load config into PostgreSQL'
& $py "$root\src\engine.py" --validate; $res['config validate'] = $LASTEXITCODE
& $py "$root\src\engine.py" --load-config; $res['load-config'] = $LASTEXITCODE

Step '6/7 engine: compute live snapshot'
& $py "$root\src\engine.py" --run; $res['engine run'] = $LASTEXITCODE

Step '7/7 Module B acceptance'
& $py "$root\tests\acceptance.py" --module B
$res['Module B acceptance'] = $LASTEXITCODE

Write-Host "`n==== SUMMARY (0 = ok) ====" -ForegroundColor Cyan
$res.GetEnumerator() | ForEach-Object { '{0,-22} {1}' -f $_.Key, $_.Value } | Write-Host
Write-Host 'Evidence: logs\acceptance_A.json, logs\acceptance_B.json, logs\module_b_snapshot.json, logs\acceptance_transcript.txt'
Stop-Transcript | Out-Null
