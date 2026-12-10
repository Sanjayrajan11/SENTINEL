# First verified run: init schema -> ingest all sources -> write report. Output also in D:\sentinel\logs\
$env:SENTINEL_STDOUT = '1'; $env:PYTHONDONTWRITEBYTECODE = '1'
$py = 'D:\sentinel\.venv\Scripts\python.exe'
& $py D:\sentinel\src\ingest.py --init;  if($LASTEXITCODE -ne 0){ Write-Host "INIT FAILED"; exit 1 }
& $py D:\sentinel\src\ingest.py;         Write-Host "ingest exit code: $LASTEXITCODE"
& $py D:\sentinel\src\ingest.py --report
Write-Host 'Report: D:\sentinel\logs\module_a_report.json'
