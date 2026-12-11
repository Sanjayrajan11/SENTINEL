"""SENTINEL - Enterprise IT Disruption & Business Impact Intelligence (Streamlit, Module C).
Run locally:  D:\\sentinel\\.venv\\Scripts\\streamlit run D:\\sentinel\\streamlit_app.py
Data: laptop -> read-only PostgreSQL views; Streamlit Cloud -> live public sources (same adapters). See README."""
import copy, json, os, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yaml

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
import dataset, engine                                     # noqa: E402
from sentinel_engine import config as cfgmod, playbook as pbmod, sla as slamod   # noqa: E402
from sentinel_engine.money import fmt_inr, to_inr          # noqa: E402
from sentinel_engine.graph import IMPACTED                 # noqa: E402
from ui import style as S, viz3d as V3                     # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
st.set_page_config(page_title="SENTINEL", page_icon=":material/shield:", layout="wide", initial_sidebar_state="auto")
S.setup()


# ------------------------------------------------------------------ data + state
REFRESH_CHOICES = [0, 5, 10, 15, 30, 60]          # minutes; 0 = manual only. Minimum 5 min keeps NVD / status-page fetches polite.
try:
    DEFAULT_REFRESH = int(os.environ.get("SENTINEL_REFRESH_MIN", "30"))
except ValueError:
    DEFAULT_REFRESH = 30
if DEFAULT_REFRESH not in REFRESH_CHOICES:
    DEFAULT_REFRESH = 30


@st.cache_data(ttl=7200, max_entries=3, show_spinner="Fetching live sources (first load can take ~30 s)...")
def get_dataset(stack_yaml, mode, slot):
    """`slot` = which refresh window we are in. A new window is a new cache key, so one fetch per window per server (not per visitor)."""
    return dataset.load(yaml.safe_load(stack_yaml), mode)


def refresh_slot(minutes):
    return 0 if not minutes else int(time.time() // (minutes * 60))


def next_refresh_at(minutes):
    return None if not minutes else datetime.fromtimestamp((refresh_slot(minutes) + 1) * minutes * 60, timezone.utc)


def base_cfg():
    if "cfg" not in st.session_state:
        st.session_state.cfg = cfgmod.load(ROOT / "config")
        known = {c["id"] for c in st.session_state.cfg["stack"]["components"]}
        st.session_state.scenario = [c for c in st.query_params.get("scenario", "").split(",") if c in known]   # shareable what-if link: ?scenario=cf_cdn
    return st.session_state.cfg


PLOT3D = {"displaylogo": False, "scrollZoom": True, "modeBarButtonsToRemove": ["toImage"]}


def ist(t):
    if t is None or pd.isna(t):
        return "UNKNOWN"
    t = pd.Timestamp(t)
    if t.tzinfo is None:
        t = t.tz_localize("UTC")
    return t.tz_convert(IST).strftime("%d %b %Y, %H:%M IST")


cfg = base_cfg()
mode = st.query_params.get("data", "auto")
with st.sidebar:
    side_head = st.container()
    refresh_min = st.selectbox("Auto-refresh while this page is open", REFRESH_CHOICES, index=REFRESH_CHOICES.index(DEFAULT_REFRESH), key="refresh_min",
                               format_func=lambda m: "Off (manual only)" if not m else f"every {m} min",
                               help="Re-fetches the public sources at this interval while a browser tab is open. Minimum 5 min to respect source rate limits.")
SLOT = refresh_slot(refresh_min)
refresh_error = None
if time.time() < st.session_state.get("retry_after", 0) and st.session_state.get("last_ds") is not None:
    ds = st.session_state["last_ds"]; refresh_error = st.session_state.get("last_error")       # back off after a failed refresh
else:
    try:
        ds = get_dataset(yaml.safe_dump(cfg["stack"]), mode, SLOT)
        st.session_state["last_ds"] = ds; st.session_state["last_error"] = None; st.session_state["retry_after"] = 0
    except Exception as e:   # no silent fallback to invented data: keep the last good snapshot and say so
        ds = st.session_state.get("last_ds")
        if ds is None:
            st.error(f"Could not load data: {type(e).__name__}: {e}")
            st.stop()
        refresh_error = f"{type(e).__name__}: {e}"
        st.session_state["last_error"] = refresh_error; st.session_state["retry_after"] = time.time() + 120
st.session_state["slot_seen"] = SLOT
graph, cfg_errors = cfgmod.validate(cfg)
NOW = datetime.now(timezone.utc)
snap = engine.compute(cfg, ds.obs, NOW, st.session_state.scenario) if not cfg_errors else None
node_by_id = {n["id"]: n for n in snap["nodes"]} if snap else {}

def fetched_age_min():
    t = pd.Timestamp(ds.fetched_at)
    t = t.tz_localize("UTC") if t.tzinfo is None else t
    return (pd.Timestamp.now(tz="UTC") - t).total_seconds() / 60


def source_summary():
    h = ds.health
    bad = [r.source_id for r in h.itertuples() if r.health != "OK"]
    return len(h) - len(bad), len(h), bad


def stale_warning():
    """Text if the snapshot is older than two refresh windows, a refresh failed, or any source is not OK; else None."""
    ok, n, bad = source_summary()
    msgs = []
    if refresh_error:
        msgs.append(f"last refresh failed ({refresh_error}) - showing the previous snapshot")
    if refresh_min and fetched_age_min() > 2 * refresh_min:
        msgs.append(f"snapshot is {fetched_age_min():.0f} min old (more than 2 refresh windows)")
    if bad:
        msgs.append("source(s) not OK: " + ", ".join(bad))
    return "; ".join(msgs) or None


def status_block():
    ok, n, bad = source_summary()
    nxt = next_refresh_at(refresh_min)
    state = S.live_state(fetched_age_min(), refresh_min, len(bad), refresh_error)
    st.markdown(S.live_pill(state, f"data {fetched_age_min():.0f} min old"), unsafe_allow_html=True)
    st.markdown(f'<div class="s-live">Last successful refresh <b>{ist(ds.fetched_at)}</b> · Next scheduled <b>{ist(nxt) if nxt else "manual only"}</b> · '
                f'Sources <b>{ok}/{n} OK</b></div>', unsafe_allow_html=True)
    w = stale_warning()
    if w:
        st.warning("Stale-data warning: " + w)


with side_head:
    st.markdown("### SENTINEL")
    st.caption("IT disruption → business impact")
    FIXTURE = any("TEST FIXTURE" in n for n in ds.notes)
    st.markdown(S.tag("TEST FIXTURE (not real data)" if FIXTURE else "LIVE public sources" if ds.mode == "live" else "LAPTOP database (read-only)"),
                unsafe_allow_html=True)
with st.sidebar:
    if st.button("Refresh data now", width="stretch"):
        get_dataset.clear(); st.session_state["retry_after"] = 0; st.rerun()

    # while a tab is open this fragment re-runs every 20 s; when the refresh window has changed it re-runs the whole app (new fetch)
    @st.fragment(run_every=20 if refresh_min else None)
    def refresh_watch():
        if refresh_min and refresh_slot(refresh_min) != st.session_state.get("slot_seen"):
            st.rerun()
        ok, n, bad = source_summary()
        nxt = next_refresh_at(refresh_min)
        left = "" if not nxt else f" · next in {max(0, int((nxt - datetime.now(timezone.utc)).total_seconds() // 60))} min"
        st.caption(f"Last refresh {ist(ds.fetched_at)}{left}")
        st.caption(f"Sources {ok}/{n} OK" + (f" · not OK: {', '.join(bad)}" if bad else ""))
        w = stale_warning()
        if w:
            st.warning(w)
    refresh_watch()
    st.divider()
    comps = [c["id"] for c in cfg["stack"]["components"]]
    sc = st.multiselect("What-if: mark components as failed (SCENARIO)", comps, default=st.session_state.scenario,
                        help="Simulates a failure to explore the cascade. Shown as SCENARIO, never as an observed incident.")
    if sc != st.session_state.scenario:
        st.session_state.scenario = sc; st.rerun()
    st.divider()
    st.caption(cfg["stack"]["meta"]["label"])


def common_banners():
    status_block()
    if any("TEST FIXTURE" in n for n in ds.notes):
        S.banner("TEST FIXTURE data (automated tests / screenshots) - not real observations.", warn=True)
    if cfg_errors:
        S.banner("Configuration invalid - fix before results are shown: " + "; ".join(cfg_errors), warn=True)
    if st.session_state.scenario:
        S.banner(f"SCENARIO active: {', '.join(st.session_state.scenario)} marked as failed by you. Results driven by them are what-if, "
                 "not observed.", warn=True)


def state_df(types):
    rows = [n for n in snap["nodes"] if n["type"] in types]
    return rows


# ------------------------------------------------------------------ twin figure
def twin_figure(h=520):
    cols = {"component": 0, "node": 1, "service": 2, "client": 3}
    pos, by_col = {}, {}
    for n in snap["nodes"]:
        by_col.setdefault(cols[n["type"]], []).append(n)
    for c, ns in by_col.items():
        ns.sort(key=lambda n: n["id"])
        for i, n in enumerate(ns):
            pos[n["id"]] = (c, 1 - (i + 0.5) / len(ns))
    fig = go.Figure()
    for n in graph.nodes.values():
        for d in n.deps:
            if d in pos and n.id in pos:
                hot = node_by_id[d]["state"] in IMPACTED | {"AT_RISK"}
                fig.add_trace(go.Scatter(x=[pos[d][0], pos[n.id][0]], y=[pos[d][1], pos[n.id][1]], mode="lines", hoverinfo="skip",
                                         line=dict(color=S.AMBER if hot else "#4A4A4A", width=2.2 if hot else 1), showlegend=False))
    for state, color in S.STATE_COLOR.items():
        ns = [n for n in snap["nodes"] if n["state"] == state]
        if not ns:
            continue
        fig.add_trace(go.Scatter(
            x=[pos[n["id"]][0] for n in ns], y=[pos[n["id"]][1] for n in ns], mode="markers+text", name=S.STATE_LABEL.get(state, state),
            marker=dict(size=[20 if n["type"] in ("service", "client") else 14 for n in ns], color=color, line=dict(color=S.BLACK, width=2),
                        symbol=["diamond" if n["classification"] == "scenario" else "circle" for n in ns]),
            text=[f"{n['name'][:30]}" for n in ns], textposition="middle right", textfont=dict(size=10),
            hovertext=[f"{n['name']}<br>{S.STATE_LABEL.get(n['state'], n['state'])} · {n['classification']}<br>{n.get('note') or ''}" for n in ns],
            hoverinfo="text"))
    fig.update_xaxes(visible=False, range=[-0.1, 4.25]); fig.update_yaxes(visible=False, range=[-0.02, 1.02])
    for c, label in enumerate(["Vendor components (live)", "Shared layers", "Business services", "Client projects"]):
        fig.add_annotation(x=c, y=1.06, text=label, showarrow=False, font=dict(color=S.SILVER, size=11), xanchor="left")
    return S.plotly_layout(fig, h)


# ------------------------------------------------------------------ pages
def page_today():
    S.header("Today", "What is disrupted for your stack right now, how much it matters, and what to do.")
    common_banners()
    if not snap:
        return
    clients = state_df(["client"]); services = state_df(["service"])
    imp_c = [c for c in clients if c["state"] in IMPACTED]; imp_s = [s for s in services if s["state"] in IMPACTED]
    healthy_src = int((ds.health.health == "OK").sum()); n_src = len(ds.health)
    k = st.columns(4)
    S.kpi(k[0], "Client projects impacted", f"{len(imp_c)} / {len(clients)}", f"{sum(c['state']=='AT_RISK' for c in clients)} at risk · {sum(c['state']=='UNKNOWN' for c in clients)} unknown")
    S.kpi(k[1], "Business services impacted", f"{len(imp_s)} / {len(services)}", f"{sum(s['state']=='AT_RISK' for s in services)} on redundancy")
    S.kpi(k[2], "Stack KEV CVEs added (30 d)", snap["summary"]["kev_added_30d"], f"{snap['summary']['kev_matches']} matches in total")
    S.kpi(k[3], "Sources healthy", f"{healthy_src} / {n_src}", "observed data freshness")
    st.write("")
    left, right = st.columns([1.35, 1])
    with left:
        st.markdown("#### Business Digital Twin")
        ctl1, ctl2 = st.columns([1.4, 1])
        names = {n["id"]: n["name"] for n in snap["nodes"]}
        focus = ctl1.selectbox("Focus a node (highlights its upstream and downstream path)", [None] + sorted(names, key=lambda i: names[i]),
                               format_func=lambda i: "none" if i is None else names[i], key="twin_focus")
        cam = ctl2.radio("Camera", list(V3.CAMERAS), horizontal=True, key="twin_cam")
        t3a, t3b, t2 = st.tabs(["3D digital twin", "3D radial architecture", "2D map"])
        with t3a:
            st.plotly_chart(V3.network_figure(snap, graph, V3.layered_positions(snap["nodes"], graph), focus, cam, 600), width="stretch",
                            config=PLOT3D, key="twin3d")
            st.caption("Interactive 3D: drag to rotate, scroll or pinch to zoom, hover for details, click a legend item to hide a state. "
                       "Four planes from bottom: vendor components, shared layers, services, clients; symbol = node type. When something is failing, use Replay propagation.")
        with t3b:
            st.plotly_chart(V3.network_figure(snap, graph, V3.ring_positions(snap["nodes"]), focus, cam, 600, radial=True), width="stretch",
                            config=PLOT3D, key="net3d")
            st.caption("The same dependency graph as concentric rings per layer (components outermost, shared layers in the centre). Symbols: circle = vendor component, square = shared layer, diamond = service, cross = client; * = SCENARIO.")
        with t2:
            st.plotly_chart(twin_figure(), width="stretch", config={"displayModeBar": False})
        st.caption("Amber lines = failing paths. Diamonds = SCENARIO. NO REPORTED ISSUE ≠ proven available. Colours are always paired with a text label.")
    with right:
        st.markdown("#### Top disruptions")
        rows = [s for s in snap["scores"] if s["item_type"] == "disruption"]
        if not rows:
            S.banner("No business service is degraded or at risk by current observed data.")
        for s in sorted(rows, key=lambda r: -(r["score"] or 0)):
            n = node_by_id[s["item_id"]]
            st.markdown(f"**{n['name']}** {S.chip(n['state'])} {S.tag(n['classification'])}<br>"
                        f"<span style='color:{S.MUTED}'>Impact score</span> <b>{s['score'] if s['score'] is not None else 'SUPPRESSED'}</b> "
                        f"(confidence {s['confidence']}) · causes: {', '.join(n['cause_leaves']) or '-'}", unsafe_allow_html=True)
        st.markdown("#### Action list")
        acts = []
        for d in snap["decisions"]:
            acts.append(("HIGH", f"{d['service']}: {d['reason']} Needs approval by {d['approval']['required_role'] or 'owner'}."
                         + (" (SCENARIO)" if d.get("scenario") else "")))
        acts += [(r["priority"], r["text"]) for r in snap["recommendations"]]
        order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
        for p, t in sorted(acts, key=lambda a: order.get(a[0], 3))[:8]:
            st.markdown(f"{S.chip({'HIGH':'CRITICAL','MEDIUM':'AT_RISK','LOW':'UNKNOWN'}[p]).replace('CRITICAL','HIGH').replace('AT RISK','MEDIUM').replace('UNKNOWN','LOW')} {t}", unsafe_allow_html=True)


def page_blast():
    S.header("Client Blast Radius", "Which clients and SLAs are exposed, through which dependency path. Edit the stack to see the effect.")
    common_banners()
    with st.expander("Edit stack (your configuration, session only)", expanded=False):
        services = [n["id"] for n in cfg["stack"]["nodes"] if n.get("type") == "service"]
        cdf = pd.DataFrame([{"id": c["id"], "name": c["name"], "depends_on": ", ".join(c["depends_on"]), "sla_restore_hours": c["sla_restore_hours"]}
                            for c in cfg["stack"]["clients"]])
        st.caption(f"depends_on: comma-separated services from {', '.join(services)}")
        ed = st.data_editor(cdf, num_rows="dynamic", width="stretch", key="clients_ed")
        modes = {}
        cc = st.columns(len([n for n in cfg["stack"]["nodes"] if n.get("type") != "service"]) or 1)
        for i, n in enumerate([n for n in cfg["stack"]["nodes"] if n.get("type") != "service"]):
            modes[n["id"]] = cc[i].selectbox(f"{n['name']}", ["ANY", "ALL"], index=0 if n["mode"] == "ANY" else 1,
                                             help="ANY = redundant (works if one path works); ALL = needs every dependency")
        if st.button("Apply stack changes", type="primary"):
            new = copy.deepcopy(cfg)
            new["stack"]["clients"] = [{"id": r.id, "name": r.name, "depends_on": [x.strip() for x in str(r.depends_on).split(",") if x.strip()],
                                        "sla_restore_hours": float(r.sla_restore_hours)} for r in ed.dropna(subset=["id"]).itertuples()]
            for n in new["stack"]["nodes"]:
                if n["id"] in modes:
                    n["mode"] = modes[n["id"]]
            _, errs = cfgmod.validate(new)
            if errs:
                st.error("Not applied: " + "; ".join(errs))
            else:
                st.session_state.cfg = new; st.rerun()
        if st.button("Reset to sample configuration"):
            del st.session_state["cfg"]; st.rerun()
    if not snap:
        return
    rows = snap["blast_radius"]
    with st.expander("3D cascade and client impact", expanded=True):
        cam = st.radio("Camera", list(V3.CAMERAS), horizontal=True, key="cas_cam")
        fig3, any_bad = V3.cascade_figure(snap, graph, V3.layered_positions(snap["nodes"], graph), rows, cam, 600)
        st.plotly_chart(fig3, width="stretch", config=PLOT3D, key="cas3d")
        st.caption("Amber edges show how a failing or at-risk component propagates up through shared layers and services to client projects; "
                   "stems rise to each client's SLA restore target. " + ("" if any_bad else "Nothing is failing now - use the What-if selector in the sidebar to see a cascade (labelled SCENARIO)."))
    if not rows:
        S.banner("No client project is impacted, at risk or unknown by current observed data.")
    for b in sorted(rows, key=lambda b: -["UNKNOWN", "AT_RISK", "DEGRADED", "CRITICAL"].index(b["state"]) if b["state"] in ["UNKNOWN", "AT_RISK", "DEGRADED", "CRITICAL"] else 0):
        with st.container(border=True):
            c1, c2, c3 = st.columns([2.2, 1, 1])
            c1.markdown(f"**{b['name']}** {S.chip(b['state'])} {S.tag(b['classification'])}<br>"
                        f"Services: {', '.join(b['affected_services']) or '-'} · root causes: {', '.join(b['root_causes']) or ', '.join(b['unknown_inputs']) or '-'}",
                        unsafe_allow_html=True)
            c2.metric("SLA restore target", f"{b['sla_restore_hours']} h")
            c3.metric("Hours to SLA breach", "UNKNOWN" if b["hours_to_sla_breach"] is None else f"{b['hours_to_sla_breach']:.1f} h")
            if b["paths"]:
                st.caption("Paths: " + " | ".join(" → ".join(p) for p in b["paths"][:4]))
            ex = [e for e in b.get("exposure", []) if e.get("inr") is not None]
            if ex:
                st.caption("Scenario exposure so far (example assumptions): " + "; ".join(f"{e['service']} {fmt_inr(e['inr'])}" for e in ex))
            if b.get("playbook"):
                ev = [e for l in b["root_causes"] for e in node_by_id[l]["evidence"] if e.get("type") == "incident"]
                facts = {"client": b["name"], "service": ", ".join(b["affected_services"]), "status": b["state"],
                         "vendor": ev[0]["vendor"] if ev else None, "incident_title": ev[0]["title"] if ev else None,
                         "source_url": ev[0]["url"] if ev else None, "started_ist": ist(ev[0]["started_at"]) if ev else None,
                         "action": "assessing options (see Counterfactual Decision Engine)", "update_no": 1,
                         "next_update_ist": (datetime.now(IST) + timedelta(minutes=b["playbook"]["update_every_min"])).strftime("%H:%M")}
                st.text_area("Client update draft (from live facts - review before sending)",
                             pbmod.render(cfg["playbooks"]["outage"][b["playbook"]["severity"]]["customer_message"], facts), height=150,
                             key=f"msg_{b['client']}")


def page_vulns():
    S.header("Vulnerabilities", "CISA KEV entries that match your stack's software, with CVSS, EPSS and the Patch Deadline Clock.")
    common_banners()
    km = ds.kev_matches.copy()
    if km.empty:
        S.banner("No KEV entry matches the configured software (or the KEV source is unavailable - see Data Health).", warn=True); return
    sc = {(s["item_id"], s["service_id"]): s for s in (snap["scores"] if snap else []) if s["item_type"] == "kev"}
    km["impact_score"] = [sc.get((r.cve_id, r.service_id), {}).get("score") for r in km.itertuples()]
    f1, f2, f3, f4 = st.columns(4)
    svc = f1.multiselect("Service", sorted(km.service_id.unique()))
    clk = f2.multiselect("Deadline status", ["OVERDUE", "DUE_7D", "DUE_14D", "OK", "UNKNOWN"])
    recent = f3.toggle("Added in last 30 days only")
    mincv = f4.slider("Min CVSS", 0.0, 10.0, 0.0, 0.5)
    x = km
    if svc: x = x[x.service_id.isin(svc)]
    if clk: x = x[x.clock_status.isin(clk)]
    if recent: x = x[pd.to_datetime(x.date_added) >= pd.Timestamp(NOW.date()) - pd.Timedelta(days=30)]
    if mincv: x = x[x.cvss_score.fillna(-1).astype(float) >= mincv]
    k = st.columns(4)
    S.kpi(k[0], "Matches shown", len(x)); S.kpi(k[1], "Past CISA due date", int((x.clock_status == "OVERDUE").sum()), "US federal deadline")
    S.kpi(k[2], "Known ransomware use", int((x.ransomware_use == "Known").sum())); S.kpi(k[3], "CVSS unknown", int(x.cvss_score.isna().sum()), "shown as UNKNOWN, not 0")
    st.write("")
    show = x.sort_values(["impact_score", "date_added"], ascending=[False, False])[
        ["cve_id", "service_id", "vendor_project", "product", "cvss_score", "epss_percentile", "ransomware_use", "date_added", "due_date", "days_left", "clock_status", "impact_score"]]
    show = show.copy()
    unk = lambda v, f: "UNKNOWN" if v is None or pd.isna(v) else f.format(float(v))
    show["cvss_score"] = show.cvss_score.map(lambda v: unk(v, "{:.1f}"))
    show["epss_percentile"] = show.epss_percentile.map(lambda v: unk(v, "{:.3f}"))
    show["impact_score"] = show.impact_score.map(lambda v: "SUPPRESSED" if v is None or pd.isna(v) else f"{float(v):.1f}")
    st.dataframe(show, width="stretch", hide_index=True, column_config={
        "cve_id": "CVE", "service_id": "Service", "vendor_project": "Vendor", "product": "Product", "cvss_score": "CVSS",
        "epss_percentile": "EPSS percentile", "ransomware_use": "Ransomware", "date_added": "Added", "due_date": "CISA due",
        "days_left": "Days left", "clock_status": "Deadline", "impact_score": "Impact score"})
    st.caption("SUPPRESSED = severity (CVSS) unknown, so no score is shown rather than a misleading low one.")
    st.caption("Past due = past the CISA KEV due date for US federal agencies; SENTINEL does not know your patch status. Weights: see docs/FORMULAS.md.")
    with st.expander("3D risk landscape (every point is one real KEV match)", expanded=False):
        cam = st.radio("Camera", list(V3.CAMERAS), horizontal=True, key="kev_cam")
        fig3, skipped = V3.kev_landscape(x, 540, cam)
        st.plotly_chart(fig3, width="stretch", config=PLOT3D, key="kev3d")
        st.caption("x = CVSS, y = EPSS percentile, z = days to the CISA due date (negative = past due). Respects the filters above. "
                   + (f"{skipped} match(es) with an UNKNOWN CVSS or EPSS value are not drawn (never plotted as 0)." if skipped else "All matches have CVSS and EPSS."))
    if not ds.kev_weekly.empty:
        w = ds.kev_weekly.tail(52)
        fig = go.Figure([go.Bar(x=w.week, y=w.added, name="KEV added per week", marker_color=S.WHITE),
                         go.Scatter(x=w.week, y=w.rolling_4w, name="rolling 4 weeks", line=dict(color=S.SILVER, dash="dash"))])
        st.plotly_chart(S.plotly_layout(fig.update_layout(title="CISA KEV additions (all vendors, last 52 weeks)"), 300), width="stretch")


def page_vendors():
    S.header("Vendor Trust", "Live status, incident history, MTTR - with the history window each number is based on.")
    common_banners()
    from sentinel_engine.pyanalytics import vendor_live_state
    t = ds.trust.copy()
    t["live"] = [vendor_live_state(v, ds.components, ds.facts, ok) for v, ok in zip(t.vendor_id, t.source_ok)]
    for r in t.sort_values("vendor_id").itertuples():
        with st.container(border=True):
            a, b, c, d, e = st.columns([1.6, 1, 1, 1, 1.6])
            a.markdown(f"**{r.name}** {S.chip(r.live)}", unsafe_allow_html=True)
            b.metric("Incidents (30 d)", r.incidents_30d); c.metric("Open now", r.open_now)
            d.markdown(f'<div class="s-kpi-l">MTTR median</div><div class="s-kpi-v" style="font-size:1.45rem">'
                       f'{"UNKNOWN" if pd.isna(r.mttr_median_hours) else f"{float(r.mttr_median_hours):.2f} h"}</div>'
                       f'<div class="s-kpi-s">{"" if pd.isna(r.mttr_p90_hours) else f"p90 {float(r.mttr_p90_hours):.1f} h"}</div>',
                       unsafe_allow_html=True)
            e.caption(f"{r.history_quality}<br>History: {ist(r.history_from)[:11]} → {ist(r.history_to)[:11]}<br>Uptime: UNKNOWN (no continuous history)",
                      unsafe_allow_html=True)
    if not ds.daily.empty:
        dd = ds.daily[pd.to_datetime(ds.daily.day) >= pd.Timestamp(NOW.date()) - pd.Timedelta(days=90)]
        fig = go.Figure([go.Scatter(x=g.day, y=g.rolling_30d, name=v, mode="lines", line=dict(color=S.MONO[i % 10], dash=S.DASH[i % 6]))
                         for i, (v, g) in enumerate(dd.groupby("vendor_id"))])
        t3, t2 = st.tabs(["3D incident surface", "2D rolling count"])
        with t3:
            cam = st.radio("Camera", list(V3.CAMERAS), horizontal=True, key="inc_cam")
            f3 = V3.incident_surface(ds.daily, 120, 520, cam)
            if f3 is not None:
                st.plotly_chart(f3, width="stretch", config=PLOT3D, key="inc3d")
            st.caption("Observed incidents only; each vendor's surface is limited to what its status API returns (see history windows above).")
        with t2:
            st.plotly_chart(S.plotly_layout(fig.update_layout(title="Rolling 30-day incident count (inside each vendor's history window)"), 320),
                            width="stretch")
    if not ds.severity_mix.empty:
        fig = go.Figure([go.Bar(x=g.vendor_id, y=g.pct_of_vendor, name=i, marker_color=S.MONO[k % 10]) for k, (i, g) in enumerate(ds.severity_mix.groupby("impact"))])
        st.plotly_chart(S.plotly_layout(fig.update_layout(barmode="stack", title="Severity mix (% of each vendor's incidents)"), 300), width="stretch")


def page_counterfactual():
    S.header("Counterfactual Decision Engine", "Wait, fall back or run partially? Ranked by transparent estimated cost - recommendation only, never executed.")
    common_banners()
    S.banner("All money is a <b>scenario estimate</b> from editable <b>example assumptions</b> (replace with your own). Currency: INR; "
             "USD inputs are converted with the dated rate shown.")
    a = cfg["assumptions"]
    services = sorted(set(a.get("exposure", {})) | set(a.get("options", {})))
    live_imp = [d["service"] for d in snap["decisions"]] if snap else []
    with_opts = [x for x in services if a.get("options", {}).get(x)]
    pre = next((x for x in live_imp if x in services), None) or (with_opts[0] if with_opts else services[0])
    svc = st.selectbox("Service", services, index=services.index(pre),
                       format_func=lambda x: f"{x}{' - live impact' if x in live_imp else ''}{'' if x in with_opts else ' (no options yet)'}")
    e = a["exposure"].get(svc, {"amount": 0, "currency": "INR", "affected_fraction": 0})
    c1, c2, c3, c4 = st.columns(4)
    amt = c1.number_input("Value at risk per hour", value=float(e["amount"]), min_value=0.0, step=1000.0)
    cur = c2.selectbox("Currency", ["INR", "USD", "EUR", "GBP"], index=["INR", "USD", "EUR", "GBP"].index(e["currency"]))
    frac = c3.slider("Affected fraction", 0.0, 1.0, float(e["affected_fraction"]), 0.05)
    live = next((d for d in snap["decisions"] if d["service"] == svc), None) if snap else None
    h0 = live["inputs"]["expected_remaining_hours"] if live else float(a["default_remaining_outage_hours"])
    hrs = c4.number_input("Expected remaining outage (h)", value=round(float(h0), 2), min_value=0.0, step=0.25,
                          help=(live["inputs"]["hours_basis"] if live else "user default assumption"))
    opts = a.get("options", {}).get(svc, [])
    odf = pd.DataFrame([{"id": o["id"], "name": o["name"], "activation_hours": o["activation_hours"], "residual_fraction": o["residual_fraction"],
                         "switching_cost": o["switching_cost"]["amount"], "currency": o["switching_cost"]["currency"], "feasible": o["feasible"],
                         "safety_ok": o["safety_ok"], "confidence": o["confidence"]} for o in opts])
    if odf.empty:
        st.caption("No fallback options configured for this service yet - add rows below (your assumptions).")
        odf = pd.DataFrame(columns=["id", "name", "activation_hours", "residual_fraction", "switching_cost", "currency", "feasible", "safety_ok", "confidence"])
    oed = st.data_editor(odf, width="stretch", hide_index=True, num_rows="dynamic", key=f"opt_{svc}", column_config={
        "currency": st.column_config.SelectboxColumn("currency", options=["INR", "USD", "EUR", "GBP"]),
        "residual_fraction": st.column_config.NumberColumn("residual fraction", min_value=0.0, max_value=1.0, step=0.05),
        "confidence": st.column_config.NumberColumn("confidence", min_value=0.0, max_value=1.0, step=0.05),
        "activation_hours": st.column_config.NumberColumn("activation (h)", min_value=0.0, step=0.25)})
    work = copy.deepcopy(cfg)
    work["assumptions"]["exposure"][svc] = {"amount": amt, "currency": cur, "affected_fraction": frac}
    base = {o["id"]: o for o in opts}
    work["assumptions"].setdefault("options", {})[svc] = [
        {**base.get(r.id, {}), "id": r.id, "name": r.name, "activation_hours": float(r.activation_hours), "residual_fraction": float(r.residual_fraction),
         "switching_cost": {"amount": float(r.switching_cost), "currency": r.currency}, "feasible": bool(r.feasible), "safety_ok": bool(r.safety_ok),
         "confidence": float(r.confidence)} for r in oed.dropna(subset=["id", "activation_hours", "residual_fraction", "switching_cost"]).itertuples()]
    d = engine.what_if(work, svc, hrs, ds.obs["fx"], "user input")
    if not d.get("ranking"):
        st.warning(d.get("status")); return
    fxi = d["hourly"].get("fx")
    st.caption(f"Hourly exposure {fmt_inr(d['inputs']['rate_inr_per_hour'])}/h after affected fraction"
               + (f" · rate {fxi['rate']} INR/{cur} on {fxi['date']} ({fxi['label']}, {fxi['source']})" if fxi else ""))
    rk = pd.DataFrame(d["ranking"])[["rank", "id", "name", "est_total_cost_inr", "break_even_hours", "confidence"]]
    rk["est_total_cost_inr"] = rk.est_total_cost_inr.map(fmt_inr)
    l, r = st.columns([1.1, 1])
    with l:
        st.markdown(f"#### Ranking {S.tag('scenario estimate')}", unsafe_allow_html=True)
        st.dataframe(rk, hide_index=True, width="stretch", column_config={
            "rank": "Rank", "id": "Option", "name": "Description", "est_total_cost_inr": "Est. total cost (INR)",
            "break_even_hours": st.column_config.NumberColumn("Break-even (h)", format="%.2f"), "confidence": "Confidence"})
        st.info(d["reason"])
        if d["excluded"]:
            st.caption("Excluded: " + "; ".join(f"{x['id']} ({x['reason']})" for x in d["excluded"]))
        st.markdown("**Robust to ±50% changes?** " + ("Yes" if d["robust"] else "No - see sensitivity"))
    from sentinel_engine import counterfactual as cf
    with r:
        hs = [i * max(hrs * 2, 2) / 40 for i in range(41)]
        rate = d["inputs"]["rate_inr_per_hour"]
        fig = go.Figure()
        for o in [{"id": "wait"}] + [x for x in work["assumptions"]["options"][svc] if x["feasible"] and x["safety_ok"]]:
            if o["id"] != "wait":
                o = {**o, "switching_cost_inr": to_inr(o["switching_cost"]["amount"], o["switching_cost"]["currency"], ds.obs["fx"])["inr"]}
                if o["switching_cost_inr"] is None:
                    continue
            k = len(fig.data)
            fig.add_trace(go.Scatter(x=hs, y=[cf._cost(o, rate, h) for h in hs], name=o["id"], mode="lines", line=dict(color=S.MONO[k % 10], dash=S.DASH[k % 6])))
        fig.add_vline(x=hrs, line_dash="dot", line_color=S.SILVER, annotation_text="expected")
        st.plotly_chart(S.plotly_layout(fig.update_layout(title="Estimated cost vs outage length (INR)", xaxis_title="hours"), 330), width="stretch")
    with st.expander("3D decision comparison (scenario estimate)", expanded=True):
        cam = st.radio("Camera", list(V3.CAMERAS), horizontal=True, key="dec_cam")
        live_opts = []
        for o in work["assumptions"]["options"][svc]:
            if not (o["feasible"] and o["safety_ok"]):
                continue
            inr = to_inr(o["switching_cost"]["amount"], o["switching_cost"]["currency"], ds.obs["fx"])["inr"]
            if inr is not None:
                live_opts.append({**o, "switching_cost_inr": inr})
        base_rate = d["inputs"]["rate_inr_per_hour"] / frac if frac else 0
        st.plotly_chart(V3.exposure_surface(cf._cost, live_opts, base_rate, hrs, frac, 540, cam), width="stretch", config=PLOT3D, key="dec3d")
        st.caption("Where a fallback surface lies below the white wait plane, that option is cheaper for that outage length and affected fraction. "
                   "All figures are scenario estimates from your example assumptions - not observed losses.")
    with st.expander("Sensitivity (each assumption ×0.5 and ×1.5)"):
        st.dataframe(pd.DataFrame(d["sensitivity"]), hide_index=True, width="stretch")
    with st.expander("Record human approval (SENTINEL never executes the action)"):
        top = d["ranking"][0]
        who = st.text_input("Approver name"); role = st.text_input("Approver role", d["approval"]["required_role"] or "")
        st.write("Rollback steps:", d["approval"]["rollback"] or ["-"])
        rec = {"service": svc, "option": top["id"], "approved_by": who, "role": role, "at": datetime.now(IST).isoformat(),
               "estimate_inr": top["est_total_cost_inr"], "label": "scenario estimate", "inputs": d["inputs"], "rollback": d["approval"]["rollback"]}
        st.download_button("Download decision record (JSON)", json.dumps(rec, indent=1, default=str), f"decision_{svc}.json",
                           disabled=not who.strip())


def page_sla():
    S.header("SLA Recovery", "Service-credit eligibility from officially published SLA terms. Observed downtime is a public-feed proxy, not the vendor's measurement.")
    common_banners()
    ents = cfg["sla"]["entries"]
    pub = [e for e in ents if e.get("status") == "PUBLISHED"]
    e = next(x for x in ents if x["id"] == st.selectbox("SLA", [x["id"] for x in pub] + [x["id"] for x in ents if x not in pub],
                                                        format_func=lambda i: next(f"{x['service']} [{x['status']}]" for x in ents if x["id"] == i)))
    if e.get("status") != "PUBLISHED":
        S.banner(f"UNKNOWN - {e.get('note', 'no officially published terms')}", warn=True); return
    c1, c2, c3 = st.columns(3)
    months = [(NOW.year, NOW.month), (NOW.year - 1, 12) if NOW.month == 1 else (NOW.year, NOW.month - 1)]
    y, m = c1.selectbox("Month", months, format_func=lambda t: f"{t[0]}-{t[1]:02d}")
    sp = cfg["assumptions"].get("contract_spend", {}).get(e["id"], {"amount": 0, "currency": "USD"})
    amt = c2.number_input("Monthly spend on this service", value=float(sp["amount"]), min_value=0.0, help="example assumption - enter your bill")
    cur = c3.selectbox("Currency", ["USD", "INR", "EUR", "GBP"], index=["USD", "INR", "EUR", "GBP"].index(sp["currency"]))
    hist = [i for i in ds.obs["history"] if i["vendor_id"] == e["vendor"]
            and any(p.lower() in ((i.get("title") or "") + " " + str(i.get("incident_id"))).lower() for p in e.get("match", []))]
    can_observe = e["vendor"] != "aws" and all(i.get("resolved_at") for i in hist) and ds.obs["fresh"].get(e["vendor"])
    basis = st.radio("Downtime basis", (["observed (public feed)"] if can_observe else []) + ["enter minutes myself"], horizontal=True)
    if basis.startswith("observed"):
        r = slamod.sla_credit(e, y, m, {"amount": amt, "currency": cur}, ds.obs["fx"],
                              intervals=[(i["started_at"], i["resolved_at"]) for i in hist],
                              evidence=[{"incident_id": i["incident_id"], "title": i.get("title"), "start": str(i["started_at"]),
                                         "end": str(i.get("resolved_at")), "url": i.get("url")} for i in hist])
    else:
        if not can_observe:
            st.caption("Observed downtime is UNKNOWN for this vendor/month (no start/end times or source not fresh).")
        mins = st.number_input("Downtime minutes in the month (from your monitoring)", min_value=0.0, value=0.0, step=10.0)
        r = slamod.sla_credit(e, y, m, {"amount": amt, "currency": cur}, ds.obs["fx"], user_downtime_min=mins)
    k = st.columns(4)
    S.kpi(k[0], "Monthly uptime", f"{r['uptime_pct']:.4f} %", f"commitment {r['commitment_pct']} %")
    S.kpi(k[1], "Credit tier", f"{r['credit_pct']} %", r["eligibility"])
    ec = r["estimated_credit"]
    S.kpi(k[2], "Estimated credit", fmt_inr(ec["inr"]), f"{ec['original_amount']} {ec['original_currency']} · scenario estimate")
    S.kpi(k[3], "Claim by", r["claim_deadline"] or "UNKNOWN", r["claim_rule"])
    st.write("")
    st.caption(f"Downtime basis: {r['downtime_basis']} · {r['downtime_minutes']} min. Terms: {e['source_url']} (dated {e.get('terms_dated')}). "
               + (f"Rate: {ec['fx']['rate']} on {ec['fx']['date']} ({ec['fx']['label']})." if ec.get("fx") else ""))
    st.markdown("**Claim must include:** " + "; ".join(r["claim_must_include"]))
    for n in r["notes"]:
        st.caption(n)
    ev = pd.DataFrame(r["evidence_pack"])
    st.dataframe(ev if not ev.empty else pd.DataFrame([{"evidence": "no matching incidents in the feed for this month"}]), hide_index=True, width="stretch")
    st.download_button("Download evidence pack (JSON)", json.dumps(r, indent=1, default=str), f"sla_evidence_{e['id']}_{y}-{m:02d}.json")


def page_playbook():
    S.header("Incident Playbook", "Escalation matrix, client message and post-mortem checklist by category and severity.")
    common_banners()
    pbs = cfg["playbooks"]
    c1, c2 = st.columns(2)
    cat = c1.selectbox("Category", list(pbs))
    sev = c2.selectbox("Severity", list(pbs[cat]))
    p = pbs[cat][sev]
    l, r = st.columns([1, 1.2])
    with l:
        st.markdown("#### Escalation matrix")
        st.dataframe(pd.DataFrame(p["escalation"]).rename(columns={"within_min": "within (min)"}), hide_index=True, width="stretch")
        if "postmortem" in p:
            st.markdown("#### Post-mortem checklist")
            for i in p["postmortem"]:
                st.checkbox(i, key=f"pm_{cat}_{sev}_{i}")
        if "actions" in p:
            st.markdown("#### Actions")
            for i in p["actions"]:
                st.markdown(f"- {i}")
    with r:
        if "customer_message" in p:
            st.markdown("#### Client message template")
            st.code(p["customer_message"], language=None)
        st.markdown("#### Preventive recommendations (live)")
        for x in (snap["recommendations"] if snap else []):
            st.markdown(f"{S.chip({'HIGH':'CRITICAL','MEDIUM':'AT_RISK','LOW':'UNKNOWN'}[x['priority']])} {x['text']}", unsafe_allow_html=True)


def page_health():
    S.header("Data Health", "Per-source freshness, row counts and errors. Unknown is never shown as zero or healthy.")
    for n in ds.notes:
        S.banner(n)
    h = ds.health.copy()
    show = h[[c for c in ["source_id", "vendor_id", "health", "last_success_at", "rows", "error", "note", "minutes_since_success", "ms"] if c in h.columns]]
    st.dataframe(show, hide_index=True, width="stretch")
    q = ds.facts[ds.facts.duration_basis.astype(str).str.startswith("UNKNOWN")] if not ds.facts.empty else pd.DataFrame()
    st.markdown("#### Quarantined incident timings")
    st.caption("Source timestamps that cannot give a duration (e.g. resolved before published). Excluded from MTTR, never negative.")
    st.dataframe(q[["vendor_id", "incident_id", "title", "start_basis", "duration_basis"]] if not q.empty else pd.DataFrame([{"status": "none"}]),
                 hide_index=True, width="stretch")
    st.markdown("#### Exchange rates in use")
    st.dataframe(pd.DataFrame([{"base": f.base, "INR per unit": f.rate, "date": f.rate_date, "source": f.source, "official RBI/FBIL": f.official}
                               for f in ds.fx]), hide_index=True, width="stretch")
    st.markdown("#### Method and limitations")
    st.markdown("""
- **Observed** data comes only from public sources (CISA KEV, NVD, FIRST EPSS, vendor status pages, AWS/Azure/GCP feeds, FBIL via RBI).
- **Assumptions** (stack, client SLAs, money) are a labelled sample - replace with your own. **Scenario** = your what-if.
- *No reported issue* is not proof of availability. Uptime % is UNKNOWN until continuous observation history exists.
- AWS feed has no start/end times → AWS downtime UNKNOWN unless entered. Azure SLA tiers not verified → UNKNOWN.
- Source count: the public cloud app runs 15 live adapters; the laptop database path shows 16 because it also stores `nvd_recent` (incremental NVD change feed that fills the local vulnerability table; no cloud page needs it).
- **Refresh:** while a browser tab is open this app re-fetches the public sources at the interval chosen in the sidebar (default 30 min, minimum 5 min; one fetch per window for all visitors; a failed refresh keeps the previous snapshot and shows a warning). When nobody has the app open, Streamlit Cloud runs nothing. Continuous background ingestion exists only on the laptop (Task Scheduler every 15 min into PostgreSQL, read by Power BI with its own 1-minute automatic page refresh).
- 3D views are real interactive Plotly 3D scenes drawn from observed data, the labelled sample stack or your what-if inputs; nothing is invented to fill them.
- Formulas: `docs/FORMULAS.md`. Hand checks: `docs/HAND_CHECKS.md`.""")


import os as _os
_default = _os.environ.get("SENTINEL_TEST_PAGE", "today")   # tests only: choose the page to render
pages = [st.Page(page_today, title="Today", icon=":material/dashboard:", url_path="today", default=_default == "today"),
         st.Page(page_blast, title="Client Blast Radius", icon=":material/hub:", url_path="blast-radius", default=_default == "blast-radius"),
         st.Page(page_vulns, title="Vulnerabilities", icon=":material/bug_report:", url_path="vulnerabilities", default=_default == "vulnerabilities"),
         st.Page(page_vendors, title="Vendor Trust", icon=":material/apartment:", url_path="vendor-trust", default=_default == "vendor-trust"),
         st.Page(page_counterfactual, title="Counterfactual Decision Engine", icon=":material/balance:", url_path="decision-engine", default=_default == "decision-engine"),
         st.Page(page_sla, title="SLA Recovery", icon=":material/receipt_long:", url_path="sla-recovery", default=_default == "sla-recovery"),
         st.Page(page_playbook, title="Incident Playbook", icon=":material/menu_book:", url_path="playbook", default=_default == "playbook"),
         st.Page(page_health, title="Data Health", icon=":material/monitor_heart:", url_path="data-health", default=_default == "data-health")]
st.navigation(pages).run()
