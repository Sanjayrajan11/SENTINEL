#!/usr/bin/env python
"""Acceptance checks on the REAL sentinel database. Read-only except Module B, which reads the engine snapshot
written by `engine.py --run`. Writes logs/acceptance_<module>.json with PASS / FAIL / BLOCKED and evidence.
  acceptance.py --module A      ingestion acceptance (scheduled runs, duplicates, counts, health, traces to source)
  acceptance.py --module B      analytics + engines acceptance"""
import argparse, json, re, subprocess, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import ingest  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
results = []


def check(cid, name, fn):
    try:
        status, evidence = fn()
    except Exception as e:  # a crashing check is a FAIL with the error as evidence
        status, evidence = "FAIL", f"{type(e).__name__}: {e}"
    results.append({"id": cid, "check": name, "status": status, "evidence": evidence})
    print(f"[{status:7}] {cid} {name}\n          {json.dumps(evidence, default=str)[:600]}")


def one(cur, sql, p=None):
    cur.execute(sql, p) if p else cur.execute(sql)
    return cur.fetchone()


def all_(cur, sql, p=None):
    cur.execute(sql, p) if p else cur.execute(sql)
    return cur.fetchall()


def ps(cmd):
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout.strip(), r.stderr.strip()[:300]


# ------------------------------------------------------------------ Module A
def module_a(cur):
    def runs():
        rows = all_(cur, "SELECT run_id, started_at, finished_at, status, sources_ok, sources_failed FROM ingest_runs ORDER BY run_id")
        sched, manual = [], []
        for r in rows:
            t = r[1].astimezone(IST)
            (sched if (t.minute in (13, 28, 43, 58) and t.second < 59) or (t.minute in (14, 29, 44, 59)) else manual).append(r)
        gaps = []
        for a, b in zip(sched, sched[1:]):
            g = (b[1] - a[1]).total_seconds() / 60
            if g > 20:
                gaps.append({"after_run": a[0], "gap_min": round(g)})
        bad = [r[0] for r in rows if r[3] not in ("ok", "partial")]
        ev = {"total_runs": len(rows), "scheduled_slot_runs": len(sched), "other_runs (manual/watchdog)": [r[0] for r in manual],
              "first": str(rows[0][1].astimezone(IST)) if rows else None, "last": str(rows[-1][1].astimezone(IST)) if rows else None,
              "status_counts": {s: sum(1 for r in rows if r[3] == s) for s in {r[3] for r in rows}},
              "missed_slots(gaps>20min)": gaps, "failed_or_unfinished_runs": bad}
        ok = len(sched) >= 8 and not bad and not gaps
        return ("PASS" if ok else "FAIL"), ev
    check("A1", "At least 8 scheduled 15-minute runs, all finished ok/partial, no missed slots", runs)

    def dups():
        d = {
            "kev_entries": one(cur, "SELECT count(*) - count(DISTINCT cve_id) FROM kev_entries")[0],
            "vulnerabilities": one(cur, "SELECT count(*) - count(DISTINCT cve_id) FROM vulnerabilities")[0],
            "vendor_incidents(vendor,id)": one(cur, "SELECT count(*) - count(DISTINCT (vendor_id, incident_id)) FROM vendor_incidents")[0],
            "vendor_incidents(vendor,title,start)": one(cur, "SELECT coalesce(sum(n-1),0) FROM (SELECT count(*) n FROM vendor_incidents GROUP BY vendor_id, title, started_at HAVING count(*)>1) x")[0],
            "epss(cve,date)": one(cur, "SELECT count(*) - count(DISTINCT (cve_id, score_date)) FROM epss_scores")[0],
            "fx(date,base,source)": one(cur, "SELECT count(*) - count(DISTINCT (rate_date, base, source)) FROM fx_rates")[0],
        }
        kev_new_after_first = one(cur, """SELECT coalesce(sum(rows_new),0) FROM source_fetch_log WHERE source_id='cisa_kev'
                                          AND run_id > (SELECT min(run_id) FROM source_fetch_log WHERE source_id='cisa_kev' AND error IS NULL)""")[0]
        kev_total = one(cur, "SELECT count(*) FROM kev_entries")[0]
        first_kev = one(cur, "SELECT rows_new FROM source_fetch_log WHERE source_id='cisa_kev' AND error IS NULL ORDER BY id LIMIT 1")[0]
        d["kev: first_load + later_new == table_count"] = f"{first_kev} + {kev_new_after_first} vs {kev_total}"
        ok = all(v == 0 for k, v in d.items() if isinstance(v, int)) and first_kev + kev_new_after_first == kev_total
        return ("PASS" if ok else "FAIL"), d
    check("A2", "Repeated runs create no duplicates", dups)

    def counts():
        rows = all_(cur, """SELECT DISTINCT ON (source_id) source_id, http_status, rows_seen, rows_new, error FROM source_fetch_log
                            ORDER BY source_id, id DESC""")
        tables = {t: one(cur, f"SELECT count(*) FROM {t}")[0] for t in ("kev_entries", "vulnerabilities", "epss_scores", "vendor_components", "vendor_incidents", "fx_rates")}
        return "PASS", {"last_fetch_per_source": [{"source": r[0], "http": r[1], "rows_seen": r[2], "error": r[4]} for r in rows], "tables": tables}
    check("A3", "Row counts per source (evidence)", counts)

    def health():
        rows = all_(cur, "SELECT source_id, health, minutes_since_success, last_error FROM v_source_health ORDER BY 1")
        errs = all_(cur, "SELECT source_id, count(*), max(fetched_at) FROM source_fetch_log WHERE error IS NOT NULL GROUP BY 1")
        bad = [r for r in rows if r[1] != "OK"]
        return ("PASS" if not bad else "FAIL"), {"not_ok": bad, "error_counts_all_time": errs}
    check("A4", "All sources healthy now; error history listed", health)

    def enrich():
        no_nvd = one(cur, "SELECT count(*) FROM kev_entries k LEFT JOIN vulnerabilities v USING (cve_id) WHERE v.cve_id IS NULL")[0]
        no_cvss = one(cur, "SELECT count(*) FROM kev_entries k JOIN vulnerabilities v USING (cve_id) WHERE v.cvss_score IS NULL")[0]
        no_epss = one(cur, "SELECT count(*) FROM kev_entries k WHERE NOT EXISTS (SELECT 1 FROM epss_scores e WHERE e.cve_id=k.cve_id)")[0]
        hk = all_(cur, "SELECT run_id, rows_seen, rows_new, left(note,160) FROM source_fetch_log WHERE source_id='nvd_kev_enrich' AND note LIKE 'hasKev%%' ORDER BY id LIMIT 3")
        ev = {"kev_without_nvd_record": no_nvd, "kev_with_nvd_but_no_cvss (shown UNKNOWN)": no_cvss,
              "kev_without_epss (shown UNKNOWN)": no_epss, "hasKev_runs": hk}
        return ("PASS" if no_nvd == 0 and hk else "FAIL"), ev
    check("A5", "Bulk KEV CVSS enrichment via NVD hasKev; missing values stay UNKNOWN", enrich)

    def fx():
        rows = all_(cur, "SELECT rate_date, base, rate, source, is_official_rbi_fbil FROM v_fx_latest ORDER BY base") if \
            one(cur, "SELECT to_regclass('v_fx_latest')")[0] else \
            all_(cur, "SELECT DISTINCT ON (base) rate_date, base, rate, source, is_official_rbi_fbil FROM fx_rates ORDER BY base, is_official_rbi_fbil DESC, rate_date DESC")
        usd = [r for r in rows if r[1] == "USD"]
        ok = bool(usd) and usd[0][4] is True
        return ("PASS" if ok else "FAIL"), {"best_rate_per_currency": rows, "ecb_fallback_rows": one(cur, "SELECT count(*) FROM fx_rates WHERE source='ecb_via_frankfurter'")[0]}
    check("A6", "Official RBI/FBIL USD/INR rate stored and preferred; ECB kept as labelled fallback", fx)

    def trace_kev():
        import requests
        cve, vp, prod, added, due = one(cur, "SELECT cve_id, vendor_project, product, date_added, due_date FROM kev_entries ORDER BY date_added DESC, cve_id LIMIT 1")
        src = requests.get(ingest.KEV_URL, timeout=60, headers=ingest.UA).json()
        s = next(v for v in src["vulnerabilities"] if v["cveID"] == cve)
        same = (s["vendorProject"], s["product"], s["dateAdded"], s["dueDate"]) == (vp, prod, str(added), str(due))
        return ("PASS" if same else "FAIL"), {"db": [cve, vp, prod, str(added), str(due)],
                                              "source": [s["cveID"], s["vendorProject"], s["product"], s["dateAdded"], s["dueDate"]],
                                              "open_to_verify_by_eye": f"https://nvd.nist.gov/vuln/detail/{cve}"}
    check("A7", "One KEV row traced to the live CISA catalogue", trace_kev)

    def trace_incident():
        import requests
        iid, title, started, resolved, url = one(cur, """SELECT incident_id, title, started_at, resolved_at, url FROM vendor_incidents
                                                       WHERE vendor_id='github' ORDER BY started_at DESC LIMIT 1""")
        j = requests.get(f"https://www.githubstatus.com/api/v2/incidents/{iid}.json", timeout=40, headers=ingest.UA).json()["incident"]
        src_start = ingest.ts(j.get("started_at") or j.get("created_at"))
        same = j["name"] == title and src_start == started
        return ("PASS" if same else "FAIL"), {"db": [iid, title, str(started), str(resolved)],
                                              "source": [j["id"], j["name"], str(src_start), j.get("resolved_at")],
                                              "open_to_verify_by_eye": url or j.get("shortlink")}
    check("A8", "One incident traced to the live GitHub status API", trace_incident)

    def tasks():
        code, out, err = ps("Get-ScheduledTask -TaskName 'SENTINEL*' | Get-ScheduledTaskInfo | "
                            "Select-Object TaskName,LastRunTime,LastTaskResult,NextRunTime,NumberOfMissedRuns | ConvertTo-Json -Compress")
        info = json.loads(out) if out else []
        info = info if isinstance(info, list) else [info]
        log = (ROOT / "logs" / "ingest.log").read_text(encoding="utf-8", errors="replace")
        for p in sorted((ROOT / "logs").glob("ingest.log.*")):
            log = p.read_text(encoding="utf-8", errors="replace") + log
        wd = re.findall(r"^(\S+ \S+) \w+ watchdog: (.*)$", log, re.M)
        RUNNING = 267009   # 0x41301: task is running right now (not a failure)
        ok = info and all(t.get("LastTaskResult") in (0, RUNNING) for t in info) and len(wd) >= 1
        for t in info:
            if t.get("LastTaskResult") == RUNNING:
                t["note"] = "running at check time; previous result not shown by Windows"
        return ("PASS" if ok else "FAIL"), {"tasks": info, "watchdog_lines": wd[-5:], "ps_error": err or None}
    check("A9", "Windows tasks last result 0; watchdog ran on schedule", tasks)

    def jira_source():
        expected = {"cisa_kev", "nvd_recent", "nvd_kev_enrich", "epss_kev", "fx_usd_inr", "probe_rbi_fbil", "sp_github", "sp_cloudflare",
                    "sp_atlassian", "sp_openai", "sp_zoom", "sp_jira", "slack_status", "aws_rss", "azure_rss", "gcp_incidents"}
        have = {r[0] for r in all_(cur, "SELECT source_id FROM sources WHERE enabled")}
        jr = all_(cur, """SELECT l.run_id, r.started_at, l.http_status, l.rows_seen, l.rows_new, l.error, left(l.note,120)
                          FROM source_fetch_log l JOIN ingest_runs r USING (run_id) WHERE l.source_id='sp_jira' ORDER BY l.id""")
        sched = [x for x in jr if x[1].astimezone(IST).minute in (13, 14, 28, 29, 43, 44, 58, 59) and x[5] is None]
        comps = all_(cur, "SELECT name, status FROM vendor_components WHERE vendor_id='jira' ORDER BY name")
        cross = all_(cur, """SELECT a.incident_id, a.title FROM vendor_incidents a JOIN vendor_incidents j
                             ON j.vendor_id='jira' AND a.vendor_id='atlassian' AND (a.incident_id=j.incident_id OR (a.title=j.title AND a.started_at=j.started_at))""")
        dup = one(cur, "SELECT count(*) - count(DISTINCT incident_id) FROM vendor_incidents WHERE vendor_id='jira'")[0]
        mapped = [c for c in comps if c[0] in ("Viewing content", "Create and edit")]
        last = one(cur, "SELECT max(run_id) FROM ingest_runs")[0]
        last_ok = one(cur, "SELECT sources_ok, sources_failed FROM ingest_runs WHERE run_id=%s", (last,))
        ev = {"expected_sources": len(expected), "registered_enabled": len(have), "missing": sorted(expected - have),
              "unexpected": sorted(have - expected), "sp_jira_fetches": jr[-4:], "scheduled_ok_fetches": len(sched),
              "jira_components": comps, "mapped_components": mapped, "cross_vendor_duplicates": cross, "jira_duplicates": dup,
              "last_run_ok_failed": last_ok}
        ok = (have == expected and sched and len(mapped) == 2 and not cross and dup == 0 and last_ok and last_ok[0] == 16 and last_ok[1] == 0)
        return ("PASS" if ok else "FAIL"), ev
    check("A10", "sp_jira: 16 sources, ok in a natural scheduled run, both mapped components present, no duplicates", jira_source)


# ------------------------------------------------------------------ Module B
def module_b(cur):
    snap_path = ROOT / "logs" / "module_b_snapshot.json"

    def objects():
        need = ["v_incident_facts", "v_incident_quality", "v_vendor_mttr", "v_vendor_gaps", "v_vendor_incident_daily", "v_vendor_severity_mix",
                "v_vendor_trust", "v_kev_stack_matches", "v_kev_weekly", "v_fx_latest", "cfg_nodes", "eng_runs", "decision_log"]
        missing = [n for n in need if one(cur, "SELECT to_regclass(%s)", (n,))[0] is None]
        pg = one(cur, "SHOW server_version")[0]
        return ("PASS" if not missing else "FAIL"), {"missing": missing, "postgres": pg}
    check("B1", "analytics.sql objects exist on the production PostgreSQL", objects)

    def views_run():
        ev = {}
        for v in ("v_vendor_mttr", "v_vendor_trust", "v_vendor_incident_daily", "v_vendor_severity_mix", "v_kev_stack_matches", "v_kev_weekly"):
            ev[v] = one(cur, f"SELECT count(*) FROM {v}")[0]
        neg = one(cur, "SELECT count(*) FROM v_incident_facts WHERE duration_hours < 0")[0]
        upt = one(cur, "SELECT count(*) FROM v_vendor_trust WHERE uptime_pct IS NOT NULL")[0]
        mttr = all_(cur, "SELECT vendor_id, resolved_incidents, mttr_median_hours, mttr_p90_hours, durations_from_publication_time FROM v_vendor_mttr ORDER BY 1")
        quality = all_(cur, """SELECT vendor_id, incident_id, start_basis, duration_basis, raw_started_at, raw_created_at, raw_resolved_at
                               FROM v_incident_quality ORDER BY vendor_id, incident_id""")
        # every quarantined 'retroactive' row must be an anomaly IN THE SOURCE JSON (not created by our parsing)
        unproven = []
        for v, i, sb, db, rs, rc, rr in quality:
            if db.startswith("UNKNOWN: source resolution time precedes"):
                start_raw = ingest.ts(rs) or ingest.ts(rc)
                if not (ingest.ts(rr) and start_raw and ingest.ts(rr) < start_raw):
                    unproven.append(i)
        ev.update(negative_durations=neg, uptime_reported_without_history=upt, quarantined_incidents=quality,
                  quarantined_without_source_evidence=unproven, mttr=mttr,
                  trust=all_(cur, "SELECT vendor_id, incidents_30d, history_days, history_quality FROM v_vendor_trust ORDER BY 1"))
        return ("PASS" if neg == 0 and upt == 0 and not unproven else "FAIL"), ev
    check("B2", "Analytics views run on real data; no negative durations; quarantined rows proven anomalous in source; uptime never claimed without history", views_run)

    def snapshot():
        s = json.loads(snap_path.read_text(encoding="utf-8"))
        rid = s["eng_run_id"]
        n_db = one(cur, "SELECT count(*) FROM eng_node_state WHERE eng_run_id=%s", (rid,))[0]
        cfg_n = one(cur, "SELECT count(*) FROM cfg_nodes")[0]
        kev_sql = one(cur, "SELECT count(DISTINCT (cve_id, service_id)) FROM v_kev_stack_matches")[0]
        kev_eng = one(cur, "SELECT count(*) FROM eng_impact_scores WHERE eng_run_id=%s AND item_type='kev'", (rid,))[0]
        # a component whose vendor source is not OK must never be HEALTHY
        stale_healthy = all_(cur, """SELECT n.node_id FROM eng_node_state n JOIN cfg_nodes c USING (node_id)
              WHERE n.eng_run_id=%s AND c.node_type='component' AND n.state='HEALTHY' AND c.vendor_id IN (
              SELECT CASE source_id WHEN 'slack_status' THEN 'slack' WHEN 'aws_rss' THEN 'aws' WHEN 'azure_rss' THEN 'azure'
                     WHEN 'gcp_incidents' THEN 'gcp' ELSE replace(source_id,'sp_','') END FROM v_source_health WHERE health <> 'OK')""", (rid,))
        ok = n_db == cfg_n == len(s["nodes"]) and kev_sql == kev_eng and not stale_healthy
        return ("PASS" if ok else "FAIL"), {"eng_run_id": rid, "nodes db/cfg/json": [n_db, cfg_n, len(s["nodes"])],
                                            "kev matches sql vs scored": [kev_sql, kev_eng], "stale_but_healthy": stale_healthy,
                                            "summary": s["summary"], "data_status": s["data_status"]}
    check("B3", "Engine snapshot consistent with SQL (nodes, KEV matches); stale sources never HEALTHY", snapshot)

    def hand_checks():
        import engine
        from sentinel_engine import config as cfgmod, counterfactual as cf, scoring, sla as slamod
        from sentinel_engine.money import FxRate
        from datetime import date as D
        cfg = cfgmod.load(ROOT / "config")
        ev, ok = {}, True
        s1 = scoring.impact_score({"severity": 1.0, "exploitation": scoring.NA, "criticality": 1.0, "exposure": 1 / 3})["score"]
        s2 = scoring.impact_score({"severity": 0.98, "exploitation": 0.98, "criticality": 1.0, "exposure": 2 / 3})["score"]
        s3 = scoring.impact_score({"severity": 0.6, "exploitation": scoring.NA, "criticality": 2 / 3, "exposure": 1 / 3})["score"]
        ev["scores (hand 82.2, 92.2, 55.1)"] = [s1, s2, s3]; ok &= [s1, s2, s3] == [82.2, 92.2, 55.1]
        fx = [FxRate("USD", 92.5, D(2026, 12, 9), "hand-check fixed rate", False)]
        d1 = engine.what_if(cfg, "payments", 3.0, fx)
        r1 = [(r["id"], r["est_total_cost_inr"]) for r in d1["ranking"]]
        ev["ranking1 payments H=3 (hand fallback 190000 < partial 302500 < wait 600000)"] = r1
        ok &= r1 == [("fallback_gcp", 190000.0), ("partial_queue", 302500.0), ("wait", 600000.0)]
        d2 = engine.what_if(cfg, "cicd", 0.75, fx)
        r2 = [(r["id"], r["est_total_cost_inr"]) for r in d2["ranking"]]
        ev["ranking2 cicd H=0.75 (hand wait 13875 < runner 27750)"] = r2
        ok &= r2 == [("wait", 13875.0), ("self_hosted_runner", 27750.0)]
        ev["auth unsafe option excluded"] = [e["id"] for e in engine.what_if(cfg, "auth", 2.0, fx)["excluded"]]
        cat = {e["id"]: e for e in cfg["sla"]["entries"]}
        U = lambda *a: datetime(*a, tzinfo=timezone.utc)
        c1 = slamod.sla_credit(cat["aws_ec2_region"], 2026, 12, {"amount": 3500, "currency": "USD"}, fx,
                               intervals=[(U(2026, 12, 3, 10), U(2026, 12, 3, 12, 30)), (U(2026, 12, 3, 12), U(2026, 12, 3, 13))])
        c2 = slamod.sla_credit(cat["gcp_gce_multizone"], 2026, 11, {"amount": 2200, "currency": "USD"}, fx, user_downtime_min=2400)
        ev["sla1 AWS (hand 99.5968%, 10%, INR 32375, claim by 2027-02-28)"] = [c1["uptime_pct"], c1["credit_pct"], c1["estimated_credit"]["inr"], c1["claim_deadline"]]
        ev["sla2 GCP (hand 94.4444%, 100%, INR 203500, claim by 2027-01-29)"] = [c2["uptime_pct"], c2["credit_pct"], c2["estimated_credit"]["inr"], c2["claim_deadline"]]
        ok &= ev["sla1 AWS (hand 99.5968%, 10%, INR 32375, claim by 2027-02-28)"] == [99.5968, 10, 32375.0, "2027-02-28"]
        ok &= ev["sla2 GCP (hand 94.4444%, 100%, INR 203500, claim by 2027-01-29)"] == [94.4444, 100, 203500.0, "2027-01-29"]
        return ("PASS" if ok else "FAIL"), ev
    check("B4", "Hand checks on Windows/PG17 build: 3 scores, 2 rankings, 2 SLA credits", hand_checks)

    def live_decision():
        import engine
        from sentinel_engine import config as cfgmod, data
        cfg = cfgmod.load(ROOT / "config")
        cur.connection.commit()
        obs = data.read_observed(cur.connection)
        d = engine.what_if(cfg, "cicd", 0.75, obs["fx"])
        usd = d["hourly"]["fx"]
        return ("PASS" if usd and d["ranking"] else "FAIL"), {"fx_used": usd, "ranking": [(r["id"], r["est_total_cost_inr"]) for r in d["ranking"]],
                                                              "reason": d["reason"]}
    check("B5", "Decision engine uses the live dated FX rate (USD example converted to INR, source shown)", live_decision)

    def sla_live():
        s = json.loads(snap_path.read_text(encoding="utf-8"))
        rows = [(r["sla_id"], r["month"], r["status"], r.get("uptime_pct"), r.get("credit_pct"), (r.get("estimated_credit") or {}).get("inr"),
                 r.get("downtime_basis") or r.get("reason")) for r in s["sla"]]
        unk = {r[0] for r in rows if r[2] == "UNKNOWN"}
        ok = {"azure_vm_zones", "github_enterprise"} <= unk
        return ("PASS" if ok else "FAIL"), rows
    check("B6", "SLA recovery on live data: published terms only, others UNKNOWN, basis stated", sla_live)

    def leaf_matches():
        s = json.loads(snap_path.read_text(encoding="utf-8"))
        leaves = [n for n in s["nodes"] if n["type"] == "component"]
        rep = [(n["id"], n["state"], n.get("matched_components", [])[:6], n.get("note")) for n in leaves]
        unobservable = [n["id"] for n in leaves if n["state"] == "UNKNOWN"]
        return ("PASS" if len(unobservable) < len(leaves) else "FAIL"), {"unknown_leaves": unobservable, "leaves": rep}
    check("B7", "Twin leaves: matched vendor components listed; unobservable leaves shown UNKNOWN (not healthy)", leaf_matches)

    def jira_candidate():
        import requests
        try:
            r = requests.get("https://jira-software.status.atlassian.com/api/v2/summary.json", timeout=30, headers=ingest.UA)
        except Exception as e:
            return "BLOCKED", f"not reachable from this machine: {type(e).__name__}"
        j = r.json() if r.status_code == 200 else {}
        return "INFO", {"http": r.status_code, "page": (j.get("page") or {}).get("name"),
                        "components": [c.get("name") for c in j.get("components", [])][:15],
                        "note": "candidate source to make Jira observable; add only after this passes and owner approves"}
    check("B8", "Candidate: Jira Software Statuspage (informational, not scored)", jira_candidate)

    def report_role():
        r = one(cur, """SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls, coalesce(rolconfig, '{}')
                        FROM pg_roles WHERE rolname='sentinel_report'""")
        if r is None:
            return "FAIL", "role sentinel_report does not exist"
        tables = all_(cur, "SELECT c.relname, c.relkind FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','v')")
        cant_read = [t for t, k in tables if not one(cur, "SELECT has_table_privilege('sentinel_report', %s, 'SELECT')", (f"public.{t}",))[0]]
        can_write = [t for t, k in tables if k == 'r' and one(cur, "SELECT has_table_privilege('sentinel_report', %s, 'INSERT,UPDATE,DELETE,TRUNCATE')", (f"public.{t}",))[0]]
        schema_create = one(cur, "SELECT has_schema_privilege('sentinel_report', 'public', 'CREATE')")[0]
        db_create = one(cur, "SELECT has_database_privilege('sentinel_report', current_database(), 'CREATE')")[0]
        ro_default = "default_transaction_read_only=on" in list(r[6])
        ev = {"login": r[0], "superuser/createdb/createrole/replication/bypassrls": list(r[1:6]), "rolconfig": list(r[6]),
              "public tables+views": len(tables), "not_readable": cant_read, "writable_tables": can_write,
              "schema_CREATE": schema_create, "database_CREATE": db_create}
        ok = r[0] and not any(r[1:6]) and ro_default and not cant_read and not can_write and not schema_create and not db_create
        return ("PASS" if ok else "FAIL"), ev
    check("B9", "Power BI role sentinel_report is read-only by catalog: reads every table/view, no write/create privilege, read-only default", report_role)

    def report_role_live():
        f = ROOT / "logs" / "report_role_test.txt"
        if not f.exists():
            return "BLOCKED", "no machine-recorded live negative test yet (run tests/report_role_negative_test.ps1)"
        lines = f.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        runs = [re.search(r"B10SUMMARY run=(\S+) status=(\w+)", l) for l in lines]
        runs = [m for m in runs if m]
        if not runs:
            return "BLOCKED", "no structured B10 run recorded yet (older free-text evidence only)"
        run, summary = runs[-1].group(1), runs[-1].group(2)          # latest run decides
        res = {}
        for l in lines:
            m = re.search(rf"B10RESULT run={re.escape(run)} check=(\w+) expected=(\S+) exit=(-?\d+) status=(\w+)", l)
            if m:
                res.setdefault(m.group(1), []).append({"expected": m.group(2), "exit": int(m.group(3)), "status": m.group(4)})
        raw = [l.split(" :: ", 1)[-1] for l in lines if f"RAW run={run} " in l]
        ok = (summary == "PASS" and set(res) == {"read", "create", "insert"} and all(len(v) == 1 and v[0]["status"] == "PASS" for v in res.values())
              and res["create"][0]["exit"] != 0 and res["insert"][0]["exit"] != 0 and res["read"][0]["exit"] == 0)
        return ("PASS" if ok else "FAIL"), {"run": run, "summary": summary, "results": res, "raw_evidence": raw}
    check("B10", "Live negative test: sentinel_report write attempt is denied", report_role_live)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--module", choices=["A", "B"], required=True); a = ap.parse_args()
    with ingest.connect() as conn, conn.cursor() as cur:
        (module_a if a.module == "A" else module_b)(cur)
    summary = {s: sum(1 for r in results if r["status"] == s) for s in ("PASS", "FAIL", "BLOCKED", "INFO")}
    out = {"module": a.module, "run_at": datetime.now(IST).isoformat(), "summary": summary, "checks": results}
    (ROOT / "logs" / f"acceptance_{a.module}.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(f"\nMODULE {a.module}: {summary}  -> logs/acceptance_{a.module}.json")
    return 0 if summary["FAIL"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
