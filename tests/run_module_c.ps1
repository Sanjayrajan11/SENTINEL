# SENTINEL Module C checks on the laptop (no password needed). Log: D:\sentinel\logs\module_c_transcript.txt
$ErrorActionPreference = 'Continue'; $env:PYTHONDONTWRITEBYTECODE = '1'
$root = 'D:\sentinel'; $py = "$root\.venv\Scripts\python.exe"; Set-Location $root
Start-Transcript -Path "$root\logs\module_c_transcript.txt" -Force | Out-Null
$res = [ordered]@{}
Write-Host '==== 1/4 app tests (AppTest, all 8 pages + behaviours) ===='
$env:SENTINEL_TEST_KEV = "$root\data\kev_test.json"
& $py -m pytest -q -rA -p no:cacheprovider "$root\tests\test_app.py" --junitxml="$root\logs\pytest_app.xml"; $res['app tests'] = $LASTEXITCODE
Write-Host '==== 2/4 SQL vs Python parity on PostgreSQL 17 (temporary schema, dropped after) ===='
$env:SENTINEL_TEST_SCHEMA = 'sentinel_test_b'
& $py -m pytest -q -rA -p no:cacheprovider "$root\tests\test_parity.py" --junitxml="$root\logs\pytest_parity.xml"; $res['parity PG17'] = $LASTEXITCODE
Remove-Item Env:SENTINEL_TEST_SCHEMA, Env:SENTINEL_TEST_KEV
Write-Host '==== 3/4 smoke: laptop DB vs live cloud path in the same window ===='
& $py "$root\tests\module_c_smoke.py" *> "$root\logs\module_c_smoke.txt"; $res['db vs live smoke'] = $LASTEXITCODE
Get-Content "$root\logs\module_c_smoke.txt" | Write-Host
Write-Host '==== SUMMARY (0 = ok) ===='
$res.GetEnumerator() | ForEach-Object { '{0,-20} {1}' -f $_.Key, $_.Value } | Write-Host
Stop-Transcript | Out-Null
Write-Host '==== 4/4 starting the app: a browser opens at http://localhost:8501 (Ctrl+C here to stop) ===='
& "$root\.venv\Scripts\streamlit.exe" run "$root\streamlit_app.py" --server.port 8501
