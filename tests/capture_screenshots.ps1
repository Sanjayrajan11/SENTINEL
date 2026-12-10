# Captures high-resolution screenshots of the LOCAL Streamlit app (live data via the read-only DB role) into docs\screenshots.
# Run:  powershell -ExecutionPolicy Bypass -File D:\sentinel\tests\capture_screenshots.ps1
$ErrorActionPreference = "Stop"
Set-Location "D:\sentinel"
$py = ".venv\Scripts\python.exe"
& $py -m pip install --quiet playwright
& $py -m playwright install chromium
$proc = Start-Process -FilePath $py -ArgumentList "-m","streamlit","run","streamlit_app.py","--server.port","8598","--server.headless","true" -PassThru -WindowStyle Hidden
try {
  Start-Sleep -Seconds 15
  $code = @'
from playwright.sync_api import sync_playwright
pages=["","blast-radius","vulnerabilities","vendor-trust","decision-engine","sla-recovery","playbook","data-health"]
with sync_playwright() as p:
    b=p.chromium.launch()
    for tag,(w,h) in {"desktop":(1920,1500),"mobile":(390,1000)}.items():
        pg=b.new_context(viewport={"width":w,"height":h}).new_page()
        for n in pages:
            pg.goto("http://localhost:8598/"+n, wait_until="networkidle"); pg.wait_for_timeout(9000)
            pg.screenshot(path=f"docs/screenshots/live_{tag}_{n or 'today'}.png")
    b.close()
'@
  $code | & $py -
  Write-Host "DONE: docs\screenshots\live_*.png"
} finally { Stop-Process -Id $proc.Id -Force }
