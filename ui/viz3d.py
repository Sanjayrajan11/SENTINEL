"""Genuine interactive 3D views (Plotly Scatter3d / Surface). Drag = rotate, wheel / pinch = zoom, hover = details, legend click =
show/hide a state, and a 'focus' selector highlights the upstream and downstream path of one node. Only observed data, the labelled
sample stack and user what-if inputs are drawn - no invented points. Every figure carries its own honesty label in the UI."""
import math
import numpy as np
import plotly.graph_objects as go
from . import style as S

LAYER_Z = {"component": 0.0, "node": 1.0, "service": 2.0, "client": 3.0}
LAYER_NAME = {"component": "Vendor components (live)", "node": "Shared layers", "service": "Business services", "client": "Client projects"}
LAYER_R = {"component": 3.2, "node": 1.7, "service": 2.4, "client": 3.0}
HEALTHY_LIKE = {"HEALTHY", "NO_REPORTED_ISSUE"}
HOT = {"DEGRADED", "CRITICAL", "AT_RISK"}
CAMERAS = {"Isometric": dict(eye=dict(x=0.8, y=-1.9, z=1.0)), "Top": dict(eye=dict(x=0.01, y=-0.01, z=2.7)),
           "Front": dict(eye=dict(x=0.0, y=-2.6, z=0.25)), "Side": dict(eye=dict(x=2.6, y=0.0, z=0.35))}


LAYER_ORDER = ["component", "node", "service", "client"]
LAYER_GAP = 2.6


def ring_positions(nodes):
    """One horizontal ring per layer (used by the radial architecture view and as the seed for the force layout)."""
    by = {}
    for n in nodes:
        by.setdefault(n["type"], []).append(n)
    pos = {}
    for t, ns in by.items():
        ns.sort(key=lambda n: n["id"])
        r = LAYER_R.get(t, 2.0)
        for i, n in enumerate(ns):
            a = 2 * math.pi * i / max(len(ns), 1) + (0.0 if t != "service" else math.pi / len(ns))
            pos[n["id"]] = np.array([r * math.cos(a), r * math.sin(a), LAYER_Z.get(t, 1.0)])
    return pos


def layered_positions(nodes, graph=None):
    """Structured architecture layout: four stacked planes (components > shared layers > services > clients). Inside a plane nodes sit on
    a line (two staggered rows when crowded). With a graph, each upper layer is ordered by the mean x of what it depends on, which keeps
    dependency lines short and uncrossed. Deterministic; z = layer."""
    by = {t: sorted([n for n in nodes if n["type"] == t], key=lambda n: n["name"]) for t in LAYER_ORDER}
    pos, xs = {}, {}
    for t in LAYER_ORDER:
        ns = by[t]
        if graph is not None and t != "component":
            def bary(n):
                deps = [xs[d] for d in getattr(graph.nodes.get(n["id"]), "deps", []) if d in xs]
                return (sum(deps) / len(deps)) if deps else 0.0
            ns = sorted(ns, key=lambda n: (bary(n), n["name"]))
        k = len(ns)
        spacing = 1.0 if t == "component" else 2.2 if t == "node" else 2.0 if t == "service" else 3.0
        for i, n in enumerate(ns):
            x = (i - (k - 1) / 2) * spacing
            y = 0.0 if k <= 6 else (0.8 if i % 2 else -0.8)
            pos[n["id"]] = np.array([x, y, LAYER_Z[t] * LAYER_GAP])
            xs[n["id"]] = x
    for n in nodes:                                    # any unexpected node type goes on its own height
        if n["id"] not in pos:
            pos[n["id"]] = np.array([0.0, 0.0, 1.5 * LAYER_GAP])
    return pos


def force_positions(nodes, graph, iters=160, seed=7):
    """3D force-directed (Fruchterman-Reingold) layout of the dependency network, seeded from the layered layout so it is stable."""
    ids = [n["id"] for n in nodes]
    idx = {i: k for k, i in enumerate(ids)}
    base = ring_positions(nodes)
    rng = np.random.default_rng(seed)
    P = np.array([base[i] + rng.normal(0, 0.25, 3) for i in ids])
    edges = [(idx[d], idx[n.id]) for n in graph.nodes.values() for d in n.deps if d in idx and n.id in idx]
    k = 1.5
    for it in range(iters):
        D = P[:, None, :] - P[None, :, :]
        dist = np.linalg.norm(D, axis=2) + 1e-6
        F = (k * k / dist ** 2)[:, :, None] * D
        disp = F.sum(axis=1)
        for a, b in edges:
            d = P[a] - P[b]; L = np.linalg.norm(d) + 1e-6
            f = d / L * (L * L / k) * 0.06
            disp[a] -= f; disp[b] += f
        disp[:, 2] += (np.array([LAYER_Z.get(n["type"], 1.0) for n in nodes]) * 1.3 - P[:, 2]) * 0.05     # keep a readable vertical order
        step = 0.35 * (1 - it / iters) + 0.02
        L = np.linalg.norm(disp, axis=1)[:, None] + 1e-6
        P += disp / L * np.minimum(L, step)
    P -= P.mean(axis=0)
    return {i: P[idx[i]] for i in ids}


def related(graph, focus):
    """Upstream (what it depends on) and downstream (what depends on it) node ids of `focus`, plus itself."""
    if not focus or focus not in graph.nodes:
        return set()
    up, stack = set(), [focus]
    while stack:
        for d in graph.nodes[stack.pop()].deps:
            if d in graph.nodes and d not in up:
                up.add(d); stack.append(d)
    kids = {}
    for n in graph.nodes.values():
        for d in n.deps:
            kids.setdefault(d, []).append(n.id)
    down, stack = set(), [focus]
    while stack:
        for c in kids.get(stack.pop(), []):
            if c not in down:
                down.add(c); stack.append(c)
    return up | down | {focus}


def _rgba(hex_, a):
    h = hex_.lstrip("#")
    return "rgba(%d,%d,%d,%.2f)" % (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def _edge_trace(segs, color, width, name, opacity=1.0, show=False):
    xs, ys, zs = [], [], []
    for a, b in segs:
        xs += [a[0], b[0], None]; ys += [a[1], b[1], None]; zs += [a[2], b[2], None]
    return go.Scatter3d(x=xs, y=ys, z=zs, mode="lines", line=dict(color=color, width=width), opacity=opacity, hoverinfo="skip",
                        name=name, showlegend=show)


def _scene(camera, height, zlabels=None):
    ax = dict(visible=False, showbackground=False)
    return dict(xaxis=ax, yaxis=ax, zaxis=ax, bgcolor=S.CARD, aspectmode="manual", aspectratio=dict(x=2.3, y=0.9, z=1.1), camera=CAMERAS.get(camera, CAMERAS["Isometric"]))


SYMBOL = {"component": "circle", "node": "square", "service": "diamond", "client": "cross"}
SIZE = {"component": 7, "node": 8, "service": 10, "client": 11}


def _planes(pos, nodes, radial=False):
    """Translucent layer planes with a left-hand layer label - the visual skeleton of the architecture."""
    traces = []
    if not nodes:
        return traces
    xs = [p[0] for p in pos.values()]; ys = [p[1] for p in pos.values()]
    x0, x1 = min(xs) - 1.2, max(xs) + 1.2
    y0, y1 = min(ys) - 1.3, max(ys) + 1.3
    for t in LAYER_ORDER:
        if not any(n["type"] == t for n in nodes):
            continue
        z = next(pos[n["id"]][2] for n in nodes if n["type"] == t)
        if radial:
            r = LAYER_R[t]; th = np.linspace(0, 2 * math.pi, 90)
            traces.append(go.Scatter3d(x=r * np.cos(th), y=r * np.sin(th), z=[z] * 90, mode="lines", line=dict(color="#3A3A3A", width=3), hoverinfo="skip", showlegend=False))
            lx, ly = -r - 0.2, 0
        else:
            traces.append(go.Mesh3d(x=[x0, x1, x1, x0], y=[y0, y0, y1, y1], z=[z] * 4, i=[0, 0], j=[1, 2], k=[2, 3], color="#FFFFFF", opacity=0.045,
                                    hoverinfo="skip", showlegend=False, flatshading=True))
            traces.append(go.Scatter3d(x=[x0, x1, x1, x0, x0], y=[y0, y0, y1, y1, y0], z=[z] * 5, mode="lines", line=dict(color="#3A3A3A", width=2),
                                       hoverinfo="skip", showlegend=False))
            lx, ly = x0, y0
        traces.append(go.Scatter3d(x=[lx], y=[ly], z=[z], mode="text", text=[LAYER_NAME[t].upper()], textposition="middle left",
                                   textfont=dict(size=10, color=S.SILVER), hoverinfo="skip", showlegend=False))
    return traces


def network_figure(snap, graph, pos, focus=None, camera="Isometric", height=560, title=None, radial=False, animate=True):
    """Nodes coloured by observed/scenario state (text label as well as colour); symbol = node type; edges amber along failing paths,
    white along the focus path. With failing paths an animation button replays how the disruption propagates layer by layer."""
    nodes = snap["nodes"]
    by_id = {n["id"]: n for n in nodes}
    layer_of = {n["id"]: LAYER_ORDER.index(n["type"]) if n["type"] in LAYER_ORDER else 1 for n in nodes}
    rel = related(graph, focus)
    fig = go.Figure()
    for t in _planes(pos, nodes, radial):
        fig.add_trace(t)
    normal, hot, foc = [], [], []
    for n in graph.nodes.values():
        for d in n.deps:
            if d in pos and n.id in pos:
                seg = (pos[d], pos[n.id], layer_of.get(n.id, 1))
                if rel and d in rel and n.id in rel:
                    foc.append(seg)
                elif by_id[d]["state"] in HOT:
                    hot.append(seg)
                else:
                    normal.append(seg)
    dim = 0.16 if rel else 0.5
    fig.add_trace(_edge_trace([s[:2] for s in normal], "#7A7A7A", 2, "dependency", dim))
    hot_idx = None
    if hot:
        hot_idx = len(fig.data)
        fig.add_trace(_edge_trace([s[:2] for s in hot], S.AMBER, 6, "failing path", 1.0, True))
    if foc:
        fig.add_trace(_edge_trace([s[:2] for s in foc], S.WHITE, 5, "selected path", 1.0, True))
    for state, color in S.STATE_COLOR.items():
        ns = [n for n in nodes if n["state"] == state and n["id"] in pos]
        if not ns:
            continue
        faded = [bool(rel) and n["id"] not in rel for n in ns]
        scen = [n["classification"] == "scenario" for n in ns]
        fig.add_trace(go.Scatter3d(
            x=[pos[n["id"]][0] for n in ns], y=[pos[n["id"]][1] for n in ns], z=[pos[n["id"]][2] for n in ns],
            mode="markers+text", name=S.STATE_LABEL.get(state, state),
            marker=dict(size=[SIZE.get(n["type"], 8) + (3 if sc else 0) for n, sc in zip(ns, scen)], color=[_rgba(color, 0.2 if f else 1.0) for f in faded],
                        symbol=[SYMBOL.get(n["type"], "circle") for n in ns],
                        line=dict(color=S.BLACK, width=1)),
            text=[("" if f else n["name"].split(" (")[0][:20] + (" *" if sc else "")) for n, f, sc in zip(ns, faded, scen)],
            textposition=["top center" if pos[n["id"]][1] >= 0 else "bottom center" for n in ns], textfont=dict(size=9, color=S.WHITE),
            hovertext=[f"<b>{n['name']}</b><br>{LAYER_NAME.get(n['type'], n['type'])}<br>{S.STATE_LABEL.get(n['state'], n['state'])} · "
                       f"{n['classification']}{' (SCENARIO)' if sc else ''}<br>dependency depth {n.get('depth', '-')}<br>{n.get('note') or ''}" for n, sc in zip(ns, scen)],
            hoverinfo="text"))
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=34 if title else 0, b=0), paper_bgcolor=S.CARD, scene=_scene(camera, height),
                      legend=dict(orientation="h", y=-0.02, font=dict(color=S.SILVER, size=11)), font=dict(color=S.WHITE, family="Inter, Segoe UI, sans-serif"),
                      title=dict(text=title or "", font=dict(size=14, color=S.WHITE)), uirevision="keep")
    if animate and hot_idx is not None:
        frames = []
        for k in range(1, 4):            # edges whose target layer <= k : component->shared, ->service, ->client
            segs = [s[:2] for s in hot if s[2] <= k]
            xs, ys, zs = [], [], []
            for a, b in segs:
                xs += [a[0], b[0], None]; ys += [a[1], b[1], None]; zs += [a[2], b[2], None]
            frames.append(go.Frame(name=f"L{k}", data=[go.Scatter3d(x=xs, y=ys, z=zs)], traces=[hot_idx]))
        fig.frames = frames
        btn = dict(bgcolor="#1C1C1C", bordercolor="#333333", font=dict(color="#FFFFFF"))
        fig.update_layout(updatemenus=[dict(type="buttons", direction="left", active=-1, x=0.0, y=1.0, xanchor="left", yanchor="top", pad=dict(t=4, l=4), **btn, buttons=[
            dict(label="Replay propagation", method="animate", args=[["L1", "L2", "L3"], dict(frame=dict(duration=900, redraw=True), transition=dict(duration=0), fromcurrent=False)]),
            dict(label="Show full path", method="animate", args=[["L3"], dict(frame=dict(duration=0, redraw=True), mode="immediate")])])])
    return fig


def cascade_figure(snap, graph, pos, blast_rows, camera="Isometric", height=560):
    """Cascade and client impact: failing / unknown paths in amber-red; each client has a vertical stem whose height is its SLA restore target."""
    nodes = snap["nodes"]
    by_id = {n["id"]: n for n in nodes}
    bad = {n["id"] for n in nodes if n["state"] not in HEALTHY_LIKE}
    fig = network_figure(snap, graph, pos, None, camera, height)
    sla = {r["client"]: r.get("sla_restore_hours") for r in blast_rows}
    clients = [n for n in nodes if n["type"] == "client"]
    if clients:
        smax = max([v for v in sla.values() if v] or [1])
        for n in clients:
            p = pos[n["id"]]
            hrs = sla.get(n["id"])
            if hrs is None:
                continue
            top = p + np.array([0, 0, 0.35 + 1.1 * hrs / smax])
            c = S.STATE_COLOR.get(n["state"], S.SILVER)
            fig.add_trace(go.Scatter3d(x=[p[0], top[0]], y=[p[1], top[1]], z=[p[2], top[2]], mode="lines+markers+text",
                                       line=dict(color=c, width=7), marker=dict(size=[0, 6], color=c, symbol="square"),
                                       text=["", f"SLA {hrs:g} h"], textposition="top center", textfont=dict(size=10, color=S.WHITE),
                                       hovertext=["", f"<b>{n['name']}</b><br>{S.STATE_LABEL.get(n['state'], n['state'])}<br>SLA restore target {hrs:g} h"],
                                       hoverinfo="text", showlegend=False))
    fig.update_layout(title=dict(text="Cascade: stem height = client SLA restore target (hours)", font=dict(size=13, color=S.WHITE)),
                      margin=dict(l=0, r=0, t=34, b=0))
    return fig, bool(bad)


def kev_landscape(km, height=560, camera="Isometric"):
    """Each point is one real KEV match: x = CVSS, y = EPSS percentile, z = days to the CISA due date (negative = past due)."""
    import pandas as pd
    d = km.copy()
    d["cvss_score"] = pd.to_numeric(d["cvss_score"], errors="coerce"); d["epss_percentile"] = pd.to_numeric(d["epss_percentile"], errors="coerce")
    d["days_left"] = pd.to_numeric(d["days_left"], errors="coerce")
    ok = d.dropna(subset=["cvss_score", "epss_percentile", "days_left"])
    skipped = len(d) - len(ok)
    fig = go.Figure()
    order = ["OVERDUE", "DUE_7D", "DUE_14D", "OK"]
    for st_ in order:
        g = ok[ok.clock_status == st_]
        if g.empty:
            continue
        fig.add_trace(go.Scatter3d(
            x=g.cvss_score, y=g.epss_percentile, z=g.days_left, mode="markers", name=S.STATE_LABEL.get(st_, st_ if st_ != "OK" else "DUE LATER"),
            marker=dict(size=[8 if r == "Known" else 4.5 for r in g.ransomware_use], opacity=0.85, color=S.STATE_COLOR.get(st_, S.GREEN),
                        line=dict(color=S.BLACK, width=0.5)),
            hovertext=[f"<b>{r.cve_id}</b><br>{r.vendor_project} {r.product}<br>service {r.service_id}<br>CVSS {r.cvss_score:.1f} · EPSS pct {r.epss_percentile:.3f}"
                       f"<br>due {r.due_date} ({int(r.days_left)} d)<br>ransomware: {r.ransomware_use}" for r in g.itertuples()], hoverinfo="text"))
    ax = dict(backgroundcolor=S.CARD, gridcolor=S.BORDER, zerolinecolor=S.BORDER, color=S.SILVER, showbackground=True)
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=34, b=0), paper_bgcolor=S.CARD, font=dict(color=S.WHITE, family="Inter, Segoe UI, sans-serif"),
                      title=dict(text="KEV risk landscape - big marker = known ransomware use", font=dict(size=13, color=S.WHITE)),
                      legend=dict(orientation="h", y=-0.02, font=dict(color=S.SILVER, size=11)), uirevision="keep",
                      scene=dict(xaxis=dict(title="CVSS", **ax), yaxis=dict(title="EPSS percentile", **ax), zaxis=dict(title="days to CISA due", **ax),
                                 bgcolor=S.CARD, camera=CAMERAS[camera]))
    return fig, skipped


def incident_surface(daily, days=120, height=520, camera="Isometric"):
    """Surface of the observed rolling 30-day incident count: vendors on one axis, time on the other."""
    import pandas as pd
    d = daily.copy()
    d["day"] = pd.to_datetime(d["day"])
    d = d[d.day >= d.day.max() - pd.Timedelta(days=days)]
    pv = d.pivot_table(index="vendor_id", columns="day", values="rolling_30d", aggfunc="max").fillna(0)
    if pv.empty:
        return None
    fig = go.Figure(go.Surface(z=pv.values, x=list(pv.columns), y=list(range(len(pv.index))), colorscale=[[0, "#1C1C1C"], [0.5, "#7A7A7A"], [1, "#FFFFFF"]],
                               contours=dict(z=dict(show=True, color="#333333")), colorbar=dict(title="incidents / 30 d", tickfont=dict(color=S.SILVER)),
                               hovertemplate="vendor %{customdata}<br>%{x|%d %b %Y}<br>%{z} incidents in 30 d<extra></extra>",
                               customdata=[[v] * pv.shape[1] for v in pv.index]))
    ax = dict(backgroundcolor=S.CARD, gridcolor=S.BORDER, color=S.SILVER, showbackground=True)
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=34, b=0), paper_bgcolor=S.CARD, font=dict(color=S.WHITE, family="Inter, Segoe UI, sans-serif"),
                      title=dict(text="Observed rolling 30-day incidents (inside each vendor's history window)", font=dict(size=13, color=S.WHITE)),
                      scene=dict(xaxis=dict(title="date", **ax), yaxis=dict(title="", tickmode="array", tickvals=list(range(len(pv.index))),
                                                                          ticktext=list(pv.index), **ax),
                                 zaxis=dict(title="incidents / 30 d", **ax), bgcolor=S.CARD, camera=CAMERAS[camera]), uirevision="keep")
    return fig


def exposure_surface(cost_fn, options, base_rate, hours, frac, height=560, camera="Isometric"):
    """Decision comparison in 3D: x = outage hours, y = affected fraction, z = estimated total cost (INR). Wait is a plane; each feasible,
    safe fallback is its own surface. Where a fallback surface lies below the wait surface it is cheaper. All inputs are user assumptions."""
    hs = np.linspace(0, max(hours * 2, 2), 26)
    fs = np.linspace(0.1, 1.0, 19)
    H, F = np.meshgrid(hs, fs)
    fig = go.Figure()
    shades = ["#B3B3B3", "#7A7A7A", "#D4D4D4", "#5C5C5C"]
    wait = np.vectorize(lambda h, f: cost_fn({"id": "wait"}, base_rate * f, h))(H, F)
    fig.add_trace(go.Surface(x=H, y=F, z=wait, name="wait", showscale=False, opacity=0.75, colorscale=[[0, "#FFFFFF"], [1, "#FFFFFF"]],
                             hovertemplate="wait<br>%{x:.2f} h · fraction %{y:.2f}<br>₹%{z:,.0f}<extra></extra>"))
    for i, o in enumerate(options):
        Z = np.vectorize(lambda h, f: cost_fn(o, base_rate * f, h))(H, F)
        c = shades[i % len(shades)]
        fig.add_trace(go.Surface(x=H, y=F, z=Z, name=o["id"], showscale=False, opacity=0.8, colorscale=[[0, c], [1, c]],
                                 hovertemplate=o["id"] + "<br>%{x:.2f} h · fraction %{y:.2f}<br>₹%{z:,.0f}<extra></extra>"))
    cur = cost_fn({"id": "wait"}, base_rate * frac, hours)
    fig.add_trace(go.Scatter3d(x=[hours], y=[frac], z=[cur], mode="markers+text", text=["your inputs"], textposition="top center",
                               marker=dict(size=7, color=S.AMBER, symbol="diamond"), name="your inputs (wait)", hoverinfo="skip"))
    ax = dict(backgroundcolor=S.CARD, gridcolor=S.BORDER, color=S.SILVER, showbackground=True)
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=34, b=0), paper_bgcolor=S.CARD, font=dict(color=S.WHITE, family="Inter, Segoe UI, sans-serif"),
                      title=dict(text="Scenario estimate: total cost by outage length and affected fraction (white plane = wait)", font=dict(size=13, color=S.WHITE)),
                      scene=dict(xaxis=dict(title="outage hours", **ax), yaxis=dict(title="affected fraction", **ax), zaxis=dict(title="cost (INR)", **ax),
                                 bgcolor=S.CARD, camera=CAMERAS[camera]), legend=dict(orientation="h", y=-0.02, font=dict(color=S.SILVER, size=11)), uirevision="keep")
    return fig
