# Independent check of the Power BI "Window (days)" slicer (7/30/90). Read-only role, no postgres password needed.
# Same rule as the report measure: incident start date (IST) >= today(IST) - N days, on pbi_fact_incident.
# Run:  powershell -ExecutionPolicy Bypass -File D:\sentinel\tests\verify_windows.ps1
$psql = 'C:\Program Files\PostgreSQL\17\bin\psql.exe'; $root = 'D:\sentinel'
$env:PGPASSWORD = (Get-Content "$root\report.cred" -Raw).Trim()
try {
  $sql = @"
SELECT 'ALL' AS vendor, w.n AS window_days,
       count(*) FILTER (WHERE f.start_date_key >= ((now() AT TIME ZONE 'Asia/Kolkata')::date - w.n)) AS incidents
FROM pbi_fact_incident f CROSS JOIN (VALUES (7),(30),(90)) w(n) GROUP BY w.n
UNION ALL
SELECT v.vendor_name, w.n, count(f.incident_id) FILTER (WHERE f.start_date_key >= ((now() AT TIME ZONE 'Asia/Kolkata')::date - w.n))
FROM pbi_dim_vendor v CROSS JOIN (VALUES (7),(30),(90)) w(n) LEFT JOIN pbi_fact_incident f USING (vendor_id)
GROUP BY v.vendor_name, w.n ORDER BY 1, 2;
"@
  & $psql -h localhost -U sentinel_report -d sentinel -tA -F '|' -c $sql | Tee-Object -FilePath "$root\docs\window_check_db.txt"
} finally { Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue }
