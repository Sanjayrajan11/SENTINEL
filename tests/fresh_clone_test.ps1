# Fresh-clone test: clones the public repo into a temp folder, installs requirements in a new venv, runs the offline test suite.
# Run:  powershell -ExecutionPolicy Bypass -File D:\sentinel\tests\fresh_clone_test.ps1
$ErrorActionPreference = "Stop"
$tmp = Join-Path $env:TEMP ("sentinel_clone_" + [guid]::NewGuid().ToString("N").Substring(0,8))
git clone --depth 1 https://github.com/Sanjayrajan11/SENTINEL.git $tmp
Set-Location $tmp
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install --quiet -r requirements.txt pytest
$files = (git ls-files).Count
Write-Host "tracked files: $files"
$bad = git ls-files | Select-String -Pattern '\.cred$|\.env$|pgdata|\.pbix$'
if ($bad) { Write-Host "FAIL private-looking files tracked: $bad"; exit 1 } else { Write-Host "PASS no credential/db files tracked" }
& .\.venv\Scripts\python.exe -m pytest -q tests/test_pbip.py tests/test_refresh_3d.py tests/test_scoring.py tests/test_graph.py tests/test_counterfactual.py tests/test_sla_money.py
Write-Host "Fresh clone location: $tmp (delete when done)"
