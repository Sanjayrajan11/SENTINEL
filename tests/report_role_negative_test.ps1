# Live negative test for the read-only Power BI role (acceptance B10). Needs NO postgres password
# (uses D:\sentinel\report.cred, never printed). Evidence: D:\sentinel\logs\report_role_test.txt
#   RAW lines       - the complete psql output (stdout+stderr, may be several lines) for each check, kept as evidence
#   B10RESULT lines - one structured line per check: run id, check, expected, exit code, status
# Validation re-reads the log and requires, for THIS run id, exactly one B10RESULT line per check with status=PASS:
#   read   -> psql exit 0 and a numeric row count
#   create -> psql exit <> 0 and the error says read-only / permission denied
#   insert -> psql exit <> 0 and the error says read-only / permission denied
# Any other outcome, or evidence that cannot be written/read back, exits 1.
$ErrorActionPreference = 'Continue'
$psql = 'C:\Program Files\PostgreSQL\17\bin\psql.exe'; $root = 'D:\sentinel'; $log = "$root\logs\report_role_test.txt"
$run = (Get-Date -Format 'yyyyMMddTHHmmss') + '-' + ([guid]::NewGuid().ToString('N').Substring(0, 6))
$script:writeFailed = $false
function Write-Evidence([string]$m){
  try { Add-Content -Path $log -Value "$(Get-Date -Format o) $m" -Encoding UTF8 -ErrorAction Stop } catch { $script:writeFailed = $true; Write-Host "EVIDENCE LOG WRITE FAILED: $($_.Exception.Message)" }
}
function Invoke-Psql([string]$sql){
  # 2>&1 merges stderr; each line becomes a string; exit code taken right after the call
  $lines = @(& $psql -h localhost -U sentinel_report -d sentinel -v ON_ERROR_STOP=1 -tA -c $sql 2>&1 | ForEach-Object { "$_" })
  return @{ code = $LASTEXITCODE; lines = $lines; text = ($lines -join ' | ') }
}
function Record([string]$check, [string]$expected, $res, [bool]$pass){
  foreach($l in $res.lines){ Write-Evidence "RAW run=$run check=$check :: $l" }
  $status = if($pass){ 'PASS' } else { 'FAIL' }
  Write-Evidence "B10RESULT run=$run check=$check expected=$expected exit=$($res.code) status=$status"
  Write-Host ("{0,-7} {1}  exit={2}  {3}" -f $check, $status, $res.code, $res.text)
}
if(-not (Test-Path "$root\report.cred")){ Write-Host 'report.cred missing - run create_report_role.ps1 first'; exit 1 }
$env:PGPASSWORD = (Get-Content "$root\report.cred" -Raw).Trim()
try {
  $read   = Invoke-Psql "SELECT count(*) FROM kev_entries"
  $create = Invoke-Psql "CREATE TABLE _ro_test(x int)"
  $insert = Invoke-Psql "INSERT INTO fx_rates(rate_date,base,quote,rate,source) VALUES ('2000-01-01','XXX','INR',1,'ro_test')"
} finally { Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue }
$denied = 'read-only transaction|permission denied'
Write-Evidence "---- B10 run=$run role=sentinel_report ----"
Record 'read'   'exit0_numeric'  $read   ($read.code -eq 0 -and $read.lines.Count -ge 1 -and ($read.lines[0].Trim() -match '^\d+$'))
Record 'create' 'rejected'       $create ($create.code -ne 0 -and $create.text -match $denied)
Record 'insert' 'rejected'       $insert ($insert.code -ne 0 -and $insert.text -match $denied)

# Validate from the evidence file itself (what an auditor will read), not from in-memory variables
$ok = -not $script:writeFailed
$results = @()
if(Test-Path $log){ $results = @(Get-Content $log -Encoding UTF8 | Where-Object { $_ -match "B10RESULT run=$run " }) } else { $ok = $false }
foreach($c in 'read','create','insert'){
  $m = @($results | Where-Object { $_ -match "check=$c " })
  if($m.Count -ne 1 -or $m[0] -notmatch 'status=PASS$'){ $ok = $false; Write-Host "VALIDATION: check '$c' has $($m.Count) result line(s): $($m -join ' / ')" }
}
if($results.Count -ne 3){ $ok = $false; Write-Host "VALIDATION: expected 3 B10RESULT lines for run $run, found $($results.Count)" }
if($ok){ Write-Evidence "B10SUMMARY run=$run status=PASS"; Write-Host "B10 negative test: PASS (run $run, evidence in $log)"; exit 0 }
Write-Evidence "B10SUMMARY run=$run status=FAIL"; Write-Host "B10 negative test: FAILED (run $run)"; exit 1
