"""Python twins of the SQL views in sql/analytics.sql, for the Streamlit Cloud path (no database there).
Same rules: durations never negative (retroactive posts quarantined as UNKNOWN), publication-time starts flagged,
maintenance excluded from MTTR, uptime always UNKNOWN. Parity with SQL is tested in tests/test_parity.py."""
from datetime import date, datetime, timedelta, timezone
import pandas as pd

SEV = {"critical": 3, "major": 2, "high": 3, "medium": 2, "minor": 1, "low": 1, "none": 0}


def start_basis(i):
    raw = i.get("raw") or {}
    if i.get("status") == "feed_event":
        return "feed publication time"
    if "begin" in raw:
        return "source start (begin)"
    if raw.get("started_at"):
        return "source start (started_at)"
    if "date_created" in raw:
        return "publication time (date_created; start not published)"
    return "publication time (created_at; start not published)"


def incident_facts(incidents, now, listed_now=True):
    """incidents: dicts like vendor_incidents rows (+ raw). listed_now=True: every row was in the latest fetch (cloud path)."""
    rows = []
    for i in incidents:
        s, r, feed = i.get("started_at"), i.get("resolved_at"), i.get("status") == "feed_event"
        imp = (i.get("impact") or "").lower() or None
        if feed or s is None:
            d, basis = None, "no duration (feed event)" if feed else "UNKNOWN: no start or publication time"
        elif r is not None and r < s:
            d, basis = None, "UNKNOWN: source resolution time precedes its start/publication time (posted retroactively) - quarantined"
        elif r is not None:
            d, basis = (r - s).total_seconds() / 3600.0, "resolved"
        elif s > now:
            d, basis = None, "UNKNOWN: start time is in the future"
        elif listed_now:
            d, basis = (now - s).total_seconds() / 3600.0, "open: measured to now (UTC)"
        else:
            d, basis = None, "unresolved but no longer listed: duration UNKNOWN"
        rows.append({"vendor_id": i["vendor_id"], "incident_id": i["incident_id"], "title": i.get("title"), "impact": imp,
                     "status": i.get("status"), "started_at": s, "resolved_at": r, "url": i.get("url"), "is_feed_event": feed,
                     "is_maintenance": imp == "maintenance", "is_open": (r is None and not feed and listed_now),
                     "severity_rank": SEV.get(imp), "duration_hours": d, "duration_basis": basis, "start_basis": start_basis(i)})
    return pd.DataFrame(rows, columns=["vendor_id", "incident_id", "title", "impact", "status", "started_at", "resolved_at", "url",
                                       "is_feed_event", "is_maintenance", "is_open", "severity_rank", "duration_hours",
                                       "duration_basis", "start_basis"])


def vendor_mttr(f):
    x = f[f.resolved_at.notna() & ~f.is_maintenance & f.duration_hours.notna()]
    if x.empty:
        return pd.DataFrame(columns=["vendor_id", "resolved_incidents", "mttr_mean_hours", "mttr_median_hours", "mttr_p90_hours",
                                     "window_start", "window_end", "durations_from_publication_time"])
    g = x.groupby("vendor_id")
    out = pd.DataFrame({"resolved_incidents": g.size(), "mttr_mean_hours": g.duration_hours.mean().round(2),
                        "mttr_median_hours": g.duration_hours.quantile(0.5).round(2),     # = percentile_cont(0.5)
                        "mttr_p90_hours": g.duration_hours.quantile(0.9).round(2),
                        "window_start": g.started_at.min(), "window_end": g.started_at.max(),
                        "durations_from_publication_time": g.start_basis.apply(lambda s: int(s.str.startswith("publication").sum()))})
    return out.reset_index()


def vendor_trust(f, vendors, source_ok, now):
    """vendors: {vendor_id: (name, category)}; source_ok: {vendor_id: bool}."""
    m = vendor_mttr(f).set_index("vendor_id") if not f.empty else pd.DataFrame()
    rows = []
    for v, (name, cat) in sorted(vendors.items()):
        x = f[(f.vendor_id == v) & ~f.is_maintenance] if not f.empty else f
        hist_from = x.started_at.min() if len(x) else None
        hist_to = x.started_at.max() if len(x) else None
        resolved = int(m.loc[v, "resolved_incidents"]) if v in m.index else None
        ok = source_ok.get(v)
        if ok is not True:
            q = "UNKNOWN: source not healthy"
        elif hist_from is None or pd.isna(hist_from):
            q = "UNKNOWN: no incident history returned"
        elif hist_to < now - timedelta(days=180):
            q = "LIMITED: status API returns only old incidents"
        elif resolved is None or resolved < 5:
            q = "LIMITED: fewer than 5 resolved incidents"
        else:
            q = "ADEQUATE for MTTR/frequency"
        rows.append({"vendor_id": v, "name": name, "category": cat, "source_ok": ok, "incidents_total": len(x),
                     "incidents_30d": int((x.started_at > now - timedelta(days=30)).sum()) if len(x) else 0,
                     "open_now": int(x.is_open.sum()) if len(x) else 0,
                     "major_or_worse": int((x.severity_rank >= 2).sum()) if len(x) else 0,
                     "history_from": hist_from, "history_to": hist_to,
                     "history_days": None if hist_from is None or pd.isna(hist_from) else round((now - hist_from).total_seconds() / 86400),
                     "mttr_median_hours": m.loc[v, "mttr_median_hours"] if v in m.index else None,
                     "mttr_p90_hours": m.loc[v, "mttr_p90_hours"] if v in m.index else None,
                     "resolved_incidents": resolved, "history_quality": q, "uptime_pct": None,
                     "uptime_status": "UNKNOWN: no continuous component observation history yet"})
    return pd.DataFrame(rows)


def incident_daily(f, today):
    x = f[f.started_at.notna() & ~f.is_maintenance].copy()
    if x.empty:
        return pd.DataFrame(columns=["vendor_id", "day", "incidents", "rolling_7d", "rolling_30d"])
    x["day"] = x.started_at.apply(lambda d: d.astimezone(timezone.utc).date())
    out = []
    for v, g in x.groupby("vendor_id"):
        days = pd.date_range(g.day.min(), today, freq="D").date
        c = g.groupby("day").size().reindex(days, fill_value=0)
        d = pd.DataFrame({"vendor_id": v, "day": days, "incidents": c.values})
        d["rolling_7d"] = d.incidents.rolling(7, min_periods=1).sum().astype(int)
        d["rolling_30d"] = d.incidents.rolling(30, min_periods=1).sum().astype(int)
        out.append(d)
    return pd.concat(out, ignore_index=True)


def severity_mix(f):
    x = f[~f.is_maintenance].copy()
    x["impact"] = x.impact.fillna("unknown")
    g = x.groupby(["vendor_id", "impact"]).size().rename("incidents").reset_index()
    g["pct_of_vendor"] = (100 * g.incidents / g.groupby("vendor_id").incidents.transform("sum")).round(1)
    return g


def kev_stack_matches(kev_rows, software, nodes, cvss, epss, today):
    """Mirror of v_kev_stack_matches. cvss: {cve: (score, severity, version)}; epss: {cve: (epss, percentile)}."""
    out = []
    for s in software:
        for k in kev_rows:
            if (k.get("vendor_project") or "").lower() == s["vendor"].lower() and s["product"].lower() in (k.get("product") or "").lower():
                due = k.get("due_date")
                days = None if due is None else (due - today).days
                st = "UNKNOWN" if due is None else ("OVERDUE" if days < 0 else "DUE_7D" if days <= 7 else "DUE_14D" if days <= 14 else "OK")
                c = cvss.get(k["cve_id"], (None, None, None)); e = epss.get(k["cve_id"], (None, None))
                n = nodes.get(s["service"], {})
                out.append({"service_id": s["service"], "service_name": n.get("name"), "criticality": n.get("criticality"),
                            "cve_id": k["cve_id"], "vendor_project": k.get("vendor_project"), "product": k.get("product"),
                            "vuln_name": k.get("vuln_name"), "date_added": k.get("date_added"), "due_date": due,
                            "ransomware_use": k.get("ransomware_use"), "required_action": k.get("required_action"),
                            "cvss_score": c[0], "cvss_severity": c[1], "cvss_version": c[2], "epss": e[0], "epss_percentile": e[1],
                            "days_left": days, "clock_status": st})
    df = pd.DataFrame(out)
    return df.drop_duplicates(["service_id", "cve_id", "vendor_project", "product"]) if not df.empty else df


def kev_weekly(kev_rows):
    d = pd.DataFrame([{"date_added": k["date_added"]} for k in kev_rows if k.get("date_added")])
    if d.empty:
        return d
    d["week"] = pd.to_datetime(d.date_added).dt.to_period("W-SUN").dt.start_time.dt.date
    w = d.groupby("week").size().rename("added").reset_index().sort_values("week")
    w["rolling_4w"] = w.added.rolling(4, min_periods=1).sum().astype(int)
    w["running_total"] = w.added.cumsum()
    return w


def vendor_live_state(vendor_id, components, facts, source_ok):
    """Same rule as SQL view pbi_vendor_live (Power BI), so both tools show the same live state."""
    if source_ok is not True:
        return "UNKNOWN"
    rank = {"major_outage": 5, "partial_outage": 4, "degraded_performance": 4, "under_maintenance": 3, "operational": 0}
    cs = [rank.get(c["status"], 2) for c in components if c["vendor_id"] == vendor_id]
    o = facts[(facts.vendor_id == vendor_id) & facts.is_open] if len(facts) else facts
    sev = [x for x in o.severity_rank if x is not None and x == x]
    unknown_sev = len(sev) < len(o)                       # open incident whose severity the source does not give
    worst = max(sev) if sev else None
    c = max(cs) if cs else None
    if c == 5 or (worst is not None and worst >= 2):
        return "CRITICAL"
    if c == 4 or worst == 1 or unknown_sev:
        return "DEGRADED"
    if c == 3 or len(o) > 0:
        return "AT_RISK"
    if c is None:
        return "NO_REPORTED_ISSUE"
    return "HEALTHY"
