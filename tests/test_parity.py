"""Parity: Python twins (Streamlit Cloud path) must equal the SQL views (laptop / Power BI path) on the same rows.
Needs a throwaway DB (SENTINEL_TEST_DSN). Rows are TEST FIXTURES."""
import json, os, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import pytest

DSN = os.environ.get("SENTINEL_TEST_DSN")
SCHEMA = os.environ.get("SENTINEL_TEST_SCHEMA")     # laptop: throwaway schema inside the sentinel DB
pytestmark = pytest.mark.skipif(not (DSN or SCHEMA), reason="no throwaway test database/schema configured")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def test_python_twins_match_sql_views():
    import psycopg, ingest, yaml
    from sentinel_engine import pyanalytics as pa
    if DSN:
        c = psycopg.connect(DSN); assert c.execute("select current_database()").fetchone()[0] != "sentinel"; sch = "parity"
    else:
        c = ingest.connect(); sch = SCHEMA + "_parity"; assert sch.startswith("sentinel_test") and sch.isidentifier()
    c.execute(f"DROP SCHEMA IF EXISTS {sch} CASCADE"); c.execute(f"CREATE SCHEMA {sch}"); c.execute(f"SET search_path TO {sch}")
    assert c.execute("select current_schema()").fetchone()[0] == sch
    c.execute((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8"))
    with c.cursor() as cur: ingest.register(cur)
    c.execute((ROOT / "sql" / "analytics.sql").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc).replace(microsecond=0)
    H = lambda h: timedelta(hours=h)
    rows = [("pv", "a", "minor", "resolved", now - H(100), now - H(98), {"started_at": "x"}),
            ("pv", "b", "major", "resolved", now - H(80), now - H(79.5), {"started_at": "x"}),
            ("pv", "c", "critical", "resolved", now - H(50), now - H(40), {}),                      # publication-time start
            ("pv", "d", "minor", "resolved", now - H(30), now - H(30.5), {}),                        # retroactive -> quarantined
            ("pv", "e", "maintenance", "completed", now - H(20), now - H(19), {"started_at": "x"}),
            ("pv", "f", "major", "investigating", now - H(2), None, {"started_at": "x"}),
            ("qv", "g", "minor", "resolved", now - H(400), now - H(396), {"begin": "x"}),
            ("qv", "h", "Service disruption", "feed_event", now - H(1), None, None),
            ("sv", "s1", "incident", "active", now - H(1), None, {"date_created": "x"})]       # Slack-style: severity not given
    with c.cursor() as cur:
        for v in ("pv", "qv", "sv"):
            cur.execute("INSERT INTO vendors VALUES (%s,%s,'test','fixture',null)", (v, v))
        for v, i, imp, st, s, e, raw in rows:
            cur.execute("INSERT INTO vendor_incidents(vendor_id,incident_id,title,status,impact,started_at,resolved_at,raw,row_hash) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'x')",
                        (v, i, f"t{i}", st, imp, s, e, None if raw is None else json.dumps(raw)))
    sql_f = {r[0]: r[1:] for r in c.execute("SELECT incident_id, round(duration_hours::numeric,4), duration_basis, start_basis, is_open FROM v_incident_facts").fetchall()}
    py = pa.incident_facts([{"vendor_id": v, "incident_id": i, "title": f"t{i}", "impact": imp, "status": st, "started_at": s, "resolved_at": e, "raw": raw}
                            for v, i, imp, st, s, e, raw in rows], now)
    for r in py.itertuples():
        d = None if r.duration_hours is None or r.duration_hours != r.duration_hours else round(r.duration_hours, 4)
        sd = sql_f[r.incident_id]
        if not r.is_open:              # open incidents: both measure to their own 'now'
            assert (None if sd[0] is None else float(sd[0])) == d, r.incident_id
        assert (sd[1], sd[2], sd[3]) == (r.duration_basis, r.start_basis, r.is_open), r.incident_id
    sql_m = {r[0]: tuple(float(x) if x is not None else None for x in r[1:]) for r in
             c.execute("SELECT vendor_id, resolved_incidents, mttr_mean_hours, mttr_median_hours, mttr_p90_hours, durations_from_publication_time FROM v_vendor_mttr").fetchall()}
    pm = pa.vendor_mttr(py)
    for r in pm.itertuples():
        assert sql_m[r.vendor_id] == (r.resolved_incidents, float(r.mttr_mean_hours), float(r.mttr_median_hours), float(r.mttr_p90_hours),
                                      r.durations_from_publication_time), r.vendor_id
    # live vendor state: SQL view pbi_vendor_live (Power BI) == pyanalytics.vendor_live_state (Streamlit)
    c.execute((ROOT / "sql" / "powerbi.sql").read_text(encoding="utf-8"))
    for v in ("pv", "qv", "sv"):
        c.execute("INSERT INTO sources(source_id,name,kind,url,last_success_at,last_status) VALUES (%s,'t','statuspage','u',now(),'ok')", ("sp_" + v,))
    c.execute("INSERT INTO vendor_components(vendor_id,component_id,name,status) VALUES ('qv','c1','x','degraded_performance')")
    comps = [{"vendor_id": "qv", "name": "x", "status": "degraded_performance"}]
    sql_live = dict(c.execute("SELECT vendor_id, live_state FROM pbi_vendor_live WHERE vendor_id IN ('pv','qv','sv')").fetchall())
    assert sql_live == {v: pa.vendor_live_state(v, comps, py, True) for v in ("pv", "qv", "sv")} == {"pv": "CRITICAL", "qv": "DEGRADED", "sv": "DEGRADED"}
    sql_mix = {(r[0], r[1]): (r[2], float(r[3])) for r in c.execute("SELECT vendor_id, impact, incidents, pct_of_vendor FROM v_vendor_severity_mix").fetchall()}
    for r in pa.severity_mix(py).itertuples():
        assert sql_mix[(r.vendor_id, r.impact)] == (r.incidents, float(r.pct_of_vendor))
    # KEV matches on the real catalogue when available
    if os.environ.get("SENTINEL_TEST_KEV"):
        kev = ingest.parse_kev(json.load(open(os.environ["SENTINEL_TEST_KEV"], encoding="utf-8")))
        with c.cursor() as cur: ingest.upsert(cur, "kev_entries", kev, ["cve_id"])
        stack = yaml.safe_load((ROOT / "config" / "stack.yaml").read_text(encoding="utf-8"))
        for s in stack["software"]:
            c.execute("INSERT INTO cfg_software VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", (s["service"], s["vendor"], s["product"]))
        for n in stack["nodes"]:
            c.execute("INSERT INTO cfg_nodes(node_id,name,node_type,mode,criticality) VALUES (%s,%s,%s,%s,%s)", (n["id"], n["name"], n.get("type", "node"), n["mode"], n.get("criticality")))
        sql_k = set(c.execute("SELECT service_id, cve_id, days_left, clock_status FROM v_kev_stack_matches").fetchall())
        today = c.execute("SELECT (now() AT TIME ZONE 'Asia/Kolkata')::date").fetchone()[0]
        pk = pa.kev_stack_matches(kev, stack["software"], {n["id"]: n for n in stack["nodes"]}, {}, {}, today)
        assert sql_k == {(r.service_id, r.cve_id, r.days_left, r.clock_status) for r in pk.itertuples()}
        sw = c.execute("SELECT week, added, rolling_4w, running_total FROM v_kev_weekly ORDER BY week").fetchall()
        pw = pa.kev_weekly(kev)
        assert [(a, int(b), int(cc), int(d)) for a, b, cc, d in sw] == [(r.week, r.added, r.rolling_4w, r.running_total) for r in pw.itertuples()]
    c.rollback()
    if not DSN:
        c.execute(f"DROP SCHEMA IF EXISTS {sch} CASCADE"); c.commit()
    c.close()
