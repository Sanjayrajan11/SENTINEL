"""Database tests for analytics.sql + engine DB path. Run only when SENTINEL_TEST_DSN points at a THROWAWAY test database
(never the production 'sentinel' DB). KEV rows: real CISA catalogue file if SENTINEL_TEST_KEV is set.
Incident rows below are TEST FIXTURES (vendor 'fixture_*' ids), deleted at the end."""
import json, os, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest

DSN = os.environ.get("SENTINEL_TEST_DSN")              # throwaway database (CI / sandbox)
SCHEMA = os.environ.get("SENTINEL_TEST_SCHEMA")        # or: throwaway schema inside the sentinel DB (laptop)
pytestmark = pytest.mark.skipif(not (DSN or SCHEMA), reason="no throwaway test database/schema configured")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture(scope="module")
def conn():
    import psycopg, ingest
    if DSN:
        c = psycopg.connect(DSN, autocommit=False)
        assert c.execute("select current_database()").fetchone()[0] != "sentinel"
    else:
        assert SCHEMA.startswith("sentinel_test") and SCHEMA.isidentifier()
        c = ingest.connect()
        c.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"); c.execute(f"CREATE SCHEMA {SCHEMA}")
        c.execute(f"SET search_path TO {SCHEMA}"); c.commit()
        assert c.execute("select current_schema()").fetchone()[0] == SCHEMA   # never the production 'public' schema
    c.execute((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8")); c.commit()
    with c.cursor() as cur: ingest.register(cur)
    c.commit()
    kev = os.environ.get("SENTINEL_TEST_KEV")
    if kev:
        rows = ingest.parse_kev(json.load(open(kev, encoding="utf-8")))
        with c.cursor() as cur: ingest.upsert(cur, "kev_entries", rows, ["cve_id"])
        c.commit()
    now = datetime.now(timezone.utc)
    fx = [("fixture_a", "f1", "Fixture outage 1", "major", "resolved", now - timedelta(days=3, hours=4), now - timedelta(days=3, hours=2)),
          ("fixture_a", "f2", "Fixture outage 2", "minor", "resolved", now - timedelta(days=2, hours=6), now - timedelta(days=2, hours=5)),
          ("fixture_a", "f3", "Fixture outage 3", "critical", "resolved", now - timedelta(days=1, hours=8), now - timedelta(days=1, hours=2)),
          ("fixture_a", "f4", "Fixture open incident", "major", "investigating", now - timedelta(hours=3), None),
          ("fixture_a", "f5", "Fixture maintenance", "maintenance", "completed", now - timedelta(hours=30), now - timedelta(hours=29)),
          ("fixture_b", "e1", "Service disruption: fixture", "Service disruption", "feed_event", now - timedelta(hours=1), None)]
    iso = lambda d: None if d is None else d.isoformat()
    with c.cursor() as cur:
        for v in ("fixture_a", "fixture_b", "fixture_c"):
            cur.execute("INSERT INTO vendors VALUES (%s,%s,'test','fixture',null) ON CONFLICT DO NOTHING", (v, v))
        for v, i, t, imp, st, s, e in fx:
            raw = None if st == "feed_event" else json.dumps({"id": i, "started_at": iso(s), "created_at": iso(s), "resolved_at": iso(e)})
            cur.execute("""INSERT INTO vendor_incidents(vendor_id,incident_id,title,status,impact,started_at,resolved_at,raw,row_hash)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'x') ON CONFLICT DO NOTHING""", (v, i, t, st, imp, s, e, raw))
        # fixture_c: a feed WITHOUT started_at (like the OpenAI feed). r1 was posted 43 min AFTER it was resolved (retroactive);
        # r2 is normal. Ingest stores created_at as started_at for both.
        pub, res = now - timedelta(days=1), now - timedelta(days=1, minutes=43)
        cur.execute("""INSERT INTO vendor_incidents(vendor_id,incident_id,title,status,impact,started_at,resolved_at,raw,row_hash)
                       VALUES ('fixture_c','r1','Retroactive post','resolved','minor',%s,%s,%s,'x')""",
                    (pub, res, json.dumps({"id": "r1", "created_at": iso(pub), "resolved_at": iso(res)})))
        cur.execute("""INSERT INTO vendor_incidents(vendor_id,incident_id,title,status,impact,started_at,resolved_at,raw,row_hash)
                       VALUES ('fixture_c','r2','Normal post','resolved','minor',%s,%s,%s,'x')""",
                    (pub, pub + timedelta(hours=2), json.dumps({"id": "r2", "created_at": iso(pub), "resolved_at": iso(pub + timedelta(hours=2))})))
    c.commit()
    c.execute((ROOT / "sql" / "analytics.sql").read_text(encoding="utf-8")); c.commit()
    c.execute((ROOT / "sql" / "analytics.sql").read_text(encoding="utf-8")); c.commit()   # idempotent
    yield c
    c.rollback()
    with c.cursor() as cur:
        cur.execute("DELETE FROM vendor_incidents WHERE vendor_id LIKE 'fixture_%'")
        cur.execute("DELETE FROM vendors WHERE vendor_id LIKE 'fixture_%'")
    c.commit()
    assert True
    if SCHEMA:
        c.execute("SET search_path TO public"); c.execute(f"DROP SCHEMA {SCHEMA} CASCADE"); c.commit()
    c.close()


def q(c, sql, p=()):
    return (c.execute(sql, p) if p else c.execute(sql)).fetchall()


def test_incident_durations_open_uses_now_feed_has_none(conn):
    r = dict((i, (float(d) if d is not None else None, b)) for i, d, b in
             q(conn, "SELECT incident_id, duration_hours, duration_basis FROM v_incident_facts WHERE vendor_id LIKE 'fixture_%'"))
    assert r["f1"][0] == pytest.approx(2.0) and r["f3"][0] == pytest.approx(6.0)
    assert r["f4"][0] == pytest.approx(3.0, abs=0.05) and r["f4"][1].startswith("open")
    assert r["e1"] == (None, "no duration (feed event)")


def test_retroactive_post_is_quarantined_never_negative(conn):
    assert q(conn, "SELECT count(*) FROM v_incident_facts WHERE duration_hours < 0")[0][0] == 0
    r = dict((i, (d, b, sb)) for i, d, b, sb in q(conn, "SELECT incident_id, duration_hours, duration_basis, start_basis FROM v_incident_facts WHERE vendor_id='fixture_c'"))
    assert r["r1"][0] is None and r["r1"][1].startswith("UNKNOWN: source resolution time precedes")
    assert r["r1"][2].startswith("publication time") and float(r["r2"][0]) == pytest.approx(2.0)
    assert r["r2"][2].startswith("publication time")
    assert q(conn, "SELECT incident_id FROM v_incident_quality WHERE vendor_id='fixture_c'") == [("r1",)]
    n, pub = q(conn, "SELECT resolved_incidents, durations_from_publication_time FROM v_vendor_mttr WHERE vendor_id='fixture_c'")[0]
    assert n == 1 and pub == 1                      # quarantined r1 excluded; r2 counted and flagged as publication-based
    sb = dict(q(conn, "SELECT incident_id, start_basis FROM v_incident_facts WHERE vendor_id='fixture_a' AND incident_id='f1'"))
    assert sb["f1"] == "source start (started_at)"


def test_mttr_excludes_open_maintenance_and_feed(conn):
    n, mean, med, p90 = q(conn, "SELECT resolved_incidents, mttr_mean_hours, mttr_median_hours, mttr_p90_hours FROM v_vendor_mttr WHERE vendor_id='fixture_a'")[0]
    assert n == 3 and float(mean) == 3.0 and float(med) == 2.0 and float(p90) == pytest.approx(5.2)   # durations 2, 1, 6


def test_rolling_counts_window_function(conn):
    rows = q(conn, "SELECT day, incidents, rolling_7d, rolling_30d FROM v_vendor_incident_daily WHERE vendor_id='fixture_a' ORDER BY day")
    assert sum(r[1] for r in rows) == 4                    # 4 unplanned incidents, maintenance excluded
    assert rows[-1][2] == 4 and rows[-1][3] == 4
    assert all(r[2] <= r[3] for r in rows)


def test_severity_mix_shares_sum_to_100(conn):
    tot = q(conn, "SELECT sum(pct_of_vendor) FROM v_vendor_severity_mix WHERE vendor_id='fixture_a'")[0][0]
    assert float(tot) == pytest.approx(100.0, abs=0.2)


def test_vendor_trust_states_history_and_uptime_unknown(conn):
    r = q(conn, "SELECT incidents_total, open_now, history_quality, uptime_pct, uptime_status FROM v_vendor_trust WHERE vendor_id='fixture_a'")[0]
    assert r[0] == 4 and r[1] == 1 and r[3] is None and r[4].startswith("UNKNOWN")
    assert r[2].startswith("UNKNOWN") or r[2].startswith("LIMITED")   # fixture vendor has no healthy source -> never 'ADEQUATE'


def test_gaps_lag(conn):
    g = q(conn, "SELECT incident_id, round(hours_since_previous::numeric,1) FROM v_vendor_gaps WHERE vendor_id='fixture_a' ORDER BY started_at")
    assert g[0][1] is None and float(g[1][1]) == pytest.approx(22.0, abs=0.1)


def test_engine_load_config_and_kev_matches(conn):
    from sentinel_engine import config as cfgmod, data
    cfg = cfgmod.load(ROOT / "config"); g, errs = cfgmod.validate(cfg); assert not errs
    data.load_config_tables(conn, cfg, g, (ROOT / "sql" / "analytics.sql").read_text(encoding="utf-8"))
    data.load_config_tables(conn, cfg, g, (ROOT / "sql" / "analytics.sql").read_text(encoding="utf-8"))   # reload: replaces, no duplicates
    assert q(conn, "SELECT count(*) FROM cfg_nodes")[0][0] == len(g.nodes)
    assert q(conn, "SELECT count(*), count(DISTINCT (parent_id, child_id)) FROM cfg_edges")[0][0] == sum(len(n.deps) for n in g.nodes.values())
    if os.environ.get("SENTINEL_TEST_KEV"):
        m = q(conn, "SELECT count(*), count(DISTINCT (service_id, cve_id)) FROM v_kev_stack_matches")[0]
        assert m[0] > 0 and m[0] == m[1]                  # matches exist, no duplicate rows
        # cross-check one match against the raw table by hand-written SQL
        svc, cve = q(conn, "SELECT service_id, cve_id FROM v_kev_stack_matches ORDER BY cve_id LIMIT 1")[0]
        assert q(conn, "SELECT count(*) FROM kev_entries k JOIN cfg_software s ON lower(k.vendor_project)=lower(s.vendor) AND k.product ILIKE '%%'||s.product||'%%' WHERE k.cve_id=%s AND s.service_id=%s", (cve, svc))[0][0] == 1


def test_engine_run_writes_consistent_snapshot(conn):
    import engine
    from sentinel_engine import config as cfgmod, data
    cfg = cfgmod.load(ROOT / "config")
    obs = data.read_observed(conn)
    snap = engine.compute(cfg, obs, datetime.now(timezone.utc))
    rid = data.write_snapshot(conn, snap)
    assert q(conn, "SELECT count(*) FROM eng_node_state WHERE eng_run_id=%s", (rid,))[0][0] == len(snap["nodes"])
    assert q(conn, "SELECT eng_run_id FROM v_eng_latest")[0][0] == rid
    kev_scored = q(conn, "SELECT count(*) FROM eng_impact_scores WHERE eng_run_id=%s AND item_type='kev'", (rid,))[0][0]
    assert kev_scored == q(conn, "SELECT count(DISTINCT (cve_id, service_id)) FROM v_kev_stack_matches")[0][0]
    # no source is fresh in the test DB -> every observed component must be UNKNOWN, never HEALTHY
    states = dict(q(conn, "SELECT node_id, state FROM eng_node_state WHERE eng_run_id=%s AND node_type='component'", (rid,)))
    assert set(states.values()) == {"UNKNOWN"}
