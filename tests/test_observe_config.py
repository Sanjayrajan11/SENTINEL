"""Leaf observation rules, config validation, deadline clock, playbook rendering, end-to-end compute (fixtures)."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import copy, sys
from sentinel_engine.observe import observe_leaf
from sentinel_engine import config as cfgmod, playbook
from sentinel_engine.clock import deadline, today_ist
from sentinel_engine.money import FxRate

NOW = datetime(2026, 12, 10, 9, 0, tzinfo=timezone.utc)
ROOT = Path(__file__).resolve().parents[1]
GH = {"id": "gh_actions", "vendor": "github", "match": ["Actions"]}
AWS = {"id": "aws_ec2_bom", "vendor": "aws", "match": ["ec2-ap-south-1"]}

def test_stale_source_is_unknown():
    assert observe_leaf(GH, {"github": False}, [], [], NOW).state == "UNKNOWN"

def test_statuspage_component_and_incident():
    comps = [{"vendor_id": "github", "name": "Actions", "status": "operational"}]
    assert observe_leaf(GH, {"github": True}, comps, [], NOW).state == "HEALTHY"
    inc = [{"vendor_id": "github", "incident_id": "i1", "title": "Delays in Actions", "impact": "minor", "components": ["Actions"],
            "started_at": NOW, "resolved_at": None}]
    o = observe_leaf(GH, {"github": True}, comps, inc, NOW)
    assert o.state == "DEGRADED" and o.evidence[0]["incident_id"] == "i1"
    comps2 = [{"vendor_id": "github", "name": "Actions", "status": "major_outage"}]
    assert observe_leaf(GH, {"github": True}, comps2, [], NOW).state == "CRITICAL"

def test_statuspage_without_matching_component_is_unknown():
    assert observe_leaf(GH, {"github": True}, [{"vendor_id": "github", "name": "Pages", "status": "operational"}], [], NOW).state == "UNKNOWN"

def test_feed_vendor_no_report_is_not_healthy():
    o = observe_leaf(AWS, {"aws": True}, [], [], NOW)
    assert o.state == "NO_REPORTED_ISSUE" and "not proof" in o.note

def test_feed_event_window():
    ev = lambda h: [{"vendor_id": "aws", "incident_id": "https://x/#ec2-ap-south-1_1", "title": "Service disruption: EC2",
                     "status": "feed_event", "impact": "Service disruption", "started_at": NOW - timedelta(hours=h), "resolved_at": None}]
    assert observe_leaf(AWS, {"aws": True}, [], ev(1), NOW).state == "DEGRADED"
    assert observe_leaf(AWS, {"aws": True}, [], ev(10), NOW).state == "NO_REPORTED_ISSUE"

def test_sample_config_valid_and_broken_config_rejected():
    cfg = cfgmod.load(ROOT / "config")
    g, errs = cfgmod.validate(cfg)
    assert errs == [] and "SAMPLE" in cfg["stack"]["meta"]["label"]
    bad = copy.deepcopy(cfg)
    bad["stack"]["nodes"].append({"id": "loop1", "name": "l", "mode": "ALL", "depends_on": ["loop2"]})
    bad["stack"]["nodes"].append({"id": "loop2", "name": "l", "mode": "ALL", "depends_on": ["loop1"]})
    bad["assumptions"]["exposure"]["ghost"] = {"amount": 1, "currency": "INR", "affected_fraction": 2}
    _, errs = cfgmod.validate(bad)
    assert any("dependency loop" in e for e in errs) and any("ghost" in e for e in errs)

def test_assumptions_are_labelled():
    cfg = cfgmod.load(ROOT / "config")
    assert cfg["assumptions"]["label"] == "example assumption, replace with your own"

def test_deadline_clock():
    t = date(2026, 12, 10)
    assert deadline(date(2026, 12, 9), t)["status"] == "OVERDUE"
    assert deadline(date(2026, 12, 17), t) == {"days_left": 7, "status": "DUE_7D", "due_date": "2026-12-17"}
    assert deadline(date(2026, 12, 24), t)["status"] == "DUE_14D" and deadline(None, t)["status"].startswith("UNKNOWN")
    assert today_ist(datetime(2026, 12, 10, 19, 0, tzinfo=timezone.utc)) == date(2026, 12, 11)   # 00:30 IST next day

def test_playbook_message_missing_fact_is_marked():
    cfg = cfgmod.load(ROOT / "config")
    p = playbook.playbook_for(cfg["playbooks"], "CRITICAL", {"client": "Client A", "service": "Payments"})
    assert "Client A" in p["customer_message"] and "[not available]" in p["customer_message"]
    assert playbook.playbook_for(cfg["playbooks"], "HEALTHY", {}) is None

def test_compute_end_to_end_with_fixture_observations():
    sys.path.insert(0, str(ROOT / "src"))
    import engine
    cfg = cfgmod.load(ROOT / "config")
    fresh = {v: True for v in ("github", "cloudflare", "atlassian", "openai", "zoom", "slack", "aws", "azure", "gcp")}
    comps = [{"vendor_id": "cloudflare", "name": "CDN/Cache", "status": "major_outage"},
             {"vendor_id": "cloudflare", "name": "Authoritative DNS", "status": "operational"},
             {"vendor_id": "cloudflare", "name": "Access", "status": "operational"},
             {"vendor_id": "github", "name": "Git Operations", "status": "operational"},
             {"vendor_id": "github", "name": "Actions", "status": "operational"}]
    inc = [{"vendor_id": "cloudflare", "incident_id": "cf1", "title": "CDN errors", "impact": "major", "status": "investigating",
            "components": ["CDN/Cache"], "started_at": NOW - timedelta(hours=1), "resolved_at": None, "url": "u", "body": None},
           {"vendor_id": "aws", "incident_id": "https://x/#ec2-ap-south-1_9", "title": "Service disruption: EC2 Mumbai",
            "impact": "Service disruption", "status": "feed_event", "components": None, "started_at": NOW - timedelta(minutes=30),
            "resolved_at": None, "url": "u2", "body": None}]
    obs = {"fresh": fresh, "components": comps, "incidents": inc, "mttr": {"cloudflare": {"mttr_median_hours": 2.5, "mttr_p90_hours": 8}},
           "trust": {}, "kev": [], "fx": [FxRate("USD", 92.5, date(2026, 12, 9), "ecb", False)], "history": []}
    snap = engine.compute(cfg, obs, NOW)
    st = {n["id"]: n for n in snap["nodes"]}
    assert st["edge"]["state"] == "CRITICAL" and st["payments"]["state"] == "CRITICAL"
    assert st["compute"]["state"] == "AT_RISK"           # EC2 down, GCP standby has no reported issue
    assert st["cicd"]["state"] == "HEALTHY" and st["delivery"]["state"] == "UNKNOWN"   # Jira not observable (no component)
    retail = next(b for b in snap["blast_radius"] if b["client"] == "client_retail")
    assert retail["state"] == "CRITICAL" and "payments" in retail["affected_services"] and retail["elapsed_hours"] == 1.0
    assert retail["hours_to_sla_breach"] == 3.0 and retail["exposure"][0]["label"] == "scenario estimate"
    pay = next(d for d in snap["decisions"] if d["service"] == "payments")
    assert pay["inputs"]["expected_remaining_hours"] == 1.5 and pay["approval"]["status"] == "PENDING_HUMAN_APPROVAL"
    assert any(r["type"] == "redundancy_in_use" for r in snap["recommendations"])

def test_kev_recommendations_are_aggregated_per_service():
    from sentinel_engine.graph import Graph
    kev = [{"cve_id": f"CVE-X-{i}", "service_id": "auth", "vendor_project": "V", "product": "P", "due_date": date(2026, 1, 1),
            "clock_status": "OVERDUE", "score": float(i), "recent": i == 3} for i in range(1, 8)]
    recs = playbook.recommendations(Graph([]), {}, {}, kev, [], {})
    k = [r for r in recs if r["type"] == "kev_past_cisa_due"]
    assert len(k) == 1 and k[0]["evidence"]["count"] == 7 and k[0]["evidence"]["recent"] == 1
    assert k[0]["evidence"]["top"][0] == "CVE-X-7" and k[0]["priority"] == "HIGH" and "does not prove" in k[0]["text"]

def test_jira_leaf_observed_via_jira_statuspage():
    cfg = cfgmod.load(ROOT / "config")
    leaf = next(c for c in cfg["stack"]["components"] if c["id"] == "jira")
    assert leaf["vendor"] == "jira"
    comps = [{"vendor_id": "jira", "name": "Viewing content", "status": "operational"},
             {"vendor_id": "jira", "name": "Create and edit", "status": "degraded_performance"},
             {"vendor_id": "jira", "name": "Search", "status": "major_outage"}]          # not mapped -> must not count
    o = observe_leaf(leaf, {"jira": True}, comps, [], NOW)
    assert o.state == "DEGRADED" and o.matched == ["Create and edit", "Viewing content"]
    assert observe_leaf(leaf, {"jira": False}, comps, [], NOW).state == "UNKNOWN"      # stale source stays UNKNOWN

def test_vendor_live_state_rule_matches_sql_view_rule():
    import pandas as pd
    from sentinel_engine.pyanalytics import vendor_live_state, incident_facts
    f = incident_facts([{"vendor_id": "v", "incident_id": "1", "impact": "major", "status": "investigating", "started_at": NOW - timedelta(hours=1), "resolved_at": None, "raw": {}}], NOW)
    assert vendor_live_state("v", [{"vendor_id": "v", "status": "operational"}], f, True) == "CRITICAL"     # open major incident
    assert vendor_live_state("v", [{"vendor_id": "v", "status": "degraded_performance"}], f.iloc[0:0], True) == "DEGRADED"
    assert vendor_live_state("v", [{"vendor_id": "v", "status": "under_maintenance"}], f.iloc[0:0], True) == "AT_RISK"
    assert vendor_live_state("v", [], f.iloc[0:0], True) == "NO_REPORTED_ISSUE"
    slack = incident_facts([{"vendor_id": "v", "incident_id": "2", "impact": "incident", "status": "active", "started_at": NOW - timedelta(hours=1), "resolved_at": None, "raw": {"date_created": "x"}}], NOW)
    assert vendor_live_state("v", [], slack, True) == "DEGRADED"        # open incident, unknown severity -> never 'no issue'
    note = incident_facts([{"vendor_id": "v", "incident_id": "3", "impact": "none", "status": "investigating", "started_at": NOW - timedelta(hours=1), "resolved_at": None, "raw": {}}], NOW)
    assert vendor_live_state("v", [{"vendor_id": "v", "status": "operational"}], note, True) == "AT_RISK"
    assert vendor_live_state("v", [{"vendor_id": "v", "status": "operational"}], f.iloc[0:0], False) == "UNKNOWN"
