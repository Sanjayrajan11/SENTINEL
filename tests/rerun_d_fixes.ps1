# Re-runs ONLY the two Module D items that failed at 19:39 (no rebuild, no other tests). Log: logs\rerun_d_fixes.txt
$ErrorActionPreference = 'Continue'; $env:PYTHONDONTWRITEBYTECODE = '1'
$root = 'D:\sentinel'; $py = "$root\.venv\Scripts\python.exe"; Set-Location $root
Start-Transcript -Path "$root\logs\rerun_d_fixes.txt" -Force | Out-Null
& $py -m pytest -q -rA -p no:cacheprovider "$root\tests\test_pbip.py" --junitxml="$root\logs\pytest_pbip.xml"; $p = $LASTEXITCODE
& powershell -ExecutionPolicy Bypass -File "$root\tests\report_role_negative_test.ps1"; $b = $LASTEXITCODE
Write-Host "==== SUMMARY (0 = ok) ===="; Write-Host "pbip tests          $p"; Write-Host "B10 negative test   $b"
Stop-Transcript | Out-Null
