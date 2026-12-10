#!/usr/bin/env python
"""SENTINEL Module B engine CLI.
  engine.py --validate                  check config/*.yaml (no database)
  engine.py --load-config               apply sql/analytics.sql and load config into cfg_* tables
  engine.py --run [--json FILE]         compute twin, blast radius, scores, decisions, SLA credits, recommendations -> eng_* tables
  engine.py --what-if SERVICE HOURS     counterfactual ranking for a service and an expected outage length (no DB write)
Never executes any operational action. Money = scenario estimates from user assumptions, in INR."""
import argparse, json, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sentinel_engine import config as cfgmod, observe, scoring, counterfactual as cf, sla as slamod, playbook, blast
from sentinel_engine.graph import IMPACTED
from sentinel_engine.money import to_inr
from sentinel_engine.clock import deadline, today_ist


def option_rows(cfg, service_id, rates):
    out = []
    for o in (cfg["assumptions"].get("options") or {}).get(service_id, []):
        sc = to_inr(o["switching_cost"]["amount"], o["switching_cost"]["currency"], rates)
        row = dict(o)
        row["switching_cost_inr"] = sc["inr"]
        row["switching_cost_detail"] = sc
        out.append(row)
    return out


def hourly_rate(cfg, service_id, rates):
    e = (cfg["assumptions"].get("exposure") or {}).get(service_id)
    if not e:
        return None, None
    h = to_inr(e["amount"], e["currency"], rates)
    return (None if h["inr"] is None else h["inr"] * e["affected_fraction"]), h


def what_if(cfg, service_id, hours, rates, basis="user what-if input"):
    rate, detail = hourly_rate(cfg, service_id, rates)
    if rate is None:
        return {"service": service_id, "status": "UNKNOWN: no exposure assumption or FX rate", "hourly": detail}
    d = cf.decide(service_id, option_rows(cfg, service_id, rates), rate, hours, basis)
    d["hourly"] = detail
    return d


def compute(cfg, obs, now, scenario_failures=()):
    """scenario_failures: component ids the USER marks as failed for a what-if. They are labelled SCENARIO everywhere and
    never stored as observed data."""
    graph, errs = cfgmod.validate(cfg)
    if errs:
        raise SystemExit("config invalid:\n  " + "\n  ".join(errs))
    st = cfg["stack"]
    leaf_obs = {c["id"]: observe.observe_leaf(c, obs["fresh"], obs["components"], obs["incidents"], now)
                for c in st["components"]}
    from sentinel_engine.graph import LeafObs
    for lid in scenario_failures:
        if lid in leaf_obs:
            leaf_obs[lid] = LeafObs("CRITICAL", [{"type": "scenario", "data_class": "scenario"}], "SCENARIO: user what-if, not an observed incident")
    states = graph.evaluate(leaf_obs)
    scen = set(scenario_failures)
    inc_start = {i["incident_id"]: i["started_at"] for i in obs["incidents"] if i.get("started_at")}
    started_by_leaf = {}
    for lid, o in leaf_obs.items():
        ts = [inc_start[e["incident_id"]] for e in o.evidence if e.get("type") == "incident" and e["incident_id"] in inc_start]
        if ts:
            started_by_leaf[lid] = min(ts)
    clients = [n for n in graph.nodes.values() if n.type == "client"]
    n_clients = len(clients)

    def clients_of(nid):
        down = graph.downstream(nid)
        return sorted(c.id for c in clients if c.id in down or c.id == nid)

    nodes_out = []
    for n in graph.nodes.values():
        r = states[n.id]
        ev = leaf_obs[n.id].evidence if n.mode == "LEAF" else []
        cls = "scenario" if (r.cause_leaves & scen) else r.classification
        nodes_out.append({"id": n.id, "name": n.name, "type": n.type, "state": r.state, "classification": cls,
                          "depth": r.depth, "redundancy_in_use": r.redundancy_in_use, "cause_leaves": sorted(r.cause_leaves),
                          "unknown_leaves": sorted(r.unknown_leaves), "paths": r.paths,
                          "evidence": ev, "note": (leaf_obs[n.id].note if n.mode == "LEAF" else r.note),
                          "matched_components": leaf_obs[n.id].matched if n.mode == "LEAF" else []})

    scores = []
    for n in graph.nodes.values():
        if n.type != "service" or states[n.id].state not in IMPACTED | {"AT_RISK"}:
            continue
        f = {"severity": scoring.INCIDENT_SEVERITY[states[n.id].state], "exploitation": scoring.NA,
             "criticality": scoring.criticality_factor(n.criticality),
             "exposure": scoring.exposure_factor(len(clients_of(n.id)), n_clients)}
        s = scoring.impact_score(f)
        scores.append({"item_type": "disruption", "item_id": n.id, "service_id": n.id, **s})
    today = today_ist(now)
    kev_out = []
    for k in obs["kev"]:
        n = graph.nodes.get(k["service_id"])
        f = {"severity": None if k.get("cvss_score") is None else float(k["cvss_score"]) / 10.0,
             "exploitation": scoring.exploitation_factor(True, None if k.get("epss_percentile") is None else float(k["epss_percentile"]), k.get("ransomware_use")),
             "criticality": scoring.criticality_factor(n.criticality if n else None),
             "exposure": scoring.exposure_factor(len(clients_of(k["service_id"])), n_clients)}
        s = scoring.impact_score(f)
        clk = deadline(k.get("due_date"), today)
        scores.append({"item_type": "kev", "item_id": k["cve_id"], "service_id": k["service_id"], **s})
        kev_out.append({**{x: k.get(x) for x in ("cve_id", "service_id", "vendor_project", "product", "due_date", "cvss_score", "epss_percentile", "ransomware_use")},
                        "clock_status": clk["status"], "days_left": clk["days_left"], "score": s["score"], "score_status": s["status"],
                        "recent": bool(k.get("date_added") and (today - k["date_added"]).days <= 30),
                        "clock_label": "days vs CISA KEV due date (US federal deadline); patch status not known to SENTINEL"})

    decisions = []
    for n in graph.nodes.values():
        if n.type != "service" or states[n.id].state not in IMPACTED:
            continue
        causes = sorted(states[n.id].cause_leaves, key=lambda l: started_by_leaf.get(l) or now)
        start = started_by_leaf.get(causes[0]) if causes else None
        elapsed = None if start is None else (now - start).total_seconds() / 3600.0
        vendor = graph.nodes[causes[0]].vendor if causes else None
        m = obs["mttr"].get(vendor) or {}
        f = lambda x: None if x is None else float(x)
        h, basis, _ = cf.remaining_hours(elapsed, f(m.get("mttr_median_hours")), f(m.get("mttr_p90_hours")),
                                         float(cfg["assumptions"]["default_remaining_outage_hours"]))
        if states[n.id].cause_leaves & scen:
            basis = "SCENARIO: " + basis
        d = what_if(cfg, n.id, h, obs["fx"], basis)
        if d.get("ranking"):
            d["scenario"] = bool(states[n.id].cause_leaves & scen)
            d["elapsed_hours"] = elapsed
            decisions.append(d)

    sla_rows = []
    spend = cfg["assumptions"].get("contract_spend") or {}
    for e in cfg["sla"]["entries"]:
        for (y, mth) in ((now.year, now.month), ((now.year - 1, 12) if now.month == 1 else (now.year, now.month - 1))):
            if e.get("status") == "PUBLISHED" and not obs["fresh"].get(e["vendor"], False):
                if (y, mth) == (now.year, now.month):
                    sla_rows.append({**slamod.sla_credit(dict(e, status="SOURCE_STALE", note=f"{e['vendor']} source not fresh - downtime cannot be observed"), y, mth, None, obs["fx"]), "status": "UNKNOWN"})
                continue
            if e.get("status") != "PUBLISHED":
                if (y, mth) == (now.year, now.month):
                    sla_rows.append(slamod.sla_credit(e, y, mth, None, obs["fx"]))
                continue
            hist = [i for i in obs["history"] if i["vendor_id"] == e["vendor"]
                    and any(p.lower() in (i.get("title") or "").lower() + " " + str(i.get("incident_id")).lower() for p in e.get("match", []))]
            has_times = all(i.get("resolved_at") for i in hist)
            intervals = [(i["started_at"], i["resolved_at"]) for i in hist] if (hist and has_times) else None
            if e["vendor"] == "aws":
                intervals = None   # AWS RSS events carry no start/end times
            evidence = [{"incident_id": i["incident_id"], "title": i.get("title"), "start": str(i["started_at"]),
                         "end": str(i.get("resolved_at")), "url": i.get("url")} for i in hist]
            if intervals is None and e["vendor"] == "gcp" and not hist:
                intervals = []     # GCP feed lists incidents with times; none matched this month (observed - not proof of availability)
            sla_rows.append(slamod.sla_credit(e, y, mth, spend.get(e["id"]), obs["fx"], intervals=intervals, evidence=evidence))

    blast_rows = blast.blast_radius(graph, states, st, started_by_leaf, now)
    for b in blast_rows:
        if set(b["root_causes"]) & scen:
            b["classification"] = "scenario"
            b["note"] = "SCENARIO (user what-if) - not an observed outage"
        b["exposure"] = [blast.scenario_exposure(s, cfg["assumptions"], obs["fx"], b["elapsed_hours"]) for s in b["affected_services"]]
        worst = "CRITICAL" if b["state"] == "CRITICAL" else ("DEGRADED" if b["state"] == "DEGRADED" else None)
        if worst:
            b["playbook"] = playbook.playbook_for(cfg["playbooks"], worst, {"client": b["name"], "service": ", ".join(b["affected_services"]),
                                                                           "status": b["state"], "action": "assessing options (see decision engine)"})
    recs = playbook.recommendations(graph, states, obs["trust"], kev_out, sla_rows, obs["fresh"])
    by_state = {}
    for n in nodes_out:
        by_state.setdefault(n["type"], {}).setdefault(n["state"], 0)
        by_state[n["type"]][n["state"]] += 1
    summary = {"computed_at": now.isoformat(), "scenario_failures": sorted(scen), "states": by_state, "impacted_clients": len([b for b in blast_rows if b["state"] in IMPACTED]),
               "kev_matches": len(kev_out), "kev_past_cisa_due": sum(1 for k in kev_out if k["clock_status"] == "OVERDUE"),
               "kev_added_30d": sum(1 for k in kev_out if k["recent"]),
               "decisions": len(decisions), "sla_rows": len(sla_rows), "recommendations": len(recs)}
    return {"data_status": st["meta"].get("data_status"), "config_label": st["meta"]["label"], "summary": summary,
            "nodes": nodes_out, "blast_radius": blast_rows, "scores": scores, "kev": kev_out, "decisions": decisions,
            "sla": sla_rows, "recommendations": recs}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--validate", action="store_true"); ap.add_argument("--load-config", action="store_true")
    ap.add_argument("--run", action="store_true"); ap.add_argument("--json")
    ap.add_argument("--what-if", nargs=2, metavar=("SERVICE", "HOURS"))
    a = ap.parse_args()
    cfg = cfgmod.load(ROOT / "config")
    graph, errs = cfgmod.validate(cfg)
    if a.validate:
        print(json.dumps({"nodes": len(graph.nodes), "errors": errs}, indent=1)); return 1 if errs else 0
    if errs:
        print("config invalid:", *errs, sep="\n  "); return 1
    import ingest
    from sentinel_engine import data
    with ingest.connect() as conn:
        if a.load_config:
            sql = (ROOT / "sql" / "analytics.sql").read_text(encoding="utf-8") + "\n" + (ROOT / "sql" / "powerbi.sql").read_text(encoding="utf-8")
            data.load_config_tables(conn, cfg, graph, sql)
            import svg_assets
            rows = svg_assets.build()
            data.load_assets(conn, rows)
            print("config loaded:", len(graph.nodes), "nodes;", len(rows), "SVG assets"); return 0
        if a.what_if:
            obs = data.read_observed(conn)
            print(json.dumps(what_if(cfg, a.what_if[0], float(a.what_if[1]), obs["fx"]), indent=1, default=str)); return 0
        if a.run:
            now = datetime.now(timezone.utc)
            snap = compute(cfg, data.read_observed(conn), now)
            rid = data.write_snapshot(conn, snap)
            out = Path(a.json) if a.json else ROOT / "logs" / "module_b_snapshot.json"
            out.write_text(json.dumps({"eng_run_id": rid, **snap}, indent=1, default=str), encoding="utf-8")
            print(json.dumps({"eng_run_id": rid, **snap["summary"]}, indent=1, default=str)); return 0
    ap.print_help(); return 2


if __name__ == "__main__":
    sys.exit(main())
