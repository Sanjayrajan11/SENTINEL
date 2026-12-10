# Read-only environment probe. Writes D:\sentinel\logs\env_probe.txt
$o = New-Object System.Collections.Generic.List[string]
function A($s){ $o.Add($s); Write-Host $s }
A "run_at: $(Get-Date -Format o)"
A "isAdmin: $(([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator))"
foreach($c in 'py','python','git'){ $p=Get-Command $c -ErrorAction SilentlyContinue; A "$c : $(if($p){$p.Source}else{'NOT FOUND'})" }
try { A ("py -3.12: " + (& py -3.12 --version 2>&1)) } catch { A "py -3.12: not available" }
try { A ("py list: " + ((& py -0p 2>&1) -join ' | ')) } catch {}
$svc = Get-Service | Where-Object { $_.Name -like 'postgresql*' }
foreach($s in $svc){ A "service: $($s.Name) $($s.Status)" }
$psql = Get-ChildItem 'C:\Program Files\PostgreSQL' -Directory -ErrorAction SilentlyContinue
foreach($d in $psql){ A "pg dir: $($d.FullName)"; A ("  psql: " + (Test-Path "$($d.FullName)\bin\psql.exe")) }
$vol = Get-PSDrive -Name D -ErrorAction SilentlyContinue
if($vol){ A ("D: free GB: {0:N1}" -f ($vol.Free/1GB)) }
A ("D:\sentinel exists: " + (Test-Path 'D:\sentinel'))
A ("pip --version: " + (& py -m pip --version 2>&1))
$o | Set-Content D:\sentinel\logs\env_probe.txt -Encoding UTF8
