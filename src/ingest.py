#!/usr/bin/env python
"""SENTINEL Module A ingestion. Real public sources only; no synthetic data.
Usage:  ingest.py --init | --list | --report | [--only id,id] [--dry-parse]
Rule: a failed source never deletes or zeroes old data; it is recorded in source_fetch_log / sources.last_error.
"""
import argparse, hashlib, json, logging, os, socket, sys, time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

import requests, psycopg
from psycopg.types.json import Jsonb
from dateutil import parser as dtp

ROOT = Path(os.environ.get("SENTINEL_ROOT", Path(__file__).resolve().parents[1]))
LOGDIR = ROOT / "logs"; DATADIR = ROOT / "data"
LOGDIR.mkdir(exist_ok=True); DATADIR.mkdir(exist_ok=True)
UA = {"User-Agent": "SENTINEL/0.1 (research project; github.com/Sanjayrajan11)"}
log = logging.getLogger("sentinel")

# ---------------------------------------------------------------- helpers
def setup_logging():
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    fh = RotatingFileHandler(LOGDIR / "ingest.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8"); fh.setFormatter(fmt)
    log.addHandler(fh)
    if sys.stdout and sys.stdout.isatty() or os.environ.get("SENTINEL_STDOUT"):
        sh = logging.StreamHandler(sys.stdout); sh.setFormatter(fmt); log.addHandler(sh)

def utcnow(): return datetime.now(timezone.utc)

def connect():
    pw = (ROOT / "sentinel.cred").read_text(encoding="ascii").strip()
    return psycopg.connect(host="localhost", port=5432, dbname="sentinel", user="sentinel_app", password=pw, connect_timeout=10)

def http_get(url, params=None, headers=None, tries=3, timeout=(10, 60)):
    h = dict(UA); h.update(headers or {})
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, params=params, headers=h, timeout=timeout)
            if r.status_code in (429, 500, 502, 503, 504) and i < tries - 1:
                time.sleep(2 * (i + 1)); continue
            return r
        except requests.RequestException as e:
            last = e; time.sleep(2 * (i + 1))
    raise last

TZ = {"PST": -8*3600, "PDT": -7*3600, "MST": -7*3600, "MDT": -6*3600, "CST": -6*3600, "CDT": -5*3600,
      "EST": -5*3600, "EDT": -4*3600, "UTC": 0, "GMT": 0, "Z": 0}
def ts(v):
    if not v: return None
    try:
        d = dtp.parse(v, tzinfos=TZ)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return None

def dt_date(v):
    d = ts(v); return d.date() if d else None

def rhash(d):
    keep = {k: v for k, v in d.items() if k not in ("raw", "row_hash")}
    return hashlib.md5(json.dumps(keep, sort_keys=True, default=str).encode()).hexdigest()

def upsert(cur, table, rows, pk, touch_col="updated_at"):
    """Upsert dict rows. Returns (new, changed). Rows are only rewritten when row_hash differs."""
    new = changed = 0
    for r in rows:
        r = dict(r); r["row_hash"] = rhash(r)
        if isinstance(r.get("raw"), (dict, list)): r["raw"] = Jsonb(r["raw"])
        cols = list(r.keys()); ph = ",".join(["%s"] * len(cols))
        upd = ",".join(f"{c}=EXCLUDED.{c}" for c in cols if c not in pk)
        extra = f",{touch_col}=now()" if touch_col else ""
        sql = (f"INSERT INTO {table} ({','.join(cols)}) VALUES ({ph}) ON CONFLICT ({','.join(pk)}) DO UPDATE SET {upd}{extra} "
               f"WHERE {table}.row_hash IS DISTINCT FROM EXCLUDED.row_hash RETURNING (xmax = 0)")
        cur.execute(sql, [r[c] for c in cols])
        res = cur.fetchone()
        if res is not None:
            if res[0]: new += 1
            else: changed += 1
    return new, changed

# ---------------------------------------------------------------- parsers (pure functions)
def parse_kev(obj):
    rows = []
    for v in obj.get("vulnerabilities", []):
        rows.append(dict(cve_id=v["cveID"], vendor_project=v.get("vendorProject"), product=v.get("product"),
            vuln_name=v.get("vulnerabilityName"), date_added=dt_date(v.get("dateAdded")),
            short_description=v.get("shortDescription"), required_action=v.get("requiredAction"),
            due_date=dt_date(v.get("dueDate")), ransomware_use=v.get("knownRansomwareCampaignUse"),
            notes=v.get("notes"), cwes=v.get("cwes") or None, raw=v))
    return rows

def parse_nvd_cve(c):
    desc = next((d["value"] for d in c.get("descriptions", []) if d.get("lang") == "en"), None)
    score = sev = vec = ver = None
    m = c.get("metrics", {})
    for key, label in (("cvssMetricV40", "4.0"), ("cvssMetricV31", "3.1"), ("cvssMetricV30", "3.0"), ("cvssMetricV2", "2.0")):
        if m.get(key):
            e = m[key][0]; d = e.get("cvssData", {})
            score = d.get("baseScore"); sev = d.get("baseSeverity") or e.get("baseSeverity")
            vec = d.get("vectorString"); ver = label; break
    cwes = sorted({x["value"] for w in c.get("weaknesses", []) for x in w.get("description", []) if x.get("value", "").startswith("CWE-")}) or None
    return dict(cve_id=c["id"], published=ts(c.get("published")), last_modified=ts(c.get("lastModified")),
        vuln_status=c.get("vulnStatus"), description=desc, cvss_version=ver, cvss_score=score,
        cvss_severity=sev, cvss_vector=vec, cwes=cwes, raw=c)

def parse_statuspage(vendor, summary, incidents):
    st = dict(vendor_id=vendor, indicator=(summary.get("status") or {}).get("indicator"),
              description=(summary.get("status") or {}).get("description"),
              page_updated_at=ts((summary.get("page") or {}).get("updated_at")))
    groups = {c["id"]: c.get("name") for c in summary.get("components", []) if c.get("group")}
    comps = [dict(vendor_id=vendor, component_id=c["id"], name=c.get("name"), status=c.get("status"),
                  group_name=groups.get(c.get("group_id")), updated_at=ts(c.get("updated_at")))
             for c in summary.get("components", []) if not c.get("group")]
    seen = {}
    for src in (summary.get("incidents") or []) + (incidents.get("incidents") or []):
        seen[src["id"]] = src
    inc = []
    for i in seen.values():
        ups = i.get("incident_updates") or []
        inc.append(dict(vendor_id=vendor, incident_id=i["id"], title=i.get("name"), status=i.get("status"),
            impact=i.get("impact"), started_at=ts(i.get("started_at") or i.get("created_at")), updated_at=ts(i.get("updated_at")),
            resolved_at=ts(i.get("resolved_at")), url=i.get("shortlink"),
            components=[c.get("name") for c in (i.get("components") or [])] or None,
            body=(ups[0].get("body") if ups else None), raw=i))
    return st, comps, inc

def parse_slack(obj):
    out = []
    for i in obj.get("active_incidents", []) or []:
        out.append(dict(vendor_id="slack", incident_id=str(i["id"]), title=i.get("title"), status=i.get("status"),
            impact=i.get("type"), started_at=ts(i.get("date_created")), updated_at=ts(i.get("date_updated")),
            resolved_at=None, url=i.get("url"), components=i.get("services") or None,
            body=(i.get("notes") or [{}])[-1].get("body") if i.get("notes") else None, raw=i))
    return out

def parse_rss(vendor, xml_bytes):
    root = ET.fromstring(xml_bytes); out = []
    for it in root.iter("item"):
        g = lambda t: (it.findtext(t) or "").strip()
        title = g("title"); gid = g("guid") or g("link") or title
        impact = title.split(":", 1)[0][:80] if ":" in title else None   # classification = feed-title prefix only
        out.append(dict(vendor_id=vendor, incident_id=gid[:300], title=title, status="feed_event", impact=impact,
            started_at=ts(g("pubDate")), updated_at=ts(g("pubDate")), resolved_at=None, url=g("link") or None,
            components=None, body=g("description") or None, raw={"title": title, "guid": gid, "pubDate": g("pubDate")}))
    return out

def parse_gcp(arr):
    out = []
    for i in arr:
        prods = [p.get("title") for p in (i.get("affected_products") or [])] or ([i["service_name"]] if i.get("service_name") else None)
        mru = i.get("most_recent_update") or {}
        out.append(dict(vendor_id="gcp", incident_id=str(i["id"]), title=(i.get("external_desc") or "")[:500],
            status=mru.get("status"), impact=i.get("severity") or i.get("status_impact"),
            started_at=ts(i.get("begin")), updated_at=ts(i.get("modified")), resolved_at=ts(i.get("end")),
            url=("https://status.cloud.google.com/" + i["uri"]) if i.get("uri") else None,
            components=prods, body=mru.get("text"), raw=i))
    return out


RBI_URL = "https://www.rbi.org.in/"
def parse_rbi_fx(html):
    """Parse the 'Exchange Rates' box on the RBI home page (FBIL reference rates).
    Rows look like 'INR / 1 USD : 92.7148'. Rows marked * use the starred 'As at' date. Returns list of dicts."""
    import re
    i = html.find("Exchange &nbsp;Rates")
    if i < 0: raise ValueError("RBI page: Exchange Rates box not found")
    block = html[i:i + 12000]
    if "Source : FBIL" not in block: raise ValueError("RBI page: FBIL source label not found")
    def asof(pat):
        m = re.search(pat + r"\(As at\s+([0-9.]+\s*[ap]m)\s+of\s+([A-Za-z]+\s+\d{1,2},\s*\d{4})\)", block)
        return dtp.parse(m.group(2)).date() if m else None
    plain = asof(r"<span class=\"subText\">\s*"); star = asof(r"\*")
    rows = []
    for m in re.finditer(r"<th[^>]*>\s*INR\s*/\s*(\d+)\s*([A-Z]{3})(\*?)\s*</th>\s*<td[^>]*>\s*:\s*([0-9.]+)\s*</td>", block):
        units, ccy, starred, val = int(m.group(1)), m.group(2), m.group(3) == "*", float(m.group(4))
        d = star if starred else plain
        if round(val / units, 6) != round(val / units, 10):   # would lose precision in numeric(14,6): skip, never store a rounded official rate
            continue
        if d is None: raise ValueError(f"RBI page: no 'As at' date for {ccy}")
        rows.append(dict(rate_date=d, base=ccy, quote="INR", rate=round(val / units, 6), units=units, published=val))
    if not any(r["base"] == "USD" for r in rows): raise ValueError("RBI page: USD row not found")
    return rows

# ---------------------------------------------------------------- sources
STATUSPAGE = {"github": ("GitHub", "https://www.githubstatus.com"),
              "cloudflare": ("Cloudflare", "https://www.cloudflarestatus.com"),
              "atlassian": ("Atlassian", "https://status.atlassian.com"),
              "openai": ("OpenAI", "https://status.openai.com"),
              "zoom": ("Zoom", "https://status.zoom.us"),
              # Jira-specific public Statuspage API (approved 10 Dec 2026). The umbrella status.atlassian.com page has no
              # components, so Jira was unobservable. Kept separate from sp_atlassian (own vendor id, own incident ids).
              "jira": ("Atlassian Jira", "https://jira-software.status.atlassian.com")}
OTHER_VENDORS = {"slack": ("Slack", "saas", "slack", "https://slack-status.com"),
                 "aws": ("Amazon Web Services", "hyperscaler", "rss", "https://status.aws.amazon.com"),
                 "azure": ("Microsoft Azure", "hyperscaler", "rss", "https://azure.status.microsoft"),
                 "gcp": ("Google Cloud", "hyperscaler", "gcp", "https://status.cloud.google.com")}
KEV_URL = "https://raw.githubusercontent.com/cisagov/kev-data/develop/known_exploited_vulnerabilities.json"
NVD_URL = "https://services.nvd.nist.gov/rest/json/cves/2.0"
EPSS_URL = "https://api.first.org/data/v1/epss"
FX_URL = "https://api.frankfurter.dev/v1/latest"

def register(cur):
    reg = [("cisa_kev", "CISA KEV (GitHub mirror)", "kev", KEV_URL, 60),
           ("nvd_recent", "NVD CVE 2.0 - recently modified", "nvd", NVD_URL, 15),
           ("nvd_kev_enrich", "NVD - CVSS for KEV CVEs (by id)", "nvd", NVD_URL, 15),
           ("epss_kev", "FIRST EPSS for KEV CVEs", "epss", EPSS_URL, 1440),
           ("fx_usd_inr", "USD/INR (ECB reference via Frankfurter; NOT RBI/FBIL)", "fx", FX_URL, 1440),
           ("probe_rbi_fbil", "FBIL reference rates via RBI home page (official)", "fx", "https://www.rbi.org.in/", 1440)]
    for k, (n, b) in STATUSPAGE.items():
        reg.append((f"sp_{k}", f"{n} Statuspage", "statuspage", b + "/api/v2/summary.json", 15))
    reg += [("slack_status", "Slack status API (current)", "slack", "https://slack-status.com/api/v2.0.0/current", 15),
            ("aws_rss", "AWS Health RSS (all)", "rss", "https://status.aws.amazon.com/rss/all.rss", 15),
            ("azure_rss", "Azure status RSS", "rss", "https://rssfeed.azure.status.microsoft/en-us/status/feed/", 15),
            ("gcp_incidents", "Google Cloud incidents.json", "gcp", "https://status.cloud.google.com/incidents.json", 15)]
    for sid, n, kind, url, iv in reg:
        cur.execute("""INSERT INTO sources(source_id,name,kind,url,expected_interval_min) VALUES (%s,%s,%s,%s,%s)
                       ON CONFLICT (source_id) DO UPDATE SET name=EXCLUDED.name,kind=EXCLUDED.kind,url=EXCLUDED.url,expected_interval_min=EXCLUDED.expected_interval_min""", (sid, n, kind, url, iv))
    for k, (n, b) in STATUSPAGE.items():
        cur.execute("INSERT INTO vendors VALUES (%s,%s,'saas','statuspage',%s) ON CONFLICT (vendor_id) DO UPDATE SET name=EXCLUDED.name,status_url=EXCLUDED.status_url", (k, n, b))
    for k, (n, cat, kind, u) in OTHER_VENDORS.items():
        cur.execute("INSERT INTO vendors VALUES (%s,%s,%s,%s,%s) ON CONFLICT (vendor_id) DO UPDATE SET name=EXCLUDED.name,status_url=EXCLUDED.status_url", (k, n, cat, kind, u))

def src_kev(conn, rec, st):
    r = http_get(KEV_URL); rec["http_status"] = r.status_code; r.raise_for_status(); rec["bytes"] = len(r.content)
    obj = r.json(); rows = parse_kev(obj); rec["seen"] = len(rows)
    rec["note"] = f"catalogVersion={obj.get('catalogVersion')} dateReleased={obj.get('dateReleased')} count={obj.get('count')}"
    if obj.get("count") is not None and obj["count"] != len(rows): raise ValueError("KEV count mismatch")
    h = hashlib.sha256(r.content).hexdigest()
    if h == st.get("last_hash"): rec["note"] += " unchanged"; return
    with conn.cursor() as cur: rec["new"], rec["changed"] = upsert(cur, "kev_entries", rows, ["cve_id"])
    rec["new_hash"] = h

def src_nvd_recent(conn, rec, st):
    key = os.environ.get("NVD_API_KEY"); hdr = {"apiKey": key} if key else {}; delay = 0.7 if key else 6.5
    now = utcnow().replace(microsecond=0)
    start = ts(st.get("cursor")) if st.get("cursor") else now - timedelta(days=3)
    if now - start > timedelta(days=110): start = now - timedelta(days=110)
    fmt = lambda d: d.strftime("%Y-%m-%dT%H:%M:%S.000") + "+00:00"
    idx = 0; total = None; seen = 0; new = ch = 0; complete = False; pages = 0
    while pages < 8:
        r = http_get(NVD_URL, params={"lastModStartDate": fmt(start), "lastModEndDate": fmt(now), "resultsPerPage": 2000, "startIndex": idx}, headers=hdr, timeout=(10, 120))
        rec["http_status"] = r.status_code; r.raise_for_status(); rec["bytes"] += len(r.content); pages += 1
        d = r.json(); total = d["totalResults"]
        rows = [parse_nvd_cve(v["cve"]) for v in d.get("vulnerabilities", [])]
        seen += len(rows)
        with conn.cursor() as cur: n, c = upsert(cur, "vulnerabilities", rows, ["cve_id"])
        new += n; ch += c; conn.commit(); idx += len(rows)
        if idx >= total: complete = True; break
        time.sleep(delay)
    rec.update(seen=seen, new=new, changed=ch)
    rec["note"] = f"window {fmt(start)}..{fmt(now)} total={total} pages={pages} {'complete' if complete else 'PARTIAL (cursor not advanced)'}"
    if complete: rec["new_cursor"] = now.isoformat()

def src_nvd_enrich(conn, rec, st):
    """CVSS for KEV CVEs. Primary: NVD hasKev filter (all KEV CVEs in 1-2 requests). Fallback: per-id (10/run)."""
    key = os.environ.get("NVD_API_KEY"); hdr = {"apiKey": key} if key else {}; delay = 0.7 if key else 6.5
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM kev_entries k LEFT JOIN vulnerabilities v USING(cve_id) WHERE v.cve_id IS NULL"); before = cur.fetchone()[0]
    if before == 0:
        rec["note"] = "all KEV CVEs already have NVD data"; rec["http_status"] = 200; return
    try:
        idx = 0; got = 0
        while True:
            r = http_get(f"{NVD_URL}?hasKev&resultsPerPage=2000&startIndex={idx}", headers=hdr, timeout=(10, 180))
            rec["http_status"] = r.status_code; r.raise_for_status(); rec["bytes"] += len(r.content)
            d = r.json(); rows = [parse_nvd_cve(v["cve"]) for v in d.get("vulnerabilities", [])]
            with conn.cursor() as cur: n, c = upsert(cur, "vulnerabilities", rows, ["cve_id"])
            conn.commit(); got += n + c; idx += len(rows)
            if not rows or idx >= d["totalResults"]: break
            time.sleep(delay)
        rec["seen"] = idx; rec["new"] = got; mode = f"hasKev total={d['totalResults']}"
    except Exception as e:
        conn.rollback(); log.warning("hasKev path failed (%s); falling back to per-id", e)
        with conn.cursor() as cur:
            cur.execute("SELECT k.cve_id FROM kev_entries k LEFT JOIN vulnerabilities v USING(cve_id) WHERE v.cve_id IS NULL ORDER BY k.date_added DESC LIMIT %s", (40 if key else 10,))
            ids = [x[0] for x in cur.fetchall()]
        t0 = time.time(); got = 0
        for cid in ids:
            if time.time() - t0 > 100: break
            r = http_get(NVD_URL, params={"cveId": cid}, headers=hdr, timeout=(10, 60)); rec["http_status"] = r.status_code
            r.raise_for_status(); rec["bytes"] += len(r.content)
            vs = r.json().get("vulnerabilities", [])
            if vs:
                with conn.cursor() as cur: n, c = upsert(cur, "vulnerabilities", [parse_nvd_cve(vs[0]["cve"])], ["cve_id"])
                got += n + c
            conn.commit(); time.sleep(delay)
        rec["seen"] = len(ids); rec["new"] = got; mode = "per-id fallback"
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM kev_entries k LEFT JOIN vulnerabilities v USING(cve_id) WHERE v.cve_id IS NULL"); left = cur.fetchone()[0]
    rec["note"] = f"{mode}; kev_without_cvss before={before} remaining={left} (remaining = not in NVD yet or pending, NOT zero risk)"

def src_epss(conn, rec, st):
    with conn.cursor() as cur:
        last = st.get("last_success_at")
        refresh_all = (last is None) or (utcnow() - last > timedelta(hours=20))
        if refresh_all: cur.execute("SELECT cve_id FROM kev_entries ORDER BY cve_id")
        else: cur.execute("SELECT k.cve_id FROM kev_entries k WHERE NOT EXISTS (SELECT 1 FROM epss_scores e WHERE e.cve_id=k.cve_id)")
        ids = [x[0] for x in cur.fetchall()]
    n = 0
    for i in range(0, len(ids), 100):
        r = http_get(EPSS_URL, params={"cve": ",".join(ids[i:i + 100])}); rec["http_status"] = r.status_code; r.raise_for_status(); rec["bytes"] += len(r.content)
        with conn.cursor() as cur:
            for e in r.json().get("data", []):
                cur.execute("INSERT INTO epss_scores(cve_id,score_date,epss,percentile) VALUES (%s,%s,%s,%s) ON CONFLICT (cve_id,score_date) DO UPDATE SET epss=EXCLUDED.epss, percentile=EXCLUDED.percentile, retrieved_at=now()",
                            (e["cve"], e["date"], e["epss"], e["percentile"])); n += 1
        conn.commit(); time.sleep(1)
    rec.update(seen=len(ids), new=n); rec["note"] = f"mode={'refresh_all' if refresh_all else 'missing_only'} requested={len(ids)} stored={n}"

def make_statuspage(vendor, base):
    def fn(conn, rec, st):
        r = http_get(base + "/api/v2/summary.json"); rec["http_status"] = r.status_code; r.raise_for_status(); rec["bytes"] += len(r.content)
        summary = r.json()
        try:
            r2 = http_get(base + "/api/v2/incidents.json"); r2.raise_for_status(); inc = r2.json(); rec["bytes"] += len(r2.content)
        except Exception as e:
            inc = {}; rec["note"] = f"incidents.json failed ({type(e).__name__}); summary only"
        s, comps, incs = parse_statuspage(vendor, summary, inc)
        with conn.cursor() as cur:
            cur.execute("INSERT INTO vendor_status(vendor_id,indicator,description,page_updated_at,checked_at) VALUES (%(vendor_id)s,%(indicator)s,%(description)s,%(page_updated_at)s,now()) ON CONFLICT (vendor_id) DO UPDATE SET indicator=EXCLUDED.indicator,description=EXCLUDED.description,page_updated_at=EXCLUDED.page_updated_at,checked_at=now()", s)
            for c in comps:
                cur.execute("INSERT INTO vendor_components(vendor_id,component_id,name,status,group_name,updated_at,checked_at) VALUES (%(vendor_id)s,%(component_id)s,%(name)s,%(status)s,%(group_name)s,%(updated_at)s,now()) ON CONFLICT (vendor_id,component_id) DO UPDATE SET name=EXCLUDED.name,status=EXCLUDED.status,group_name=EXCLUDED.group_name,updated_at=EXCLUDED.updated_at,checked_at=now()", c)
            rec["new"], rec["changed"] = upsert(cur, "vendor_incidents", incs, ["vendor_id", "incident_id"], touch_col=None)
            ids = [i["incident_id"] for i in incs]
            if ids: cur.execute("UPDATE vendor_incidents SET last_seen_at=now() WHERE vendor_id=%s AND incident_id=ANY(%s)", (vendor, ids))
        rec["seen"] = len(incs); rec["note"] = (rec.get("note") or "") + f" components={len(comps)} indicator={s['indicator']}"
    return fn

def _incident_source(vendor, url, parser):
    def fn(conn, rec, st):
        r = http_get(url); rec["http_status"] = r.status_code; r.raise_for_status(); rec["bytes"] = len(r.content)
        rows = parser(r)
        with conn.cursor() as cur:
            rec["new"], rec["changed"] = upsert(cur, "vendor_incidents", rows, ["vendor_id", "incident_id"], touch_col=None)
            ids = [x["incident_id"] for x in rows]
            if ids: cur.execute("UPDATE vendor_incidents SET last_seen_at=now() WHERE vendor_id=%s AND incident_id=ANY(%s)", (vendor, ids))
        rec["seen"] = len(rows)
        if not rows: rec["note"] = "feed parsed OK, 0 items (feed currently lists no events; this is not a failure)"
    return fn

def src_fx(conn, rec, st):
    r = http_get(FX_URL, params={"base": "USD", "symbols": "INR"}); rec["http_status"] = r.status_code; r.raise_for_status(); rec["bytes"] = len(r.content)
    d = r.json(); rate = d["rates"]["INR"]
    with conn.cursor() as cur:
        cur.execute("INSERT INTO fx_rates(rate_date,base,quote,rate,source,is_official_rbi_fbil) VALUES (%s,'USD','INR',%s,'ecb_via_frankfurter',false) ON CONFLICT (rate_date,base,quote,source) DO UPDATE SET rate=EXCLUDED.rate, retrieved_at=now() RETURNING (xmax = 0)", (d["date"], rate))
        is_new = cur.fetchone()[0]
    rec.update(seen=1, new=1 if is_new else 0, changed=0 if is_new else 1); rec["note"] = f"USD/INR {rate} on {d['date']} (ECB reference, NOT RBI/FBIL)"

def src_probe(conn, rec, st):
    """Official INR reference rates: FBIL rates as displayed on the RBI home page (snapshot kept in data/).
    If parsing fails the source is marked error; the labelled ECB rate stays as fallback. FBIL site itself is a JS app (snapshot only)."""
    r = http_get(RBI_URL); rec["http_status"] = r.status_code; r.raise_for_status(); rec["bytes"] += len(r.content)
    (DATADIR / "probe_rbi.html").write_bytes(r.content)
    rows = parse_rbi_fx(r.content.decode("utf-8", errors="replace"))
    new = 0
    with conn.cursor() as cur:
        for x in rows:
            cur.execute("INSERT INTO fx_rates(rate_date,base,quote,rate,source,is_official_rbi_fbil) VALUES (%s,%s,'INR',%s,'fbil_via_rbi_homepage',true) "
                        "ON CONFLICT (rate_date,base,quote,source) DO UPDATE SET rate=EXCLUDED.rate, retrieved_at=now() RETURNING (xmax = 0)",
                        (x["rate_date"], x["base"], x["rate"]))
            new += 1 if cur.fetchone()[0] else 0
    usd = next(x for x in rows if x["base"] == "USD")
    try:
        f = http_get("https://www.fbil.org.in/"); (DATADIR / "probe_fbil.html").write_bytes(f.content); rec["bytes"] += len(f.content)
    except Exception: pass
    rec["seen"] = len(rows); rec["new"] = new; rec["changed"] = len(rows) - new
    rec["note"] = f"FBIL via RBI home page: USD/INR {usd['rate']} as at {usd['rate_date']}; {len(rows)} currencies"

def build_sources():
    s = [("cisa_kev", src_kev), ("nvd_recent", src_nvd_recent), ("nvd_kev_enrich", src_nvd_enrich), ("epss_kev", src_epss),
         ("fx_usd_inr", src_fx), ("probe_rbi_fbil", src_probe)]
    for k, (n, b) in STATUSPAGE.items(): s.append((f"sp_{k}", make_statuspage(k, b)))
    s.append(("slack_status", _incident_source("slack", "https://slack-status.com/api/v2.0.0/current", lambda r: parse_slack(r.json()))))
    s.append(("aws_rss", _incident_source("aws", "https://status.aws.amazon.com/rss/all.rss", lambda r: parse_rss("aws", r.content))))
    s.append(("azure_rss", _incident_source("azure", "https://rssfeed.azure.status.microsoft/en-us/status/feed/", lambda r: parse_rss("azure", r.content))))
    s.append(("gcp_incidents", _incident_source("gcp", "https://status.cloud.google.com/incidents.json", lambda r: parse_gcp(r.json()))))
    return s

# ---------------------------------------------------------------- runner
def run_source(conn, run_id, sid, fn):
    with conn.cursor() as cur:
        cur.execute("SELECT cursor,last_hash,last_success_at FROM sources WHERE source_id=%s", (sid,)); c = cur.fetchone()
    st = dict(cursor=c[0], last_hash=c[1], last_success_at=c[2])
    rec = dict(http_status=None, bytes=0, seen=0, new=0, changed=0, note=None, error=None)
    t0 = time.time()
    try:
        fn(conn, rec, st); conn.commit()
    except Exception as e:
        conn.rollback(); rec["error"] = f"{type(e).__name__}: {e}"[:500]; log.error("source %s failed: %s", sid, rec["error"])
    ms = int((time.time() - t0) * 1000)
    with conn.cursor() as cur:
        cur.execute("INSERT INTO source_fetch_log(run_id,source_id,http_status,bytes,rows_seen,rows_new,rows_changed,duration_ms,error,note) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (run_id, sid, rec["http_status"], rec["bytes"], rec["seen"], rec["new"], rec["changed"], ms, rec["error"], rec["note"]))
        if rec["error"]:
            cur.execute("UPDATE sources SET last_attempt_at=now(), last_status='error', last_error=%s WHERE source_id=%s", (rec["error"], sid))
        else:
            cur.execute("UPDATE sources SET last_attempt_at=now(), last_success_at=now(), last_status='ok', last_error=NULL, last_rows=%s, note=%s, last_hash=COALESCE(%s,last_hash), cursor=COALESCE(%s,cursor) WHERE source_id=%s",
                        (rec["seen"], rec["note"], rec.get("new_hash"), rec.get("new_cursor"), sid))
    conn.commit()
    log.info("%-15s %s seen=%s new=%s changed=%s %dms %s", sid, "ERR" if rec["error"] else "ok ", rec["seen"], rec["new"], rec["changed"], ms, rec["error"] or rec["note"] or "")
    return not rec["error"]

LOCK = LOGDIR / "ingest.lock"
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", action="store_true"); ap.add_argument("--list", action="store_true")
    ap.add_argument("--report", action="store_true"); ap.add_argument("--only")
    a = ap.parse_args(); setup_logging()
    if a.init:
        with connect() as conn:
            conn.execute((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8")); conn.commit()
            with conn.cursor() as cur: register(cur)
            conn.commit()
        log.info("schema applied + sources registered"); print("init ok"); return 0
    if a.report:
        from report import build_report; return build_report(connect)
    if LOCK.exists() and time.time() - LOCK.stat().st_mtime < 20 * 60:
        log.warning("skipped: another run holds the lock (%s)", LOCK); return 0
    LOCK.write_text(f"{os.getpid()} {utcnow().isoformat()}")
    try:
        only = set(a.only.split(",")) if a.only else None
        conn = connect()
        conn.execute((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8")); conn.commit()
        with conn.cursor() as cur:
            register(cur); cur.execute("INSERT INTO ingest_runs(status,host) VALUES ('running',%s) RETURNING run_id", (socket.gethostname(),)); run_id = cur.fetchone()[0]
        conn.commit()
        ok = fail = 0
        for sid, fn in build_sources():
            if only and sid not in only: continue
            (run_source(conn, run_id, sid, fn) and (ok := ok + 1)) or (fail := fail + 1)
        status = "ok" if fail == 0 else ("failed" if ok == 0 else "partial")
        with conn.cursor() as cur: cur.execute("UPDATE ingest_runs SET finished_at=now(),status=%s,sources_ok=%s,sources_failed=%s WHERE run_id=%s", (status, ok, fail, run_id))
        conn.commit(); log.info("run %s finished status=%s ok=%s failed=%s", run_id, status, ok, fail)
        try:
            from report import build_report; build_report(connect)
        except Exception as e: log.warning("report failed: %s", e)
        return 0 if status != "failed" else 2
    finally:
        try: LOCK.unlink()
        except OSError: pass

if __name__ == "__main__":
    sys.exit(main())
