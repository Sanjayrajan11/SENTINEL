"""Incident playbooks, client messages from live facts, preventive recommendations."""
import string


class _Safe(dict):
    def __missing__(self, k):
        return "[not available]"


def render(template, facts):
    return string.Formatter().vformat(template, (), _Safe({k: v for k, v in facts.items() if v not in (None, "")}))


def severity_key(state):
    return {"CRITICAL": "critical", "DEGRADED": "major", "AT_RISK": "minor"}.get(state)


def playbook_for(playbooks, state, facts):
    key = severity_key(state)
    if not key:
        return None
    pb = playbooks["outage"][key]
    return {"category": "outage", "severity": key, "escalation": pb["escalation"],
            "update_every_min": pb["update_every_min"], "customer_message": render(pb["customer_message"], facts),
            "postmortem": pb["postmortem"]}


def recommendations(graph, states, vendor_stats, kev_rows, sla_rows, vendor_fresh):
    """Preventive recommendations, each with the evidence that triggered it."""
    recs = []
    for n in graph.nodes.values():
        st = states.get(n.id)
        if n.type == "service" and (n.criticality or 0) >= 3:
            vendors = {graph.nodes[l].vendor for l in _leaves(graph, n.id, mode_all_only=True)}
            for v in sorted(x for x in vendors if x):
                s = vendor_stats.get(v) or {}
                if (s.get("incidents_30d") or 0) >= 5:
                    recs.append({"type": "single_vendor_dependency", "priority": "HIGH", "node": n.id, "vendor": v,
                                 "text": f"{n.name} has no redundant path around {v}, which had {s['incidents_30d']} incidents in 30 days. Add a standby path.",
                                 "evidence": {"incidents_30d": s["incidents_30d"]}})
        if st is not None and st.redundancy_in_use:
            recs.append({"type": "redundancy_in_use", "priority": "HIGH", "node": n.id,
                         "text": f"{n.name} is running on its redundant path; restore the primary before a second failure.",
                         "evidence": {"lost": st.drivers}})
    by_service = {}
    for k in kev_rows:
        if k.get("clock_status") == "OVERDUE":
            by_service.setdefault(k["service_id"], []).append(k)
    for sid, ks in sorted(by_service.items()):
        top = sorted(ks, key=lambda k: (k.get("score") is None, -(k.get("score") or 0), str(k.get("cve_id"))))[:5]
        recent = [k for k in ks if k.get("recent")]
        recs.append({"type": "kev_past_cisa_due", "priority": "HIGH" if recent else "MEDIUM", "node": sid,
                     "text": (f"{len(ks)} KEV CVEs matching {sid} software are past their CISA due date ({len(recent)} added in the last 30 days). "
                              f"Confirm patch status, starting with {', '.join(k['cve_id'] for k in top)}. "
                              "Past due date = past the US federal deadline; it does not prove the asset is unpatched."),
                     "evidence": {"count": len(ks), "recent": len(recent), "top": [k["cve_id"] for k in top]}})
    for v, fresh in sorted(vendor_fresh.items()):
        if not fresh:
            recs.append({"type": "monitoring_gap", "priority": "MEDIUM", "vendor": v,
                         "text": f"{v} data is stale or failing: its components show UNKNOWN. Fix the source.", "evidence": {}})
    for s in sla_rows:
        if s.get("status") == "UNKNOWN":
            recs.append({"type": "sla_unknown", "priority": "LOW", "vendor": s.get("vendor"),
                         "text": f"No published SLA terms for {s.get('service')}: enter your contract SLA to track credits.", "evidence": {}})
    return recs


def _leaves(graph, nid, mode_all_only=False, seen=None):
    seen = seen or set()
    if nid in seen:
        return set()
    seen.add(nid)
    n = graph.nodes[nid]
    if n.mode == "LEAF":
        return {nid}
    if mode_all_only and n.mode == "ANY":
        return set()
    out = set()
    for d in n.deps:
        if d in graph.nodes:
            out |= _leaves(graph, d, mode_all_only, seen)
    return out
