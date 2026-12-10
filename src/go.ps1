# ONE command: schema -> first full ingest -> register 15-min + watchdog tasks -> report. Logs in D:\sentinel\logs
$env:PYTHONDONTWRITEBYTECODE = '1'
$py = 'D:\sentinel\.venv\Scripts\python.exe'
Start-Transcript -Path D:\sentinel\logs\go_transcript.txt -Force | Out-Null
& $py D:\sentinel\src\ingest.py --init
if($LASTEXITCODE -ne 0){ Write-Host 'INIT FAILED'; Stop-Transcript | Out-Null; exit 1 }
$env:SENTINEL_STDOUT = '1'
& $py D:\sentinel\src\ingest.py
$code = $LASTEXITCODE; Write-Host "ingest exit code: $code"
Remove-Item Env:SENTINEL_STDOUT
if($code -ne 2){ & powershell -ExecutionPolicy Bypass -File D:\sentinel\src\register_tasks.ps1 } else { Write-Host 'ingest failed completely -> tasks NOT registered' }
Write-Host 'DONE. You can leave. Report: D:\sentinel\logs\module_a_report.json'
Stop-Transcript | Out-Null
