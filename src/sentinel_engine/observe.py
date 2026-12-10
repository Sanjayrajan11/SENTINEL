"""Turn live database rows into leaf observations for the twin. Observed data only.

Rules (documented in docs/FORMULAS.md):
- Source not fresh (STALE / NEVER_SUCCEEDED / DISABLED) -> UNKNOWN. Old data is never shown as healthy.
- Statuspage vendors: matched component status gives the state; open incidents naming the component worsen it.
  No matching component -> UNKNOWN (cannot observe it).
- Feed vendors (AWS, Azure RSS), Google Cloud, Slack: an open/recent event naming the component -> DEGRADED/CRITICAL;
  otherwise NO_REPORTED_ISSUE (absence of reports is not proof of availability).
"""
from datetime import timedelta
from .graph import LeafObs, RANK

COMPONENT_STATUS = {"operational": "HEALTHY", "degraded_performance": "DEGRADED", "partial_outage": "DEGRADED",
                    "major_outage": "CRITICAL", "under_maintenance": "AT_RISK"}
INCIDENT_IMPACT = {"critical": "CRITICAL", "major": "CRITICAL", "minor": "DEGRADED"}
GCP_SEVERITY = {"high": "CRITICAL", "medium": "DEGRADED", "low": "DEGRADED"}
STATUSPAGE_VENDORS = {"github", "cloudflare", "atlassian", "openai", "zoom", "jira"}
FEED_WINDOW = timedelta(hours=6)   # RSS events have no resolve signal: only events from the last 6 h count


def _hit(patterns, *texts):
    t = " | ".join(x for x in texts if x).lower()
    return any(p.lower() in t for p in patterns)


def _worse(a, b):
    return a if RANK[a] >= RANK[b] else b


def observe_leaf(comp, vendor_fresh, components, incidents, now):
    """comp: dict(id, vendor, match). components: rows (vendor_id, name, status).
    incidents: rows with vendor_id, incident_id, title, impact, status, components(list), started_at, resolved_at, url, body."""
    v, pats = comp["vendor"], comp["match"]
    if not vendor_fresh.get(v, False):
        return LeafObs("UNKNOWN", note=f"{v} source not fresh (stale or failing) - state cannot be observed")
    evidence = []
    if v in STATUSPAGE_VENDORS:
        matched = [c for c in components if c["vendor_id"] == v and _hit(pats, c["name"])]
        if not matched:
            state = "UNKNOWN"
            note = f"no component on {v} status page matches {pats}"
        else:
            state = "HEALTHY"
            for c in matched:
                s = COMPONENT_STATUS.get(c["status"], "UNKNOWN")
                state = _worse(state, s)
                if s != "HEALTHY":
                    evidence.append({"type": "component_status", "vendor": v, "component": c["name"], "status": c["status"]})
            note = "maintenance (planned)" if state == "AT_RISK" else ""
        for i in incidents:
            if i["vendor_id"] != v or i.get("resolved_at") is not None:
                continue
            if _hit(pats, " ".join(i.get("components") or []), i.get("title")):
                s = INCIDENT_IMPACT.get((i.get("impact") or "").lower())
                if s:
                    state = _worse(state if state != "UNKNOWN" else "HEALTHY", s)
                evidence.append(_ev(i))
        return LeafObs(state, evidence, note, sorted({c["name"] for c in matched})[:20])

    state = "NO_REPORTED_ISSUE"
    for i in incidents:
        if i["vendor_id"] != v or i.get("resolved_at") is not None:
            continue
        if not _hit(pats, " ".join(i.get("components") or []), i.get("title"), i.get("incident_id"), i.get("body")):
            continue
        if i.get("status") == "feed_event":
            if i.get("started_at") is None or now - i["started_at"] > FEED_WINDOW:
                continue
            s = "DEGRADED"
        elif v == "gcp":
            s = GCP_SEVERITY.get((i.get("impact") or "").lower(), "DEGRADED")
        elif v == "slack":
            s = "CRITICAL" if (i.get("impact") or "").lower() == "outage" else "DEGRADED"
        else:
            s = INCIDENT_IMPACT.get((i.get("impact") or "").lower(), "DEGRADED")
        state = _worse(state, s)
        evidence.append(_ev(i))
    note = "" if evidence else "no current report from vendor - not proof of availability"
    return LeafObs(state, evidence, note)


def _ev(i):
    return {"type": "incident", "vendor": i["vendor_id"], "incident_id": i["incident_id"], "title": i.get("title"),
            "impact": i.get("impact"), "started_at": str(i.get("started_at")), "url": i.get("url"), "data_class": "observed"}
