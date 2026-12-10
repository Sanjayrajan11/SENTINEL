# Creates the READ-ONLY role 'sentinel_report' for Power BI DirectQuery (Module D). Safe to re-run.
# Asks once for the PostgreSQL superuser (postgres) password: hidden prompt, kept in memory only, never written to disk.
# Its own password is generated into D:\sentinel\report.cred (owner-only); Claude never reads it.
$ErrorActionPreference = 'Stop'
$psql = 'C:\Program Files\PostgreSQL\17\bin\psql.exe'; $root = 'D:\sentinel'
$cred = "$root\report.cred"
if(-not (Test-Path $cred)){
  $chars = (48..57)+(65..90)+(97..122); $pw = -join (1..28 | ForEach-Object { [char]($chars | Get-Random) })
  Set-Content $cred $pw -Encoding ASCII -NoNewline
  & icacls $cred /inheritance:r /grant:r "${env:USERNAME}:(R,W)" | Out-Null
}
$pw = (Get-Content $cred -Raw).Trim()
$ok = $false
for($i=1; $i -le 3 -and -not $ok; $i++){
  $sec = Read-Host "PostgreSQL superuser (postgres) password [attempt $i/3]" -AsSecureString
  $b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec); $env:PGPASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b); [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b)
  & $psql -h localhost -U postgres -d sentinel -tA -c 'SELECT 1' 2>&1 | Out-Null
  if($LASTEXITCODE -eq 0){ $ok = $true } else { Write-Host 'password rejected' }
}
if(-not $ok){ Remove-Item Env:PGPASSWORD; throw 'postgres password not accepted - role not created' }
$sql = @"
DO `$`$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='sentinel_report') THEN CREATE ROLE sentinel_report LOGIN PASSWORD '$pw';
  ELSE ALTER ROLE sentinel_report LOGIN PASSWORD '$pw'; END IF;
END `$`$;
ALTER ROLE sentinel_report SET default_transaction_read_only = on;
GRANT CONNECT ON DATABASE sentinel TO sentinel_report;
GRANT USAGE ON SCHEMA public TO sentinel_report;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO sentinel_report;
ALTER DEFAULT PRIVILEGES FOR ROLE sentinel_app IN SCHEMA public GRANT SELECT ON TABLES TO sentinel_report;
"@
& $psql -h localhost -U postgres -d sentinel -v ON_ERROR_STOP=1 -q -c $sql
$code = $LASTEXITCODE; Remove-Item Env:PGPASSWORD
if($code -ne 0){ throw 'role setup failed' }
$ErrorActionPreference = 'Continue'   # psql errors on stderr must not abort the negative test (PS 5.1)
$env:PGPASSWORD = $pw
$r1 = & $psql -h localhost -U sentinel_report -d sentinel -tA -c "SELECT count(*) FROM kev_entries" 2>&1
$r2 = (& $psql -h localhost -U sentinel_report -d sentinel -tA -c "CREATE TABLE _ro_test(x int)" 2>&1 | Out-String).Trim()
Remove-Item Env:PGPASSWORD
$log = "$root\logs\report_role_test.txt"
function Write-Evidence([string]$m){ $l = "$(Get-Date -Format o) $m"; Add-Content -Path $log -Value $l -Encoding UTF8; Write-Host $m }
Write-Evidence "read test (kev rows): $r1"
if("$r2" -match 'read-only|permission denied'){ Write-Evidence "write test: DENIED as expected (read-only role OK): $r2" } else { Write-Evidence "write test: UNEXPECTED: $r2"; exit 1 }
