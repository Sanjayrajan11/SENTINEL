# SENTINEL Module D preparation on the laptop (no password). Log: D:\sentinel\logs\module_d_transcript.txt
$ErrorActionPreference = 'Continue'; $env:PYTHONDONTWRITEBYTECODE = '1'
$root = 'D:\sentinel'; $py = "$root\.venv\Scripts\python.exe"; Set-Location $root
Start-Transcript -Path "$root\logs\module_d_transcript.txt" -Force | Out-Null
$res = [ordered]@{}
Write-Host '==== 1/6 apply analytics + Power BI views, load config, options and SVG assets ===='
& $py "$root\src\engine.py" --load-config; $res['load-config + assets'] = $LASTEXITCODE
Write-Host '==== 2/6 engine snapshot now ===='
& $py "$root\src\engine.py" --run *> "$root\logs\engine_run.txt"; $res['engine run'] = $LASTEXITCODE
Write-Host '==== 3/6 register SENTINEL Engine task (15 min, :03/:18/:33/:48) ===='
& powershell -ExecutionPolicy Bypass -File "$root\src\register_engine_task.ps1"; $res['engine task'] = $LASTEXITCODE
Write-Host '==== 4/6 build the Power BI project (PBIP) ===='
& $py "$root\powerbi\build_pbip.py"; $res['build pbip'] = $LASTEXITCODE
Write-Host '==== 5/6 static PBIP validation + live negative test for the read-only role (B10) ===='
& $py -m pytest -q -rA -p no:cacheprovider "$root\tests\test_pbip.py" --junitxml="$root\logs\pytest_pbip.xml"; $res['pbip tests'] = $LASTEXITCODE
& powershell -ExecutionPolicy Bypass -File "$root\tests\report_role_negative_test.ps1"; $res['B10 negative test'] = $LASTEXITCODE
Write-Host '==== 6/6 expected values for Power BI (same views, read-only role) ===='
& $py "$root\tests\powerbi_expected.py" *> "$root\logs\powerbi_expected.txt"; $res['expected values'] = $LASTEXITCODE
Write-Host '==== SUMMARY (0 = ok) ===='
$res.GetEnumerator() | ForEach-Object { '{0,-24} {1}' -f $_.Key, $_.Value } | Write-Host
Stop-Transcript | Out-Null
Write-Host 'Next: open D:\sentinel\powerbi\SENTINEL\SENTINEL.pbip (see docs\POWERBI.md)'
