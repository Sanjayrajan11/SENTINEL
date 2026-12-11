"""Final edge-case acceptance tests (11 Dec 2026).
Part A (no DB): decision engine vs an INDEPENDENT re-derivation over a grid of exposure / fraction / duration combinations,
using the real options in config/assumptions.yaml; zero / missing / unsafe / unconfigured cases; LIVE/STALE/DEGRADED/OFFLINE rules.
Part B (throwaway DB only, never production): duplicate records, failed source, stale source, recovery, empty vendor.
Fixtures use ids prefixed 'edge_' and are deleted afterwards."""
import itertools, os, sys
from pathlib import Path
import pytest, yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT))
from sentinel_engine import counterfactual as cf

USD_INR = 92.5
CFG = yaml.safe_load((ROOT / "config" / "assumptions.yaml").read_text(encoding="utf-8"))
SERVICES = ["ai_assist", "auth", "cicd", "delivery_tracking", "payments", "team_collaboration"]


def real_options(svc):
    out = []
    for o in (CFG.get("options") or {}).get(svc, []):
        sc = o["switching_cost"]
        inr = sc["amount"] * (USD_INR if sc["currency"] == "USD" else 1)
        out.append(dict(o, switching_cost_inr=inr))
    return out


def independent_cost(o, R, H):
    """Different derivation: integrate exposure over time. Full rate until active, residual rate afterwards."""
    a, res, sw = o["activation_hours"], o["residual_fraction"], o["switching_cost_inr"]
    full_time = min(a, H)
    resid_time = max(H - a, 0)
    return sw + R * full_time * 1.0 + R * res * resid_time


RATES = [0, 1, 18500, 250000, 12_500_000]
FRACS = [0.1, 0.5, 1.0]
HOURS = [0, 0.1, 0.5, 1, 3, 24, 720]


@pytest.mark.parametrize("svc", SERVICES)
def test_decision_grid_matches_independent_calculation(svc):
    opts = real_options(svc)
    n = 0
    for base, frac, H in itertools.product(RATES, FRACS, HOURS):
        R = base * frac
        ranked, excluded = cf.rank(opts, R, H)
        wait = next(r for r in ranked if r["id"] == "wait")
        assert wait["est_total_cost_inr"] == pytest.approx(R * H, abs=0.01)
        for r in ranked:
            if r["id"] == "wait":
                continue
            o = next(x for x in opts if x["id"] == r["id"])
            assert r["est_total_cost_inr"] == pytest.approx(independent_cost(o, R, H), abs=0.01)
            if R > 0 and o["residual_fraction"] < 1:
                be = o["activation_hours"] + o["switching_cost_inr"] / (R * (1 - o["residual_fraction"]))
                assert r["break_even_hours"] == pytest.approx(be, abs=1e-3)
                if H > be + 1e-6:      # beyond break-even the option must be cheaper than waiting
                    assert r["est_total_cost_inr"] < wait["est_total_cost_inr"]
                elif H < be - 1e-6:
                    assert r["est_total_cost_inr"] > wait["est_total_cost_inr"] - 1e-6
        costs = [r["est_total_cost_inr"] for r in ranked]
        assert costs == sorted(costs)                                   # ranking is by ascending cost
        assert [r["rank"] for r in ranked] == list(range(1, len(ranked) + 1))
        # unsafe / infeasible options never appear in the ranking and always carry a reason
        for o in opts:
            if not o["safety_ok"] or not o["feasible"]:
                assert all(r["id"] != o["id"] for r in ranked)
                assert any(e["id"] == o["id"] and e["reason"] for e in excluded)
        n += 1
    assert n == len(RATES) * len(FRACS) * len(HOURS)


def test_unconfigured_services_have_only_wait():
    for svc in ("ai_assist", "delivery_tracking", "team_collaboration"):
        assert real_options(svc) == []
        ranked, excl = cf.rank([], 250000, 3)
        assert [r["id"] for r in ranked] == ["wait"] and excl == []
        d = cf.decide(svc, [], 250000, 3, "test")
        assert d["ranking"][0]["id"] == "wait" and d["robust"] in (True, False)


def test_auth_only_option_is_unsafe_so_wait_is_the_only_ranked_choice():
    opts = real_options("auth")
    assert len(opts) == 1 and opts[0]["safety_ok"] is False
    ranked, excl = cf.rank(opts, 250000, 3)
    assert [r["id"] for r in ranked] == ["wait"]
    assert excl[0]["id"] == "break_glass" and "fails safety check" in excl[0]["reason"]


def test_zero_exposure_zero_duration_and_no_crash():
    for opts in (real_options("payments"), real_options("cicd"), []):
        for R, H in ((0, 3), (250000, 0), (0, 0)):
            d = cf.decide("x", opts, R, H, "edge")
            assert d["ranking"][0]["id"] == "wait"        # nothing to save: never recommend paying a switching cost
            assert isinstance(d["reason"], str) and d["reason"]


def test_zero_switching_cost_option_that_removes_all_exposure_wins_immediately():
    o = [dict(id="free", name="f", kind="fallback", activation_hours=0, residual_fraction=0, switching_cost_inr=0,
              feasible=True, safety_ok=True, confidence=0.5)]
    d = cf.decide("x", o, 1000, 2, "edge")
    assert d["ranking"][0]["id"] == "free" and d["ranking"][0]["est_total_cost_inr"] == 0


def test_residual_one_never_beats_waiting_and_has_no_break_even():
    o = [dict(id="same", name="s", kind="partial", activation_hours=0, residual_fraction=1.0, switching_cost_inr=100,
              feasible=True, safety_ok=True, confidence=0.9)]
    ranked, _ = cf.rank(o, 1000, 5)
    assert ranked[0]["id"] == "wait" and ranked[1]["break_even_hours"] is None


def test_activation_longer_than_outage_is_capped():
    o = real_options("cicd")[0]                                      # activation 1.0 h
    assert cf._cost(o, 100000, 0.4) == pytest.approx(o["switching_cost_inr"] + 100000 * 0.4)


def test_missing_values_are_never_ranked_as_zero():
    o = [dict(id="nofx", name="n", kind="fallback", activation_hours=0, residual_fraction=0, switching_cost_inr=None,
              feasible=True, safety_ok=True, confidence=1)]
    ranked, excl = cf.rank(o, 1000, 5)
    assert [r["id"] for r in ranked] == ["wait"] and excl[0]["reason"].startswith("switching cost UNKNOWN")


def test_remaining_hours_missing_and_boundary_values():
    assert cf.remaining_hours(None, None, None, 2.0)[0] == 2.0
    assert cf.remaining_hours(0.0, 0.0, None, 2.0)[0] == 2.0         # zero median is unusable -> default
    assert cf.remaining_hours(1.0, 1.0, 5.0, 2.0)[0] == 4.0          # at median -> p90 branch
    assert cf.remaining_hours(9.0, 1.0, 5.0, 2.0)[0] == 2.0          # past p90 -> default


def test_status_indicators_match_conditions():
    from ui.style import live_state
    cases = [((None, 15, 0, None), "UNKNOWN"), ((0, 15, 0, None), "LIVE"), ((30, 15, 0, None), "LIVE"),
             ((31, 15, 0, None), "STALE"), ((5, 15, 2, None), "DEGRADED"), ((5, 15, 0, "boom"), "STALE"),
             ((31, 15, 2, None), "STALE"), ((180, 15, 0, None), "STALE"), ((181, 15, 0, None), "OFFLINE"),
             ((5, 0, 0, None), "LIVE"), ((100, None, 0, None), "STALE")]
    for args, want in cases:
        assert live_state(*args) == want, (args, want)


# ---------------------------------------------------------------- Part B: throwaway database only
DSN = os.environ.get("SENTINEL_TEST_DSN")
db = pytest.mark.skipif(not DSN, reason="no throwaway test database configured")


@pytest.fixture(scope="module")
def conn():
    import psycopg, ingest
    c = psycopg.connect(DSN, autocommit=False)
    assert c.execute("select current_database()").fetchone()[0] != "sentinel"
    c.execute((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8")); c.commit()
    with c.cursor() as cur:
        ingest.register(cur)
        cur.execute("INSERT INTO vendors VALUES ('edge_v','edge_v','test','fixture',null) ON CONFLICT DO NOTHING")
        cur.execute("INSERT INTO vendors VALUES ('edge_empty','edge_empty','test','fixture',null) ON CONFLICT DO NOTHING")
        cur.execute("""INSERT INTO sources(source_id,name,kind,url,expected_interval_min) VALUES
                       ('edge_src','edge','probe','http://invalid.test',15) ON CONFLICT DO NOTHING""")
    c.commit()
    c.execute((ROOT / "sql" / "analytics.sql").read_text(encoding="utf-8")); c.commit()
    yield c
    c.rollback()
    with c.cursor() as cur:
        cur.execute("DELETE FROM source_fetch_log WHERE source_id LIKE 'edge_%'")
        cur.execute("DELETE FROM vendor_incidents WHERE vendor_id LIKE 'edge_%'")
        cur.execute("DELETE FROM vendors WHERE vendor_id LIKE 'edge_%'")
        cur.execute("DELETE FROM sources WHERE source_id LIKE 'edge_%'")
    c.commit(); c.close()


def _run(conn):
    with conn.cursor() as cur:
        cur.execute("INSERT INTO ingest_runs(status,host) VALUES ('running','edge-test') RETURNING run_id")
        rid = cur.fetchone()[0]
    conn.commit(); return rid


def _health(conn, sid="edge_src"):
    return conn.execute("SELECT health,last_status,last_error FROM v_source_health WHERE source_id=%s", (sid,)).fetchone()


@db
def test_duplicate_records_are_idempotent_and_changes_update(conn):
    import ingest
    row = dict(vendor_id="edge_v", incident_id="d1", title="dup", status="resolved", impact="minor",
               started_at=ingest.ts("2026-12-01T10:00:00Z"), resolved_at=ingest.ts("2026-12-01T11:00:00Z"))
    with conn.cursor() as cur:
        assert ingest.upsert(cur, "vendor_incidents", [row, row, row], ["vendor_id", "incident_id"]) == (1, 0)   # 3 identical rows -> 1 stored
        assert ingest.upsert(cur, "vendor_incidents", [row], ["vendor_id", "incident_id"]) == (0, 0)            # re-run: nothing changes
        assert ingest.upsert(cur, "vendor_incidents", [dict(row, status="postmortem")], ["vendor_id", "incident_id"]) == (0, 1)
    conn.commit()
    assert conn.execute("select count(*) from vendor_incidents where vendor_id='edge_v' and incident_id='d1'").fetchone()[0] == 1


@db
def test_failed_source_is_logged_and_marks_health_then_recovery_restores_ok(conn):
    import ingest
    rid = _run(conn)
    def ok(c, rec, st): rec["seen"] = 3; rec["note"] = "fixture ok"
    def boom(c, rec, st): raise RuntimeError("fixture network failure")
    assert ingest.run_source(conn, rid, "edge_src", ok) is True
    assert _health(conn)[0] == "OK"
    assert ingest.run_source(conn, rid, "edge_src", boom) is False                 # failure path
    h = _health(conn)
    assert h[0] == "DEGRADED" and h[1] == "error" and "fixture network failure" in h[2]
    ls = conn.execute("select last_success_at from sources where source_id='edge_src'").fetchone()[0]
    assert ls is not None                                                         # last good success is preserved, not erased
    assert conn.execute("select count(*) from source_fetch_log where source_id='edge_src' and error is not null").fetchone()[0] == 1
    assert ingest.run_source(conn, rid, "edge_src", ok) is True                    # recovery
    h = _health(conn)
    assert h[0] == "OK" and h[2] is None


@db
def test_partial_write_is_rolled_back_when_source_fails_midway(conn):
    import ingest
    rid = _run(conn)
    def half(c, rec, st):
        with c.cursor() as cur:
            cur.execute("INSERT INTO vendor_incidents(vendor_id,incident_id,title,status,row_hash) VALUES ('edge_v','half','t','open','x')")
        raise ValueError("died after insert")
    assert ingest.run_source(conn, rid, "edge_src", half) is False
    assert conn.execute("select count(*) from vendor_incidents where incident_id='half'").fetchone()[0] == 0


@db
def test_stale_and_never_succeeded_sources_are_flagged(conn):
    conn.execute("UPDATE sources SET last_success_at=now()-interval '3 hours', last_status='ok', last_error=NULL WHERE source_id='edge_src'"); conn.commit()
    assert _health(conn)[0] == "STALE"                                            # > 3 x expected interval
    conn.execute("UPDATE sources SET last_success_at=NULL WHERE source_id='edge_src'"); conn.commit()
    assert _health(conn)[0] == "NEVER_SUCCEEDED"
    conn.execute("UPDATE sources SET last_success_at=now(), last_status='ok' WHERE source_id='edge_src'"); conn.commit()
    assert _health(conn)[0] == "OK"


@db
def test_vendor_with_no_incidents_is_unknown_not_healthy_zero_values_are_zero(conn):
    r = conn.execute("select source_ok, incidents_total, incidents_30d, open_now, history_quality, mttr_median_hours "
                     "from v_vendor_trust where vendor_id='edge_empty'").fetchone()
    assert r[1] == 0 and r[2] == 0 and r[3] == 0 and r[5] is None
    assert r[4].startswith("UNKNOWN")                                             # never presented as healthy / adequate
