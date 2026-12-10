"""Client Blast Radius + scenario exposure (INR)."""
from .graph import IMPACTED
from .money import to_inr


def scenario_exposure(service_id, assumptions, rates, hours):
    """INR per hour x hours x affected fraction. Inputs are user assumptions; result is a scenario estimate."""
    e = (assumptions.get("exposure") or {}).get(service_id)
    if e is None or hours is None:
        return {"service": service_id, "status": "UNKNOWN: no exposure assumption" if e is None else "UNKNOWN: duration unknown",
                "inr": None, "label": "scenario estimate"}
    hourly = to_inr(e["amount"], e["currency"], rates)
    if hourly["inr"] is None:
        return {"service": service_id, "status": hourly["status"], "inr": None, "hourly": hourly, "label": "scenario estimate"}
    value = hourly["inr"] * e["affected_fraction"] * hours
    return {"service": service_id, "status": "OK", "inr": round(value, 2), "hourly": hourly,
            "affected_fraction": e["affected_fraction"], "hours": round(hours, 4),
            "formula": f"{hourly['inr']} INR/h x {e['affected_fraction']} x {hours:.2f} h",
            "label": "scenario estimate", "inputs_class": "assumption"}


def blast_radius(graph, states, stack, started_by_leaf, now):
    """For each impacted or at-risk client: affected services, root-cause leaves, paths, SLA clock."""
    out = []
    sla = {c["id"]: c["sla_restore_hours"] for c in stack.get("clients", [])}
    for n in graph.nodes.values():
        if n.type != "client":
            continue
        r = states[n.id]
        if r.state not in IMPACTED and r.state != "AT_RISK" and r.state != "UNKNOWN":
            continue
        services = sorted({x for p in r.paths for x in p if graph.nodes[x].type == "service"})
        starts = [started_by_leaf[l] for l in r.cause_leaves if started_by_leaf.get(l)]
        elapsed = (now - min(starts)).total_seconds() / 3600.0 if starts else None
        out.append({"client": n.id, "name": n.name, "state": r.state, "classification": r.classification,
                    "affected_services": services, "root_causes": sorted(r.cause_leaves),
                    "unknown_inputs": sorted(r.unknown_leaves), "paths": r.paths, "depth": r.depth,
                    "sla_restore_hours": sla.get(n.id),
                    "elapsed_hours": None if elapsed is None else round(elapsed, 2),
                    "hours_to_sla_breach": None if elapsed is None else round(sla.get(n.id) - elapsed, 2),
                    "note": "exposure inferred from dependencies (not a confirmed client outage)"})
    return out
