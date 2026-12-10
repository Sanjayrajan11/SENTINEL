"""Wait (read-only) until a NATURAL scheduled ingestion run that started after a given UTC time has finished. Never triggers a run."""
import sys, time
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import ingest
after = datetime.fromisoformat(sys.argv[1]).replace(tzinfo=timezone.utc)
deadline = time.time() + 25 * 60
while time.time() < deadline:
    with ingest.connect() as c:
        r = c.execute("SELECT run_id, started_at, finished_at, status, sources_ok, sources_failed FROM ingest_runs "
                      "WHERE started_at > %s AND finished_at IS NOT NULL ORDER BY run_id LIMIT 1", (after,)).fetchone()
    if r:
        print(f"run {r[0]} started {r[1]} finished {r[2]} status={r[3]} ok={r[4]} failed={r[5]}"); sys.exit(0)
    print(f"{datetime.now():%H:%M:%S} waiting for the next scheduled run (no run is triggered)..."); time.sleep(30)
print("TIMEOUT: no scheduled run finished within 25 minutes"); sys.exit(1)
