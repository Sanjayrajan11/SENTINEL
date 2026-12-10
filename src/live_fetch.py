"""Cloud data path: fetch public sources live with the SAME parsers as Module A ingestion (ingest.py), no database.
Each source is fetched independently; a failure is recorded in the health table and never replaced with made-up data."""
import time
from datetime import datetime, timedelta, timezone
import pandas as pd
import ingest
from sentinel_engine import pyanalytics as pa
from sentinel_engine.money import FxRate
from sentinel_engine.clock import today_ist

VENDORS = {**{k: (v[0], "saas") for k, v in ingest.STATUSPAGE.items()},
           "slack": ("Slack", "saas"), "aws": ("Amazon Web Services", "hyperscaler"),
           "azure": ("Microsoft Azure", "hyperscaler"), "gcp": ("Google Cloud", "hyperscaler")}


def _run(health, sid, vendor, fn):
    t0 = time.time()
    try:
        rows, note = fn()
        health.append({"source_id": sid, "vendor_id": vendor, "health": "OK", "last_success_at": datetime.now(timezone.utc),
                       "rows": rows, "error": None, "note": note, "ms": int((time.time() - t0) * 1000)})
        return True
    except Exception as e:
        health.append({"source_id": sid, "vendor_id": vendor, "health": "FAILED", "last_success_at": None, "rows": None,
                       "error": f"{type(e).__name__}: {e}"[:200], "note": None, "ms": int((time.time() - t0) * 1000)})
        return False


def build_dataset(stack):
    from dataset import Dataset
    now = datetime.now(timezone.utc)
    health, comps, incs, kev, fx, cvss, epss = [], [], [], [], [], {}, {}

    def f_kev():
        r = ingest.http_get(ingest.KEV_URL); r.raise_for_status(); o = r.json()
        kev.extend(ingest.parse_kev(o)); return len(kev), f"catalogVersion {o.get('catalogVersion')}"
    _run(health, "cisa_kev", None, f_kev)

    for v, (name, base) in ingest.STATUSPAGE.items():
        def f_sp(v=v, base=base):
            r = ingest.http_get(base + "/api/v2/summary.json"); r.raise_for_status(); s = r.json()
            r2 = ingest.http_get(base + "/api/v2/incidents.json"); r2.raise_for_status()
            st, cs, ins = ingest.parse_statuspage(v, s, r2.json())
            comps.extend(cs); incs.extend(ins); return len(ins), f"components={len(cs)} indicator={st['indicator']}"
        _run(health, f"sp_{v}", v, f_sp)

    def f_slack():
        r = ingest.http_get("https://slack-status.com/api/v2.0.0/current"); r.raise_for_status()
        x = ingest.parse_slack(r.json()); incs.extend(x); return len(x), "active incidents only"
    _run(health, "slack_status", "slack", f_slack)
    for sid, v, url in (("aws_rss", "aws", "https://status.aws.amazon.com/rss/all.rss"),
                        ("azure_rss", "azure", "https://rssfeed.azure.status.microsoft/en-us/status/feed/")):
        def f_rss(v=v, url=url):
            r = ingest.http_get(url); r.raise_for_status(); x = ingest.parse_rss(v, r.content); incs.extend(x)
            return len(x), "feed events (no resolve signal)"
        _run(health, sid, v, f_rss)

    def f_gcp():
        r = ingest.http_get("https://status.cloud.google.com/incidents.json"); r.raise_for_status()
        x = ingest.parse_gcp(r.json()); incs.extend(x); return len(x), ""
    _run(health, "gcp_incidents", "gcp", f_gcp)

    def f_fbil():
        r = ingest.http_get(ingest.RBI_URL); r.raise_for_status()
        rows = ingest.parse_rbi_fx(r.content.decode("utf-8", errors="replace"))
        fx.extend(FxRate(x["base"], x["rate"], x["rate_date"], "fbil_via_rbi_homepage", True) for x in rows)
        return len(rows), "FBIL reference rates via RBI home page"
    _run(health, "probe_rbi_fbil", None, f_fbil)

    def f_ecb():
        r = ingest.http_get(ingest.FX_URL, params={"base": "USD", "symbols": "INR"}); r.raise_for_status(); d = r.json()
        fx.append(FxRate("USD", float(d["rates"]["INR"]), pd.Timestamp(d["date"]).date(), "ecb_via_frankfurter", False))
        return 1, "ECB reference (fallback, not RBI/FBIL)"
    _run(health, "fx_usd_inr", None, f_ecb)

    nodes = {n["id"]: n for n in stack.get("nodes", [])}
    km0 = pa.kev_stack_matches(kev, stack.get("software", []), nodes, {}, {}, today_ist(now))
    matched = sorted(set(km0.cve_id)) if not km0.empty else []

    def f_nvd():
        idx = 0
        while True:
            r = ingest.http_get(f"{ingest.NVD_URL}?hasKev&resultsPerPage=2000&startIndex={idx}", timeout=(10, 120)); r.raise_for_status()
            d = r.json()
            for v in d.get("vulnerabilities", []):
                c = ingest.parse_nvd_cve(v["cve"]); cvss[c["cve_id"]] = (c["cvss_score"], c["cvss_severity"], c["cvss_version"])
            idx += len(d.get("vulnerabilities", []))
            if not d.get("vulnerabilities") or idx >= d["totalResults"]:
                return idx, f"hasKev total={d['totalResults']}"
            time.sleep(6.5)
    _run(health, "nvd_kev_enrich", None, f_nvd)

    def f_epss():
        for i in range(0, len(matched), 100):
            r = ingest.http_get(ingest.EPSS_URL, params={"cve": ",".join(matched[i:i + 100])}); r.raise_for_status()
            for e in r.json().get("data", []):
                epss[e["cve"]] = (float(e["epss"]), float(e["percentile"]))
        return len(epss), f"EPSS for {len(matched)} stack-matched KEV CVEs"
    _run(health, "epss_kev", None, f_epss)

    facts = pa.incident_facts(incs, now)
    ok = {h["vendor_id"]: h["health"] == "OK" for h in health if h["vendor_id"]}
    km = pa.kev_stack_matches(kev, stack.get("software", []), nodes, cvss, epss, today_ist(now))
    mttr = pa.vendor_mttr(facts)
    trust = pa.vendor_trust(facts, VENDORS, ok, now)
    open_or_recent = [i for i in incs if (i.get("resolved_at") is None and i.get("status") != "feed_event")
                      or (i.get("status") == "feed_event" and i.get("started_at") and i["started_at"] > now - timedelta(hours=6))]
    hist = [i for i in incs if i.get("status") != "feed_event" and i.get("started_at") and i["started_at"] > now - timedelta(days=70)]
    obs = {"fresh": {v: bool(x) for v, x in ok.items()}, "components": comps, "incidents": open_or_recent,
           "mttr": {r.vendor_id: {"mttr_median_hours": r.mttr_median_hours, "mttr_p90_hours": r.mttr_p90_hours} for r in mttr.itertuples()},
           "trust": {r.vendor_id: {"incidents_30d": r.incidents_30d, "history_quality": r.history_quality} for r in trust.itertuples()},
           "kev": km.to_dict("records") if not km.empty else [], "fx": fx, "history": hist}
    return Dataset("live", now, pd.DataFrame(health), facts, comps, km, pa.kev_weekly(kev), len(kev), mttr, trust,
                   pa.incident_daily(facts, now.date()), pa.severity_mix(facts) if not facts.empty else pd.DataFrame(),
                   fx, obs, notes=["Fetched live from public sources (Streamlit Cloud path); cached for 30 minutes.",
                                   "Vendor history is limited to what each status API returns (often the last 50 incidents)."])
