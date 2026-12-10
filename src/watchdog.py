"""Hourly watchdog: if no successful ingest run in 45 min, log it and run ingest once (lock prevents overlap)."""
import subprocess, sys, logging
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ingest
ingest.setup_logging(); log = ingest.log
try:
    with ingest.connect() as c, c.cursor() as cur:
        cur.execute("SELECT EXTRACT(EPOCH FROM (now()-max(finished_at)))/60 FROM ingest_runs WHERE status IN ('ok','partial')")
        age = cur.fetchone()[0]
except Exception as e:
    log.error("watchdog: DB check failed: %s", e); sys.exit(3)
if age is None or age > 45:
    log.warning("watchdog: last successful run %s min ago -> triggering ingest", None if age is None else round(age))
    sys.exit(ingest.main())
log.info("watchdog: healthy (last ok run %.0f min ago)", age)
