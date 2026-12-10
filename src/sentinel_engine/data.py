"""Database reads/writes for the engine. Reads observed data; writes cfg_* and eng_* tables in one transaction."""
import json
from datetime import date
from .money import FxRate

SOURCE_VENDOR = {"sp_github": "github", "sp_cloudflare": "cloudflare", "sp_atlassian": "atlassian", "sp_openai": "openai",
                 "sp_zoom": "zoom", "sp_jira": "jira", "slack_status": "slack", "aws_rss": "aws", "azure_rss": "azure", "gcp_incidents": "gcp"}


def rows(cur, sql, params=None):
    cur.execute(sql, params or ())
    cols = [d.name for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def load_config_tables(conn, cfg, graph, sql_text):
    """Replace cfg_* tables with the YAML config (single transaction)."""
    st = cfg["stack"]
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(sql_text)
        for t in ("cfg_edges", "cfg_nodes", "cfg_software", "cfg_sla_catalog", "cfg_meta"):
            cur.execute(f"DELETE FROM {t}")
        match = {c["id"]: c["match"] for c in st.get("components", [])}
        sla_h = {c["id"]: c["sla_restore_hours"] for c in st.get("clients", [])}
        for n in graph.nodes.values():
            cur.execute("INSERT INTO cfg_nodes VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                        (n.id, n.name, n.type, n.mode, n.vendor, n.criticality, sla_h.get(n.id), match.get(n.id)))
            for d in n.deps:
                cur.execute("INSERT INTO cfg_edges VALUES (%s,%s)", (n.id, d))
        for s in st.get("software", []):
            cur.execute("INSERT INTO cfg_software VALUES (%s,%s,%s) ON CONFLICT DO NOTHING", (s["service"], s["vendor"], s["product"]))
        for e in cfg["sla"]["entries"]:
            cur.execute("INSERT INTO cfg_sla_catalog VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (e["id"], e.get("vendor"), e.get("service"), e["status"], e.get("commitment_pct"),
                         json.dumps(e.get("tiers")), json.dumps(e.get("claim_window")), e.get("source_url"),
                         e.get("terms_dated"), e.get("note")))
        for k, v in st["meta"].items():
            cur.execute("INSERT INTO cfg_meta(k,v) VALUES (%s,%s)", (k, str(v)))
        # Power BI what-if inputs (assumptions, labelled) - tables exist once powerbi.sql is part of sql_text
        cur.execute("SELECT to_regclass('cfg_cf_options') IS NOT NULL")
        if cur.fetchone()[0]:
            a = cfg["assumptions"]
            cur.execute("DELETE FROM cfg_cf_options"); cur.execute("DELETE FROM cfg_exposure")
            for sid, e in (a.get("exposure") or {}).items():
                cur.execute("INSERT INTO cfg_exposure VALUES (%s,%s,%s,%s,%s)", (sid, e["amount"], e["currency"], e["affected_fraction"], a.get("label")))
            for sid, opts in (a.get("options") or {}).items():
                for o in opts:
                    cur.execute("INSERT INTO cfg_cf_options VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                                (sid, o["id"], o.get("name"), o.get("kind"), o["activation_hours"], o["residual_fraction"],
                                 o["switching_cost"]["amount"], o["switching_cost"]["currency"], o["feasible"], o["safety_ok"],
                                 o["confidence"], o.get("approval_role"), a.get("label")))


def load_assets(conn, rows):
    """Replace asset_svg with the generated isometric SVG data URIs (one transaction)."""
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("DELETE FROM asset_svg")
        for r in rows:
            cur.execute("INSERT INTO asset_svg(asset_key,kind,item_key,label,data_uri,svg_chars) VALUES (%s,%s,%s,%s,%s,%s)",
                        (r["asset_key"], r["kind"], r["item_key"], r["label"], r["data_uri"], r["svg_chars"]))


def read_observed(conn):
    with conn.cursor() as cur:
        health = rows(cur, "SELECT source_id, health FROM v_source_health")
        fresh = {}
        for h in health:
            v = SOURCE_VENDOR.get(h["source_id"])
            if v:
                fresh[v] = h["health"] == "OK"
        comps = rows(cur, "SELECT vendor_id, name, status FROM vendor_components")
        incs = rows(cur, """SELECT vendor_id, incident_id, title, impact, status, components, started_at, resolved_at, url, body
                            FROM vendor_incidents
                            WHERE (resolved_at IS NULL AND status <> 'feed_event' AND last_seen_at > now() - interval '2 hours')
                               OR (status = 'feed_event' AND started_at > now() - interval '6 hours')""")
        mttr = {r["vendor_id"]: r for r in rows(cur, "SELECT * FROM v_vendor_mttr")}
        trust = {r["vendor_id"]: r for r in rows(cur, "SELECT vendor_id, incidents_30d, history_quality FROM v_vendor_trust")}
        kev = rows(cur, "SELECT * FROM v_kev_stack_matches ORDER BY days_left NULLS LAST, cve_id")
        fx = [FxRate(r["base"], float(r["rate"]), r["rate_date"], r["source"], r["is_official_rbi_fbil"])
              for r in rows(cur, "SELECT base, rate, rate_date, source, is_official_rbi_fbil FROM fx_rates WHERE quote='INR'")]
        hist = rows(cur, """SELECT vendor_id, incident_id, title, impact, started_at, resolved_at, url FROM vendor_incidents
                            WHERE status <> 'feed_event' AND started_at IS NOT NULL AND started_at > now() - interval '70 days'""")
    return {"fresh": fresh, "components": comps, "incidents": incs, "mttr": mttr, "trust": trust, "kev": kev, "fx": fx,
            "history": hist}


def write_snapshot(conn, snap):
    with conn.transaction(), conn.cursor() as cur:
        cur.execute("INSERT INTO eng_runs(data_status, config_label, summary) VALUES (%s,%s,%s) RETURNING eng_run_id",
                    (snap["data_status"], snap["config_label"], json.dumps(snap["summary"], default=str)))
        rid = cur.fetchone()[0]
        for n in snap["nodes"]:
            cur.execute("INSERT INTO eng_node_state VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (rid, n["id"], n["type"], n["state"], n["classification"], n["depth"], n["redundancy_in_use"],
                         n["cause_leaves"], n["unknown_leaves"], json.dumps(n["evidence"], default=str)))
        for b in snap["blast_radius"]:
            cur.execute("INSERT INTO eng_blast_radius VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                        (rid, b["client"], b["state"], b["affected_services"], b["root_causes"], b["elapsed_hours"],
                         b["hours_to_sla_breach"], json.dumps(b, default=str)))
        for s in snap["scores"]:
            cur.execute("INSERT INTO eng_impact_scores VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                        (rid, s["item_type"], s["item_id"], s["service_id"], s["score"], s["confidence"], s["status"],
                         json.dumps(s["contributions"], default=str)))
        for d in snap["decisions"]:
            cur.execute("INSERT INTO eng_decisions VALUES (%s,%s,%s,%s,%s)",
                        (rid, d["service"], d["ranking"][0]["id"], d["robust"], json.dumps(d, default=str)))
        for s in snap["sla"]:
            inr = (s.get("estimated_credit") or {}).get("inr")
            cur.execute("INSERT INTO eng_sla_credits VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                        (rid, s["sla_id"], s["month"], s["status"], s.get("uptime_pct"), s.get("credit_pct"), inr,
                         json.dumps(s, default=str)))
        for i, r in enumerate(snap["recommendations"], 1):
            cur.execute("INSERT INTO eng_recommendations VALUES (%s,%s,%s,%s,%s,%s)",
                        (rid, i, r["type"], r["priority"], r["text"], json.dumps(r, default=str)))
    return rid
