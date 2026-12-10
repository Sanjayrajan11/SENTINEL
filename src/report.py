"""Writes logs/module_a_report.json: counts, freshness, samples. Read-only."""
import json
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def build_report(connect):
    q = lambda cur, sql: (cur.execute(sql), cur.fetchall())[1]
    with connect() as conn, conn.cursor() as cur:
        rep = {"generated_at": datetime.now(timezone.utc).isoformat()}
        for t in ("kev_entries", "vulnerabilities", "epss_scores", "vendors", "vendor_components", "vendor_incidents", "fx_rates", "source_fetch_log", "ingest_runs"):
            rep.setdefault("counts", {})[t] = q(cur, f"SELECT count(*) FROM {t}")[0][0]
        rep["tablespace"] = q(cur, "SELECT (SELECT spcname FROM pg_tablespace WHERE oid=dattablespace) FROM pg_database WHERE datname=current_database()")[0][0]
        rep["source_health"] = [dict(zip(("source_id", "health", "minutes_since_success", "last_rows", "last_error"), r)) for r in q(cur, "SELECT source_id,health,minutes_since_success,last_rows,left(coalesce(last_error,''),160) FROM v_source_health ORDER BY source_id")]
        rep["last_runs"] = [dict(zip(("run_id", "started_at", "status", "ok", "failed"), map(str, r))) for r in q(cur, "SELECT run_id,started_at,status,sources_ok,sources_failed FROM ingest_runs ORDER BY run_id DESC LIMIT 5")]
        rep["last_fetch"] = [dict(zip(("source_id", "http", "seen", "new", "changed", "ms", "error", "note"), map(str, r))) for r in q(cur, "SELECT DISTINCT ON (source_id) source_id,http_status,rows_seen,rows_new,rows_changed,duration_ms,left(coalesce(error,''),160),left(coalesce(note,''),200) FROM source_fetch_log ORDER BY source_id, id DESC")]
        rep["kev_newest"] = [dict(zip(("cve", "vendor", "product", "added", "cvss", "epss"), map(str, r))) for r in q(cur, "SELECT cve_id,vendor_project,product,date_added,cvss_score,epss FROM v_kev_enriched ORDER BY date_added DESC, cve_id LIMIT 5")]
        rep["kev_cvss_coverage"] = q(cur, "SELECT count(*), count(cvss_score), count(epss) FROM v_kev_enriched")[0]
        rep["vendor_status"] = [dict(zip(("vendor", "indicator", "components", "open_incidents"), map(str, r))) for r in q(cur, "SELECT v.vendor_id, coalesce(s.indicator,'n/a'), (SELECT count(*) FROM vendor_components c WHERE c.vendor_id=v.vendor_id), (SELECT count(*) FROM vendor_incidents i WHERE i.vendor_id=v.vendor_id AND i.resolved_at IS NULL AND i.status<>'feed_event' AND i.last_seen_at > now()-interval '2 hours') FROM vendors v LEFT JOIN vendor_status s USING (vendor_id) ORDER BY 1")]
        rep["incidents_by_vendor"] = [dict(zip(("vendor", "n", "oldest", "newest"), map(str, r))) for r in q(cur, "SELECT vendor_id,count(*),min(started_at),max(started_at) FROM vendor_incidents GROUP BY 1 ORDER BY 1")]
        rep["fx"] = [dict(zip(("date", "rate", "source", "official"), map(str, r))) for r in q(cur, "SELECT rate_date,rate,source,is_official_rbi_fbil FROM fx_rates ORDER BY rate_date DESC LIMIT 3")]
    (ROOT / "logs" / "module_a_report.json").write_text(json.dumps(rep, indent=2, default=str), encoding="utf-8")
    print("report written"); return 0
