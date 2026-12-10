"""Streamlit UI smoke + behaviour tests on a labelled TEST FIXTURE dataset (fixture incidents; KEV from a real catalogue file if
SENTINEL_TEST_KEV is set). Checks every page renders without exceptions and key behaviours (scenario cascade, ranking change)."""
import json, os, pickle, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
st_testing = pytest.importorskip("streamlit.testing.v1")
PAGES = ["today", "blast-radius", "vulnerabilities", "vendor-trust", "decision-engine", "sla-recovery", "playbook", "data-health"]


@pytest.fixture(scope="module")
def fixture_path(tmp_path_factory):
    sys.path.insert(0, str(ROOT / "src"))
    import ingest, yaml, pandas as pd
    from dataset import Dataset
    from sentinel_engine import pyanalytics as pa
    from sentinel_engine.money import FxRate
    now = datetime.now(timezone.utc)
    stack = yaml.safe_load((ROOT / "config" / "stack.yaml").read_text(encoding="utf-8"))
    comps = [{"vendor_id": "cloudflare", "name": n, "status": "operational"} for n in ("CDN/Cache", "Authoritative DNS", "Access")] + \
            [{"vendor_id": "github", "name": n, "status": "operational"} for n in ("Git Operations", "Actions", "API Requests")] + \
            [{"vendor_id": "jira", "name": "Viewing content", "status": "degraded_performance"}, {"vendor_id": "jira", "name": "Create and edit", "status": "operational"},
             {"vendor_id": "openai", "name": "API", "status": "operational"}, {"vendor_id": "zoom", "name": "Meetings", "status": "operational"}]
    incs = [{"vendor_id": "jira", "incident_id": "fx1", "title": "FIXTURE Jira slowness", "impact": "minor", "status": "investigating",
             "components": ["Viewing content"], "started_at": now - timedelta(hours=1), "resolved_at": None, "url": "https://example.invalid/fx1",
             "body": None, "raw": {"started_at": "x"}},
            {"vendor_id": "github", "incident_id": "fx2", "title": "FIXTURE resolved", "impact": "major", "status": "resolved", "components": ["Actions"],
             "started_at": now - timedelta(days=3), "resolved_at": now - timedelta(days=3) + timedelta(hours=2), "url": None, "body": None, "raw": {"started_at": "x"}},
            {"vendor_id": "gcp", "incident_id": "fx3", "title": "FIXTURE GCE", "impact": "low", "status": "AVAILABLE", "components": ["Google Compute Engine"],
             "started_at": now - timedelta(days=5), "resolved_at": now - timedelta(days=5) + timedelta(hours=3), "url": None, "body": None, "raw": {"begin": "x"}}]
    kev = ingest.parse_kev(json.load(open(os.environ["SENTINEL_TEST_KEV"], encoding="utf-8"))) if os.environ.get("SENTINEL_TEST_KEV") else []
    nodes = {n["id"]: n for n in stack["nodes"]}
    km = pa.kev_stack_matches(kev, stack["software"], nodes, {}, {}, now.date())
    facts = pa.incident_facts(incs, now)
    vendors = {v: (v, "saas") for v in ("github", "cloudflare", "atlassian", "openai", "zoom", "jira", "slack", "aws", "azure", "gcp")}
    ok = {v: True for v in vendors}
    trust = pa.vendor_trust(facts, vendors, ok, now); mttr = pa.vendor_mttr(facts)
    fx = [FxRate("USD", 92.7148, date(2026, 12, 10), "fbil_via_rbi_homepage", True)]
    obs = {"fresh": ok, "components": comps, "incidents": [i for i in incs if i["resolved_at"] is None],
           "mttr": {r.vendor_id: {"mttr_median_hours": r.mttr_median_hours, "mttr_p90_hours": r.mttr_p90_hours} for r in mttr.itertuples()},
           "trust": {r.vendor_id: {"incidents_30d": r.incidents_30d} for r in trust.itertuples()}, "kev": km.to_dict("records"), "fx": fx,
           "history": [i for i in incs if i["resolved_at"]]}
    health = pd.DataFrame([{"source_id": "sp_jira", "vendor_id": "jira", "health": "OK", "last_success_at": now, "rows": 1, "error": None, "note": "TEST FIXTURE"}])
    ds = Dataset("live", now, health, facts, comps, km, pa.kev_weekly(kev), len(kev), mttr, trust, pa.incident_daily(facts, now.date()),
                 pa.severity_mix(facts), fx, obs, notes=["TEST FIXTURE - not real data"])
    p = tmp_path_factory.mktemp("fx") / "ds.pkl"; p.write_bytes(pickle.dumps(ds))
    return p


def run(fixture_path, page, monkeypatch):
    monkeypatch.setenv("SENTINEL_DATA", "fixture"); monkeypatch.setenv("SENTINEL_FIXTURE", str(fixture_path))
    monkeypatch.setenv("SENTINEL_TEST_PAGE", page)
    at = st_testing.AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
    at.run()
    return at


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders(fixture_path, page, monkeypatch):
    at = run(fixture_path, page, monkeypatch)
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error, [e.value for e in at.error]


def test_scenario_failure_changes_blast_radius(fixture_path, monkeypatch):
    at = run(fixture_path, "blast-radius", monkeypatch)
    before = " ".join(m.value for m in at.markdown)
    at.sidebar.multiselect[0].set_value(["cf_cdn"]).run()
    after = " ".join(m.value for m in at.markdown)
    assert not at.exception
    assert "SCENARIO active" in after and "Client A - retail checkout" in after and "Client A - retail checkout" not in before


def test_assumption_change_changes_ranking(fixture_path, monkeypatch):
    at = run(fixture_path, "decision-engine", monkeypatch)
    assert at.selectbox[0].value == "delivery"        # fixture: Jira degraded -> the live impacted service is preselected
    at.selectbox[0].set_value("payments").run()
    ranking = lambda: next(d.value for d in at.dataframe if "rank" in d.value.columns)
    at.number_input[1].set_value(0.1).run()            # expected remaining outage 0.1 h -> waiting becomes cheapest
    assert not at.exception and list(ranking()["id"])[0] == "wait"
    at.number_input[1].set_value(3.0).run()            # hand check: fallback 1,90,000 < partial 3,02,500 < wait 6,00,000
    df = ranking()
    assert list(df["id"]) == ["fallback_gcp", "partial_queue", "wait"]
    assert list(df["est_total_cost_inr"]) == ["₹1,90,000.00", "₹3,02,500.00", "₹6,00,000.00"]


def test_sla_page_matches_hand_calculation(fixture_path, monkeypatch):
    at = run(fixture_path, "sla-recovery", monkeypatch)
    assert at.selectbox[0].value == "aws_ec2_region"
    at.selectbox[1].set_value((2026, 12)).run()
    at.number_input[0].set_value(3500.0).run()
    at.number_input[1].set_value(180.0).run()          # user-entered downtime minutes (AWS feed has no start/end times)
    txt = " ".join(m.value for m in at.markdown)
    assert not at.exception
    assert "99.5968 %" in txt and "10 %" in txt and "₹32,450.18" in txt and "2027-02-28" in txt   # 350 USD x 92.7148
