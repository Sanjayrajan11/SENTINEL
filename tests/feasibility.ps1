# SENTINEL source feasibility test. Writes D:\sentinel\logs\feasibility.json . No secrets, GET only.
$ErrorActionPreference = 'Continue'
$out = 'D:\sentinel\logs\feasibility.json'
$H = @{ 'User-Agent' = 'SENTINEL-feasibility/0.1' }
$tests = [ordered]@{
 kev_mirror   = 'https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json'
 kev_cisa     = 'https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json'
 nvd          = 'https://services.nvd.nist.gov/rest/json/cves/2.0?resultsPerPage=1'
 epss         = 'https://api.first.org/data/v1/epss?limit=1'
 github_sp    = 'https://www.githubstatus.com/api/v2/summary.json'
 cloudflare   = 'https://www.cloudflarestatus.com/api/v2/summary.json'
 atlassian    = 'https://status.atlassian.com/api/v2/summary.json'
 openai_sp    = 'https://status.openai.com/api/v2/summary.json'
 zoom_sp      = 'https://status.zoom.us/api/v2/summary.json'
 slack_sp     = 'https://slack-status.com/api/v2.0.0/current'
 aws_rss      = 'https://status.aws.amazon.com/rss/all.rss'
 azure_rss    = 'https://rssfeed.azure.status.microsoft/en-us/status/feed/'
 gcp_inc      = 'https://status.cloud.google.com/incidents.json'
 fx_frankfurt = 'https://api.frankfurter.dev/v1/latest?base=USD&symbols=INR'
 rbi_site     = 'https://www.rbi.org.in/'
 fbil_site    = 'https://www.fbil.org.in/'
}
$res = @()
foreach ($k in $tests.Keys) {
  $sw = [Diagnostics.Stopwatch]::StartNew()
  try {
    $r = Invoke-WebRequest -Uri $tests[$k] -Headers $H -UseBasicParsing -TimeoutSec 30
    $res += [pscustomobject]@{ name=$k; url=$tests[$k]; status=[int]$r.StatusCode; bytes=$r.RawContentLength; ms=$sw.ElapsedMilliseconds; type=$r.Headers['Content-Type']; head=($r.Content.Substring(0,[Math]::Min(160,$r.Content.Length)) -replace '\s+',' '); error=$null }
  } catch {
    $c = $null; if ($_.Exception.Response) { $c = [int]$_.Exception.Response.StatusCode }
    $res += [pscustomobject]@{ name=$k; url=$tests[$k]; status=$c; bytes=0; ms=$sw.ElapsedMilliseconds; type=$null; head=$null; error=$_.Exception.Message }
  }
  "{0,-13} {1}" -f $k, ($res[-1].status) | Write-Host
}
[pscustomobject]@{ run_at=(Get-Date).ToString('o'); results=$res } | ConvertTo-Json -Depth 4 | Set-Content -Path $out -Encoding UTF8
Write-Host "Saved $out"
