# SENTINEL one-time setup. Everything lands under D:\sentinel. Safe to re-run.
# Asks ONLY for the PostgreSQL 'postgres' superuser password (hidden prompt, kept in memory, never written to disk).
$ErrorActionPreference = 'Stop'
$root = 'D:\sentinel'
$log  = "$root\logs\setup_env.log"
function L($m){ $l = "$(Get-Date -Format o) $m"; Add-Content $log $l; Write-Host $m }

# 1) venv on D:
$env:PIP_CACHE_DIR = "$root\.pipcache"
if(-not (Test-Path "$root\.venv\Scripts\python.exe")){ L 'creating venv'; & py -3.12 -m venv "$root\.venv" } else { L 'venv exists' }
$py = "$root\.venv\Scripts\python.exe"
& $py -m pip install --disable-pip-version-check -q --upgrade pip
& $py -m pip install --disable-pip-version-check -q requests "psycopg[binary]" python-dateutil pyyaml pandas streamlit plotly
L ("packages: " + ((& $py -m pip list --format=freeze | Select-String -Pattern '^(requests|psycopg|streamlit|pandas|plotly|PyYAML)==') -join ', '))

# 2) PostgreSQL role + tablespace on D: + database
$psql = 'C:\Program Files\PostgreSQL\17\bin\psql.exe'
$svc  = Get-CimInstance Win32_Service -Filter "Name='postgresql-x64-17'"
$acct = $svc.StartName; L "pg service account: $acct"
$ts = "$root\pgdata"
New-Item -ItemType Directory -Force $ts | Out-Null
if(-not (Get-ChildItem $ts -Force | Select-Object -First 1)){ }
& icacls $ts /grant "${acct}:(OI)(CI)F" | Out-Null
L 'tablespace dir ACL granted'

function Q($sql,$db='postgres'){ $r = & $psql -h localhost -U postgres -d $db -v ON_ERROR_STOP=1 -tA -c $sql 2>&1; if($LASTEXITCODE -ne 0){ throw "psql failed: $r" }; return $r }
$ok = $false
for($i=1; $i -le 3 -and -not $ok; $i++){
  $sec = Read-Host "PostgreSQL superuser (postgres) password [attempt $i/3]" -AsSecureString
  $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
  $env:PGPASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
  [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
  & $psql -h localhost -U postgres -d postgres -tA -c 'SELECT 1' 2>&1 | Out-Null
  if($LASTEXITCODE -eq 0){ $ok = $true } else { L 'password rejected' }
}
if(-not $ok){ throw 'postgres password not accepted - nothing was created' }
L 'superuser login OK'
$credFile = "$root\sentinel.cred"
if(-not (Test-Path $credFile)){
  $chars = (48..57)+(65..90)+(97..122); $pw = -join (1..28 | ForEach-Object { [char]($chars | Get-Random) })
  Set-Content $credFile $pw -Encoding ASCII -NoNewline
  & icacls $credFile /inheritance:r /grant:r "${env:USERNAME}:(R,W)" | Out-Null
  L 'created sentinel.cred (owner-only)'
}
$pw = (Get-Content $credFile -Raw).Trim()
if((Q "SELECT 1 FROM pg_roles WHERE rolname='sentinel_app'") -ne '1'){ Q "CREATE ROLE sentinel_app LOGIN PASSWORD '$pw'" | Out-Null; L 'role created' } else { Q "ALTER ROLE sentinel_app PASSWORD '$pw'" | Out-Null; L 'role exists, password synced' }
if((Q "SELECT 1 FROM pg_tablespace WHERE spcname='sentinel_ts'") -ne '1'){ Q "CREATE TABLESPACE sentinel_ts OWNER sentinel_app LOCATION '$($ts -replace '\\','/')'" | Out-Null; L 'tablespace created on D:' } else { L 'tablespace exists' }
if((Q "SELECT 1 FROM pg_database WHERE datname='sentinel'") -ne '1'){ Q "CREATE DATABASE sentinel OWNER sentinel_app TABLESPACE sentinel_ts" | Out-Null; L 'database created' } else { L 'database exists' }
Remove-Item Env:PGPASSWORD
L ('tablespace location: ' + 'D:\sentinel\pgdata')
$env:PGPASSWORD = $pw
$v = & $psql -h localhost -U sentinel_app -d sentinel -tA -c "SELECT current_database()||' ts='||(SELECT spcname FROM pg_tablespace WHERE oid=dattablespace) FROM pg_database WHERE datname='sentinel'" 2>&1
if($LASTEXITCODE -ne 0){ throw "verify failed: $v" }
L "verify: $v" 
Remove-Item Env:PGPASSWORD
L 'SETUP DONE (verified)'
