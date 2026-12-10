"""Expected values for Power BI acceptance ('measures match SQL'). Reads the same pbi_* views Power BI reads (read-only role)
and writes logs/powerbi_expected.json with a timestamp, so card values in Desktop can be compared in the same 15-minute window."""
import json, sys
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from dataset import _connect_readonly

conn, who = _connect_readonly()
out = {"read_at": datetime.now(timezone.utc).isoformat(), "role": who}
with conn:
    one = lambda sql: conn.execute(sql).fetchone()
    k = one("SELECT clients_impacted, clients_total, services_impacted, active_incidents, kev_matches, kev_added_30d, sources_ok, sources_total, last_ingest_at, last_engine_at FROM pbi_kpi")
    out["command_center"] = dict(zip(["Clients Impacted", "Clients Total", "Services Impacted", "Active Incidents", "KEV Matches", "KEV Added 30d",
                                      "Sources OK", "Sources Total", "Last Ingest", "Last Engine Run"], [str(x) for x in k]))
    out["cyber_risk"] = dict(zip(["KEV Rows", "KEV Past CISA Due", "KEV Due 14d", "KEV Known Ransomware"],
        one("SELECT count(*), count(*) FILTER (WHERE clock_status='OVERDUE'), count(*) FILTER (WHERE clock_status IN ('DUE_7D','DUE_14D')), count(*) FILTER (WHERE ransomware_use='Known') FROM pbi_fact_kev")))
    out["vendor_live"] = conn.execute("SELECT vendor_id, live_state, open_incidents FROM pbi_vendor_live ORDER BY 1").fetchall()
    out["mttr"] = [(v, str(a), str(b)) for v, a, b in conn.execute("SELECT vendor_id, mttr_median_hours, mttr_p90_hours FROM pbi_vendor_mttr ORDER BY 1").fetchall()]
    out["sla"] = [(a, b, c, str(d)) for a, b, c, d in conn.execute("SELECT sla_id, month, status, credit_inr FROM pbi_sla ORDER BY 1, 2").fetchall()]
    out["data_reliability"] = dict(zip(["Runs 24h", "Runs Not OK 24h", "Quarantined Timings"],
        one("SELECT (SELECT count(*) FROM pbi_ingest_runs WHERE started_at >= now() - interval '1 day'), (SELECT count(*) FROM pbi_ingest_runs WHERE started_at >= now() - interval '1 day' AND status <> 'ok'), (SELECT count(*) FROM pbi_fact_incident WHERE duration_basis LIKE 'UNKNOWN%')")))
    out["assets"] = one("SELECT count(*) FROM pbi_assets")[0]
    out["counterfactual_hand_check"] = {"defaults": "Hourly Exposure 250000, Affected Fraction 0.8, Outage Hours 3, service payments",
                                        "expected": {"Wait Cost INR": 600000, "fallback_gcp": 190000, "partial_queue": 302500, "Break-even fallback_gcp (h)": 0.72}}
(ROOT / "logs" / "powerbi_expected.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
print(json.dumps(out, indent=1, default=str))
