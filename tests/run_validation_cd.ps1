# Remaining Module C + D validation on the laptop (no password). Log: D:\sentinel\logs\validation_cd_transcript.txt
# 1 re-apply views (pbi_vendor_live fix: open incident of unknown severity -> DEGRADED, never 'no reported issue')
# 2 Streamlit AppTest (8 pages)  3 SQL-vs-Python parity on PG17  4 DB-vs-live smoke  5 Power BI expected values  6 start the app
$ErrorActionPreference = 'Continue'; $env:PYTHONDONTWRITEBYTECODE = '1'
$root = 'D:\sentinel'; $py = "$root\.venv\Scripts\python.exe"; Set-Location $root
Start-Transcript -Path "$root\logs\validation_cd_transcript.txt" -Force | Out-Null
$res = [ordered]@{}
Write-Host '==== 1/6 re-apply analytics + Power BI views ===='
& $py "$root\src\engine.py" --load-config; $res['load-config'] = $LASTEXITCODE
Write-Host '==== 2/6 Streamlit AppTest ===='
$env:SENTINEL_TEST_KEV = "$root\data\kev_test.json"
& $py -m pytest -q -rA -p no:cacheprovider "$root\tests\test_app.py" --junitxml="$root\logs\pytest_app.xml"; $res['app tests'] = $LASTEXITCODE
Write-Host '==== 3/6 SQL vs Python parity on PostgreSQL 17 (temporary schema, dropped after) ===='
$env:SENTINEL_TEST_SCHEMA = 'sentinel_test_b'
& $py -m pytest -q -rA -p no:cacheprovider "$root\tests\test_parity.py" --junitxml="$root\logs\pytest_parity.xml"; $res['parity PG17'] = $LASTEXITCODE
Remove-Item Env:SENTINEL_TEST_SCHEMA, Env:SENTINEL_TEST_KEV
Write-Host '==== 4/6 DB vs live smoke (same window) ===='
& $py "$root\tests\module_c_smoke.py" *> "$root\logs\module_c_smoke.txt"; $res['db vs live smoke'] = $LASTEXITCODE
Get-Content "$root\logs\module_c_smoke.txt" | Write-Host
Write-Host '==== 5/6 Power BI expected values (read-only role) ===='
& $py "$root\tests\powerbi_expected.py" *> "$root\logs\powerbi_expected.txt"; $res['powerbi expected'] = $LASTEXITCODE
Write-Host '==== SUMMARY (0 = ok) ===='
$res.GetEnumerator() | ForEach-Object { '{0,-20} {1}' -f $_.Key, $_.Value } | Write-Host
Stop-Transcript | Out-Null
Write-Host '==== 6/6 starting the app at http://localhost:8501 (Ctrl+C to stop) ===='
& "$root\.venv\Scripts\streamlit.exe" run "$root\streamlit_app.py" --server.port 8501
