# SENTINEL: local PBIP tests -> secrets audit -> first commit -> push to https://github.com/Sanjayrajan11/SENTINEL
# Run from PowerShell:  powershell -ExecutionPolicy Bypass -File D:\sentinel\tests\publish_github.ps1
# Stops at the first failure. The only manual step is the GitHub sign-in window that git may open on push.
# Secrets are never printed: the cred-file check only reports how many staged files contain them (must be 0).
$ErrorActionPreference = 'Continue'   # git writes normal progress to stderr; every step checks exit codes itself
$root = 'D:\sentinel'; Set-Location $root
New-Item -ItemType Directory -Force "$root\logs" | Out-Null
Start-Transcript -Path "$root\logs\publish_transcript.txt" -Force | Out-Null
function Fail($m){ Write-Host "FAIL: $m" -ForegroundColor Red; Stop-Transcript | Out-Null; exit 1 }
function Step($m){ Write-Host "`n== $m" -ForegroundColor Cyan }

Step '1 PBIP static tests (laptop)'
& "$root\.venv\Scripts\python.exe" -m pytest -q tests\test_pbip.py --junitxml "$root\logs\pytest_pbip.xml"
if($LASTEXITCODE -ne 0){ Fail 'PBIP tests failed - nothing committed' }

Step '2 git repository'
if(-not (Get-Command git -ErrorAction SilentlyContinue)){ Fail 'git is not installed' }
if(-not (Test-Path "$root\.git")){ git init -b main | Out-Host }
if(-not (git config user.name)){  git config user.name  'Sanjay Rajan S' }
if(-not (git config user.email)){ git config user.email 'Sanjayrajan11@users.noreply.github.com' }
git add -A
if($LASTEXITCODE -ne 0){ Fail 'git add failed' }
$files = @(git diff --cached --name-only)
Write-Host "staged files: $($files.Count)"

Step '3 secrets and private-file audit (staged content only)'
$bad = $files | Where-Object { $_ -match '(\.cred$|(^|/)\.env$|\.env\.(?!example$)|^pgdata/|^logs/|^data/|^backups/|^\.venv/|^\.pipcache/|\.abf$|localSettings\.json$|__pycache__|\.pyc$|\.pytest|\.pbix$|\.dump$|secrets\.toml$|\.pem$|\.key$)' }
if($bad){ $bad | ForEach-Object { Write-Host "  blocked: $_" }; Fail 'private files staged' }
# '[_]' keeps this scanner line from matching its own text; the regex still matches the real prefix
$pat = 'ghp_[A-Za-z0-9]{20,}|github_pat[_]|gho_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|xox[bpa]-|AIza[0-9A-Za-z_-]{30}|-----BEGIN [A-Z ]*PRIVATE KEY'
$hits = @(git grep --cached -nIE $pat)
if($hits.Count){ $hits | ForEach-Object { Write-Host "  token-like: $($_.Split(':')[0..1] -join ':')" }; Fail 'token-like strings staged' }
foreach($c in 'sentinel.cred','report.cred'){
  if(Test-Path "$root\$c"){
    $tmp = [IO.Path]::GetTempFileName()
    try {
      (Get-Content "$root\$c" -Raw).Trim() | Set-Content -NoNewline -Encoding ascii $tmp
      $n = @(git grep --cached -lF -f $tmp).Count
    } finally { Remove-Item $tmp -Force }
    Write-Host "  staged files containing the $c password: $n"
    if($n -ne 0){ Fail "$c password found in staged files" }
  }
}
Write-Host 'AUDIT PASS'

Step '4 commit'
git rev-parse --verify -q HEAD *> $null; $hasHead = ($LASTEXITCODE -eq 0)
git diff --cached --quiet; $changed = ($LASTEXITCODE -ne 0)
if(-not $hasHead){ git commit -q -m 'SENTINEL v1: live ingestion, analytics engine, Streamlit app, Power BI PBIP, tests and docs' }
elseif($changed){ git commit -q -m 'SENTINEL: update' }
if($LASTEXITCODE -ne 0){ Fail 'commit failed' }
git log --oneline -1 | Out-Host

Step '5 push to GitHub (sign in if a window opens)'
$url = 'https://github.com/Sanjayrajan11/SENTINEL.git'
if(git remote | Select-String -Quiet '^origin$'){ git remote set-url origin $url } else { git remote add origin $url }
git fetch origin main
if($LASTEXITCODE -ne 0){ Fail 'git fetch failed' }
git rev-parse --verify -q origin/main *> $null
if($LASTEXITCODE -eq 0){
  $behind = [int](git rev-list --count 'HEAD..origin/main')
  Write-Host "remote commits not in local: $behind"
  if($behind -gt 0){
    Write-Host 'remote changes (names only):'; git diff --name-status HEAD origin/main | Out-Host
    git pull --rebase origin main
    if($LASTEXITCODE -ne 0){ git rebase --abort 2>$null; Fail 'pull --rebase failed - nothing pushed' }
    # re-audit after the merge: remote files must also be clean
    $files2 = @(git ls-files)
    $hits2 = @(git grep -nIE $pat)
    if($hits2.Count){ Fail 'token-like strings after merging remote changes' }
    Write-Host "post-merge audit PASS ($($files2.Count) tracked files)"
  }
}
git push -u origin main
if($LASTEXITCODE -ne 0){ Fail 'push failed (see message above)' }
$remote = (git ls-remote origin refs/heads/main) -split "`t" | Select-Object -First 1
$local = git rev-parse HEAD
Write-Host "local HEAD $local"; Write-Host "remote main $remote"
if($remote -ne $local){ Fail 'remote main does not match local HEAD' }
Write-Host "PUBLISH PASS: $(git ls-files | Measure-Object | Select-Object -ExpandProperty Count) files on origin/main" -ForegroundColor Green
Stop-Transcript | Out-Null
