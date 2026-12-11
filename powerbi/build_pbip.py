"""Generate the SENTINEL Power BI project (PBIP: TMDL semantic model + PBIR report) from one spec.
DirectQuery to PostgreSQL (database 'sentinel', read-only role sentinel_report); 7 report pages; isometric SVG images via DAX
measures with data category ImageUrl. Re-run after changing the spec:  python powerbi/build_pbip.py
Desktop verification (open, credentials, auto page refresh) is an owner step - see docs/POWERBI.md."""
import json, shutil, sys, uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
OUT = HERE / "SENTINEL"
SPEC = json.loads((HERE / "model_spec.json").read_text(encoding="utf-8"))
NS = uuid.UUID("6f1c2a52-6c55-4d6b-9b5a-5e1d8c0a7f11")
gid = lambda *k: str(uuid.uuid5(NS, "|".join(k)))
T = "\t"
SCH = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition"

TYPES = {"bigint": "int64", "integer": "int64", "smallint": "int64", "numeric": "double", "text": "string", "boolean": "boolean",
         "date": "dateTime", "timestamp with time zone": "dateTime"}
FMT = {"date": "dd mmm yyyy", "timestamp with time zone": "dd mmm yyyy hh:nn"}

# ------------------------------------------------------------------ measures (table -> [(name, dax, format, category)])
img = lambda key_expr: f'LOOKUPVALUE ( pbi_assets[data_uri], pbi_assets[asset_key], {key_expr} )'
MEASURES = {
    "pbi_kpi": [
        ("Clients Impacted", "MAX ( pbi_kpi[clients_impacted] )", "0", None),
        ("Clients Total", "MAX ( pbi_kpi[clients_total] )", "0", None),
        ("Clients Impacted Label", 'FORMAT ( [Clients Impacted], "0" ) & " / " & FORMAT ( [Clients Total], "0" )', None, None),
        ("Services Impacted", "MAX ( pbi_kpi[services_impacted] )", "0", None),
        ("Active Incidents", "MAX ( pbi_kpi[active_incidents] )", "0", None),
        ("KEV Matches", "MAX ( pbi_kpi[kev_matches] )", "0", None),
        ("KEV Added 30d", "MAX ( pbi_kpi[kev_added_30d] )", "0", None),
        ("Sources OK", "MAX ( pbi_kpi[sources_ok] )", "0", None),
        ("Sources Total", "MAX ( pbi_kpi[sources_total] )", "0", None),
        ("Sources Healthy Label", 'FORMAT ( [Sources OK], "0" ) & " / " & FORMAT ( [Sources Total], "0" )', None, None),
        ("Last Ingest", "MAX ( pbi_kpi[last_ingest_at] )", "dd mmm hh:nn", None),
        ("Last Engine Run", "MAX ( pbi_kpi[last_engine_at] )", "dd mmm hh:nn", None),
        ("Queried At", "MAX ( pbi_kpi[queried_at] )", "hh:nn:ss", None),
    ] + [(f"Page Image {k}", img(f'"page_{k}"'), None, "ImageUrl") for k in
         ("command_center", "cloud_vendor", "digital_twin", "cyber_risk", "counterfactual", "sla_recovery", "data_reliability")],
    "pbi_vendor_live": [
        ("Vendor Live State", 'IF ( HASONEVALUE ( pbi_vendor_live[vendor_id] ), SELECTEDVALUE ( pbi_vendor_live[live_state] ), "Select one vendor" )', None, None),
        ("Provider Image", img('SELECTEDVALUE ( pbi_vendor_live[provider_asset_key], "risk_unknown" )'), None, "ImageUrl"),
        ("Risk Image", img('LOOKUPVALUE ( pbi_dim_state[risk_asset_key], pbi_dim_state[state], SELECTEDVALUE ( pbi_vendor_live[live_state], "UNKNOWN" ) )'), None, "ImageUrl"),
        ("Vendor Open Incidents", "SUM ( pbi_vendor_live[open_incidents] )", "0", None),
        ("Vendors Not Healthy", 'CALCULATE ( COUNTROWS ( pbi_vendor_live ), NOT pbi_vendor_live[live_state] IN { "HEALTHY", "NO_REPORTED_ISSUE" } ) + 0', "0", None),
    ],
    "pbi_vendor_mttr": [
        ("MTTR Median (h)", "MAX ( pbi_vendor_mttr[mttr_median_hours] )", "0.00", None),
        ("MTTR p90 (h)", "MAX ( pbi_vendor_mttr[mttr_p90_hours] )", "0.00", None),
        ("Incidents 30d", "SUM ( pbi_vendor_mttr[incidents_30d] )", "0", None),
    ],
    "pbi_fact_incident": [
        ("Incidents", "COUNTROWS ( pbi_fact_incident )", "0", None),
        ("Open Incidents", "CALCULATE ( COUNTROWS ( pbi_fact_incident ), pbi_fact_incident[is_open] = TRUE () ) + 0", "0", None),
        ("Quarantined Timings", 'CALCULATE ( COUNTROWS ( pbi_fact_incident ), LEFT ( pbi_fact_incident[duration_basis], 7 ) = "UNKNOWN" ) + 0', "0", None),
    ],
    "pbi_fact_kev": [
        ("KEV Rows", "COUNTROWS ( pbi_fact_kev )", "0", None),
        ("KEV Past CISA Due", 'CALCULATE ( COUNTROWS ( pbi_fact_kev ), pbi_fact_kev[clock_status] = "OVERDUE" ) + 0', "0", None),
        ("KEV Due 14d", 'CALCULATE ( COUNTROWS ( pbi_fact_kev ), pbi_fact_kev[clock_status] IN { "DUE_7D", "DUE_14D" } ) + 0', "0", None),
        ("KEV Known Ransomware", 'CALCULATE ( COUNTROWS ( pbi_fact_kev ), pbi_fact_kev[ransomware_use] = "Known" ) + 0', "0", None),
        ("Avg Impact Score", "AVERAGE ( pbi_fact_kev[impact_score] )", "0.0", None),
    ],
    "pbi_node_state": [
        ("Node Risk Image", img('SELECTEDVALUE ( pbi_node_state[risk_asset_key], "risk_unknown" )'), None, "ImageUrl"),
        ("Services Not OK", 'CALCULATE ( COUNTROWS ( pbi_node_state ), pbi_node_state[node_type] = "service", NOT pbi_node_state[state] IN { "HEALTHY", "NO_REPORTED_ISSUE" } ) + 0', "0", None),
        ("Twin Computed At", "MAX ( pbi_node_state[computed_at] )", "dd mmm yyyy hh:nn", None),
    ],
    "pbi_sla": [
        ("Estimated Credit INR", "SUM ( pbi_sla[credit_inr] )", "\\₹ #,0", None),
        ("SLA Rows Unknown", 'CALCULATE ( COUNTROWS ( pbi_sla ), pbi_sla[status] = "UNKNOWN" ) + 0', "0", None),
    ],
    "pbi_ingest_runs": [
        ("Runs 24h", "CALCULATE ( COUNTROWS ( pbi_ingest_runs ), pbi_ingest_runs[started_at] >= NOW () - 1 ) + 0", "0", None),
        ("Runs Not OK 24h", 'CALCULATE ( COUNTROWS ( pbi_ingest_runs ), pbi_ingest_runs[started_at] >= NOW () - 1, pbi_ingest_runs[status] <> "ok" ) + 0', "0", None),
        ("Avg Run Seconds", "AVERAGE ( pbi_ingest_runs[duration_s] )", "0", None),
    ],
    "pbi_cf_options": [
        ("Hourly Exposure INR", "[Hourly Exposure Value] * [Affected Fraction Value]", "\\₹ #,0", None),
        ("Wait Cost INR", "[Hourly Exposure INR] * [Outage Hours Value]", "\\₹ #,0", None),
        ("Switching Cost INR", '''VAR cur = SELECTEDVALUE ( pbi_cf_options[switching_currency] )
VAR rate = IF ( cur = "INR", 1, SELECTEDVALUE ( pbi_cf_options[switching_fx_rate] ) )
RETURN IF ( ISBLANK ( rate ), BLANK (), SELECTEDVALUE ( pbi_cf_options[switching_amount] ) * rate )''', "\\₹ #,0", None),
        ("Option Cost INR", '''VAR ok = SELECTEDVALUE ( pbi_cf_options[feasible] ) && SELECTEDVALUE ( pbi_cf_options[safety_ok] )
VAR act = SELECTEDVALUE ( pbi_cf_options[activation_hours] )
VAR res = SELECTEDVALUE ( pbi_cf_options[residual_fraction] )
VAR H = [Outage Hours Value]
VAR R = [Hourly Exposure INR]
VAR sw = [Switching Cost INR]
RETURN IF ( NOT ok || ISBLANK ( sw ), BLANK (), sw + R * ( MIN ( act, H ) + res * MAX ( H - act, 0 ) ) )''', "\\₹ #,0", None),
        ("Saving vs Wait INR", "IF ( ISBLANK ( [Option Cost INR] ), BLANK (), [Wait Cost INR] - [Option Cost INR] )", "\\₹ #,0", None),
        ("Break-even Hours", '''VAR ok = SELECTEDVALUE ( pbi_cf_options[feasible] ) && SELECTEDVALUE ( pbi_cf_options[safety_ok] )
VAR act = SELECTEDVALUE ( pbi_cf_options[activation_hours] )
VAR res = SELECTEDVALUE ( pbi_cf_options[residual_fraction] )
VAR R = [Hourly Exposure INR]
RETURN IF ( NOT ok || R <= 0 || res >= 1 || ISBLANK ( [Switching Cost INR] ), BLANK (), act + [Switching Cost INR] / ( R * ( 1 - res ) ) )''', "0.00", None),
        ("Option Rank", '''VAR me = [Option Cost INR]
VAR sid = SELECTEDVALUE ( pbi_cf_options[service_id] )
VAR peers = ADDCOLUMNS ( CALCULATETABLE ( VALUES ( pbi_cf_options[option_id] ), ALL ( pbi_cf_options ), pbi_cf_options[service_id] = sid ),
    "@cost", VAR o = pbi_cf_options[option_id]
             RETURN CALCULATE ( [Option Cost INR], ALL ( pbi_cf_options ), pbi_cf_options[option_id] = o ) )
RETURN IF ( ISBLANK ( me ), BLANK (), COUNTROWS ( FILTER ( peers, NOT ISBLANK ( [@cost] ) && [@cost] < me ) ) + 1 )''', "0", None),
        ("Decision Label", '''VAR best = MINX ( VALUES ( pbi_cf_options[option_id] ), [Option Cost INR] )
RETURN IF ( NOT HASONEVALUE ( pbi_cf_options[service_id] ), "Select one service",
    IF ( ISBLANK ( best ) || best >= [Wait Cost INR], "Waiting is cheapest", "Fallback beats waiting" ) )''', None, None),
    ],
}
from measures_extra import add_measures, CALC_COLS  # noqa: E402
add_measures(MEASURES)
# what-if parameters: (table, min, max, step, default)
WHATIF = [("Hourly Exposure", 0, 500000, 5000, 250000), ("Affected Fraction", 0, 1, 0.05, 0.8), ("Outage Hours", 0, 24, 0.25, 3)]

RELS = [("pbi_fact_incident", "vendor_id", "pbi_dim_vendor", "vendor_id"), ("pbi_fact_incident", "start_date_key", "pbi_dim_date", "date_key"),
        ("pbi_vendor_live", "vendor_id", "pbi_dim_vendor", "vendor_id"), ("pbi_vendor_mttr", "vendor_id", "pbi_dim_vendor", "vendor_id"),
        ("pbi_fact_kev", "service_id", "pbi_dim_node", "node_id"), ("pbi_node_state", "node_id", "pbi_dim_node", "node_id"),
        ("pbi_blast", "client_id", "pbi_dim_node", "node_id"), ("pbi_decision_ranking", "service_id", "pbi_dim_node", "node_id"),
        ("pbi_cf_options", "service_id", "pbi_dim_node", "node_id"), ("pbi_ingest_runs", "run_date_key", "pbi_dim_date", "date_key"),
        ("pbi_sla", "vendor_id", "pbi_dim_vendor", "vendor_id")]


def q(name):
    return f"'{name}'" if not name.replace("_", "").isalnum() else name


def tmdl_table(view, cols):
    L = [f"table {view}", f"{T}lineageTag: {gid('t', view)}", ""]
    for name, dax, fmt, cat in MEASURES.get(view, []):
        if "\n" in dax:
            body = "\n".join(T * 3 + ln for ln in dax.splitlines())
            L.append(f"{T}measure {q(name)} = ```\n{body}\n{T*3}```")
        else:
            L.append(f"{T}measure {q(name)} = {dax}")
        if fmt:
            L.append(f"{T*2}formatString: {fmt}")
        if cat:
            L.append(f"{T*2}dataCategory: {cat}")
        L += [f"{T*2}lineageTag: {gid('m', view, name)}", ""]
    for c, t in cols:
        L += [f"{T}column {q(c)}", f"{T*2}dataType: {TYPES[t]}"]
        if t in FMT:
            L.append(f"{T*2}formatString: {FMT[t]}")
        if c == "data_uri":
            L.append(f"{T*2}dataCategory: ImageUrl")
        L += [f"{T*2}lineageTag: {gid('c', view, c)}", f"{T*2}summarizeBy: none", f"{T*2}sourceColumn: {c}", "",
              f"{T*2}annotation SummarizationSetBy = Automatic", ""]
    for cname, cdax, ctype in CALC_COLS.get(view, []):
        L += [f"{T}column {q(cname)} = {cdax}", f"{T*2}dataType: {ctype}", f"{T*2}lineageTag: {gid('cc', view, cname)}", f"{T*2}summarizeBy: none", ""]
    L += [f"{T}partition {view} = m", f"{T*2}mode: directQuery", f"{T*2}source =",
          f"{T*4}let", f'{T*5}Source = PostgreSQL.Database(Server, Database),', f'{T*5}T = Source{{[Schema="public",Item="{view}"]}}[Data]',
          f"{T*4}in", f"{T*5}T", "", f"{T}annotation PBI_ResultType = Table", ""]
    return "\n".join(L)


def tmdl_whatif(name, lo, hi, step, default):
    v = f"{name} Value"
    return "\n".join([f"table '{name}'", f"{T}lineageTag: {gid('w', name)}", "",
                      f"{T}measure '{v}' = SELECTEDVALUE ( '{name}'[{name}], {default} )", f"{T*2}lineageTag: {gid('wm', name)}", "",
                      f"{T}column '{name}'", f"{T*2}dataType: double", f"{T*2}lineageTag: {gid('wc', name)}", f"{T*2}summarizeBy: none",
                      f"{T*2}sourceColumn: [Value]", "", f"{T*2}extendedProperty ParameterMetadata =", f"{T*4}{{", f'{T*5}"version": 0', f"{T*4}}}", "",
                      f"{T*2}annotation SummarizationSetBy = User", "",
                      f"{T}partition '{name}' = calculated", f"{T*2}mode: import", f"{T*2}source = GENERATESERIES({lo}, {hi}, {step})", "",
                      f"{T}annotation PBI_Id = {gid('wid', name).replace('-', '')}", ""])


def tmdl_list_param(name, values):
    v = f"{name} Value"
    return "\n".join([f"table '{name}'", f"{T}lineageTag: {gid('w', name)}", "",
                      f"{T}measure '{v}' = SELECTEDVALUE ( '{name}'[{name}], 30 )", f"{T*2}lineageTag: {gid('wm', name)}", "",
                      f"{T}column '{name}'", f"{T*2}dataType: int64", f"{T*2}lineageTag: {gid('wc', name)}", f"{T*2}summarizeBy: none",
                      f"{T*2}sourceColumn: [Value]", "", f"{T*2}annotation SummarizationSetBy = User", "",
                      f"{T}partition '{name}' = calculated", f"{T*2}mode: import", f"{T*2}source = {{{', '.join(str(x) for x in values)}}}", "",
                      f"{T}annotation PBI_Id = {gid('wid', name).replace('-', '')}", ""])


LISTS = [("Trend Window", [7, 30, 90])]


def edge_rows():
    """Dependency edges from the configured (hypothetical) stack - configuration, not live data."""
    import yaml
    cfg = yaml.safe_load((HERE.parent / "config" / "stack.yaml").read_text(encoding="utf-8"))
    names = {}
    for grp in ("components", "nodes", "clients"):
        for n in cfg.get(grp, []):
            names[n["id"]] = n["name"]
    rows = []
    for grp in ("nodes", "clients"):
        for n in cfg.get(grp, []):
            for dep in n.get("depends_on", []):
                rows.append((n["id"], names[n["id"]], n.get("mode", "ALL"), dep, names[dep]))
    return rows


def tmdl_edges():
    rows = edge_rows()
    cols = [("Node Id", "string"), ("Node", "string"), ("Logic", "string"), ("Depends On Id", "string"), ("Depends On", "string")]
    esc = lambda x: '"' + x.replace('"', '""') + '"'
    body = ", ".join("{" + ", ".join(esc(x) for x in r) + "}" for r in rows)
    dt = "DATATABLE ( " + ", ".join(f'"{c}", STRING' for c, _ in cols) + ", { " + body + " } )"
    L = [f"table 'Dependency Edges'", f"{T}lineageTag: {gid('t', 'edges')}", ""]
    for nm, dax in EDGE_MEASURES:
        L += [f"{T}measure '{nm}' = {dax}", f"{T*2}lineageTag: {gid('em', nm)}", ""]
    for c, ty in cols:
        L += [f"{T}column '{c}'", f"{T*2}dataType: {ty}", f"{T*2}lineageTag: {gid('ec', c)}", f"{T*2}summarizeBy: none", f"{T*2}sourceColumn: [{c}]", "",
              f"{T*2}annotation SummarizationSetBy = Automatic", ""]
    L += [f"{T}partition 'Dependency Edges' = calculated", f"{T*2}mode: import", f"{T*2}source = {dt}", "", f"{T}annotation PBI_Id = {gid('wid', 'edges').replace('-', '')}", ""]
    return "\n".join(L)


from measures_extra import EDGE_MEASURES  # noqa: E402


def build_model(root):
    d = root / "SENTINEL.SemanticModel" / "definition"; (d / "tables").mkdir(parents=True)
    (root / "SENTINEL.SemanticModel" / "definition.pbism").write_text(json.dumps({"version": "4.0", "settings": {}}, indent=2), encoding="utf-8")
    (d / "database.tmdl").write_text("database\n\tcompatibilityLevel: 1601\n", encoding="utf-8")
    tables = list(SPEC) + [w[0] for w in WHATIF] + [x[0] for x in LISTS] + ["Dependency Edges"]
    (d / "model.tmdl").write_text("model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tsourceQueryCulture: en-IN\n"
                                  "\tdiscourageImplicitMeasures\n\n" + "".join(f"ref table {q(t)}\n" for t in tables) + "\nref cultureInfo en-US\n", encoding="utf-8")
    (d / "expressions.tmdl").write_text(
        f'expression Server = "localhost" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n\tlineageTag: {gid("e", "Server")}\n\n'
        f'\tannotation PBI_ResultType = Text\n\n'
        f'expression Database = "sentinel" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n\tlineageTag: {gid("e", "Database")}\n\n'
        f'\tannotation PBI_ResultType = Text\n', encoding="utf-8")
    (d / "cultures").mkdir(); (d / "cultures" / "en-US.tmdl").write_text("cultureInfo en-US\n", encoding="utf-8")
    for v, cols in SPEC.items():
        (d / "tables" / f"{v}.tmdl").write_text(tmdl_table(v, cols), encoding="utf-8")
    for w in WHATIF:
        (d / "tables" / f"{w[0]}.tmdl").write_text(tmdl_whatif(*w), encoding="utf-8")
    for ln, vals in LISTS:
        (d / "tables" / f"{ln}.tmdl").write_text(tmdl_list_param(ln, vals), encoding="utf-8")
    (d / "tables" / "Dependency Edges.tmdl").write_text(tmdl_edges(), encoding="utf-8")
    rel = []
    for ft, fc, tt, tc in RELS + [("Dependency Edges", "Node Id", "pbi_node_state", "node_id")]:
        rel += [f"relationship {gid('r', ft, fc, tt, tc)}", f"\tfromColumn: {q(ft)}.{q(fc)}", f"\ttoColumn: {q(tt)}.{q(tc)}", ""]
    (d / "relationships.tmdl").write_text("\n".join(rel), encoding="utf-8")


# ------------------------------------------------------------------ report
def lit(v):
    return {"expr": {"Literal": {"Value": v}}}


def proj(entity, prop, kind, label=None):
    key = "Measure" if kind == "m" else "Column"
    p = {"field": {key: {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}, "queryRef": f"{entity}.{prop}", "nativeQueryRef": prop}
    if label:
        p["displayName"] = label
    return p


# ------------------------------------------------------------------ premium monochrome layout (1280 x 720)
GREY, CARD_BG, EDGE, SEC, TXT, CANVAS = "#B8BDC7", "#17191D", "#30343B", "#202329", "#F5F5F5", "#08090B"
STATUS_COL = {"HEALTHY": "#22C55E", "NO_REPORTED_ISSUE": "#86EFAC", "OK": "#22C55E", "ok": "#22C55E", "UNKNOWN": "#8A8F98", "AT_RISK": "#FBBF24", "DEGRADED": "#F59E0B",
              "STALE": "#F59E0B", "CRITICAL": "#EF4444", "FAILED": "#EF4444", "OVERDUE": "#EF4444", "DUE_7D": "#F59E0B", "DUE_14D": "#FBBF24"}
IMPACT_COL = {"none": "#8A8F98", "minor": "#FBBF24", "major": "#F59E0B", "critical": "#EF4444", "maintenance": "#B8BDC7"}
SEV_COL = {"CRITICAL": "#EF4444", "HIGH": "#F97316", "MEDIUM": "#F59E0B", "LOW": "#8A8F98", "Unknown": "#4B5563"}
LABELS = {"client_name": "Client Project", "affected_services": "Affected Services", "hours_to_sla_breach": "Estimated Hours to SLA Breach", "vendor_id": "Vendor", "history_days": "History Coverage (Days)",
          "history_quality": "History Quality", "resolved_incidents": "Resolved", "uptime_status": "Uptime Status", "cvss_score": "CVSS Score", "epss_percentile": "EPSS Percentile",
          "root_causes": "Root Causes", "clock_status": "Deadline Status", "sources_failed": "Sources Failed", "duration_s": "Duration (s)", "last_success_at": "Last Success", "Minutes Since Success": "Min. ago", "node_name": "Node", "node_type": "Layer Type", "classification": "Classification",
          "depth": "Disruption Depth", "cve_id": "CVE", "service_id": "Service", "vendor_project": "Vendor / Project", "product": "Product", "due_date": "CISA Due (US)", "days_left": "Days to Due Date",
          "impact_score": "Business Impact Score", "name": "Name", "kind": "Type", "minutes_since_success": "Minutes Since Update", "last_rows": "Rows", "last_error": "Last Error",
          "service": "Service", "month": "Month", "status": "Status", "uptime_pct": "Uptime %", "credit_pct": "Credit %", "credit_inr": "Est. Credit (INR)", "eligibility": "Eligibility",
          "claim_deadline": "Claim Deadline", "priority": "Priority", "text": "Recommended Action", "vendor_name": "Vendor", "approval_role": "Approver", "service_name": "Business Service", "run_date_key": "Date",
          "started_at": "Run Started", "date_key": "Date", "Decision Reason": "Reasoning (scenario estimate, decision support only)", "Option Rank": "Rank", "Option Cost INR": "Option Cost (INR)", "Wait Cost Chart": "Wait Cost (INR)", "Saving vs Wait INR": "Saving vs Waiting (INR)", "Break-even Hours": "Break-even (h)", "open_incidents": "Open Incidents", "state": "State", "impact": "Impact", "cvss_severity": "CVSS Severity", "ransomware_use": "Ransomware Use"}
NAV = [("command_center", "Overview"), ("cloud_vendor", "Vendors"), ("digital_twin", "Digital Twin"), ("cyber_risk", "Cyber Risk"),
       ("counterfactual", "Decisions"), ("sla_recovery", "SLA Recovery"), ("data_reliability", "Data Health")]
CW, CH, DX, DY = 1366, 768, 16, 50      # 16:9 canvas; content (1232 wide) centred; DY clears header + status tiles
MX = 16                                  # left margin of the header and status tiles (= content left edge)      # 16:9 canvas; content is shifted below the global header + live-status strip
SUBTITLE = {"command_center": "Observed public data against a labelled sample stack",
            "cloud_vendor": "Vendor status, incident history and time to resolve, with history quality",
            "digital_twin": "Components > shared infrastructure > services > clients",
            "cyber_risk": "CISA KEV matches - a past due date is a federal deadline, not proof of an unpatched asset",
            "counterfactual": "Wait or fall back? Scenario estimate from editable assumptions",
            "sla_recovery": "Estimated credit and claim windows - UNKNOWN is never counted as zero",
            "data_reliability": "Source health, freshness and ingestion runs, shown as they are"}


def white(c="#F5F5F5"):
    return {"solid": {"color": lit(f"'{c}'")}}


def colour_points(entity, prop, mapping):
    out = []
    for val, col in mapping.items():
        out.append({"properties": {"fill": white(col)},
                    "selector": {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}},
                                                                      "Right": {"Literal": {"Value": f"'{val}'"}}}}}]}})
    return out


def flt(name, entity, prop, values, negate=False):
    inn = {"In": {"Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": prop}}],
                  "Values": [[{"Literal": {"Value": v}}] for v in values]}}
    cond = {"Not": {"Expression": inn}} if negate else inn
    return {"name": name, "type": "Categorical", "field": {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}},
            "filter": {"Version": 2, "From": [{"Name": "t", "Entity": entity, "Type": 0}], "Where": [{"Condition": cond}]}}


def textbox(name, pos, text, size, color, bold, tab, align=None, sub=None):
    def para(t, sz, col, b):
        d = {"textRuns": [{"value": t, "textStyle": {"fontSize": f"{sz}pt", "fontWeight": "bold" if b else "normal", "color": col, "fontFamily": "Segoe UI"}}]}
        if align:
            d["horizontalTextAlignment"] = align
        return d
    paras = [para(text, size, color, bold)] + ([para(sub, 9, GREY, False)] if sub else [])
    return {"$schema": f"{SCH}/visualContainer/1.0.0/schema.json", "name": name,
            "position": {"x": pos[0], "y": pos[1], "z": tab, "width": pos[2], "height": pos[3], "tabOrder": tab},
            "visual": {"visualType": "textbox", "query": {"queryState": {}},
                       "objects": {"general": [{"properties": {"paragraphs": paras}}]},
                       "visualContainerObjects": {"general": [{"properties": {"altText": lit("'" + text.replace("'", "''")[:120] + " (heading)'")}}],
                                                  "background": [{"properties": {"show": lit("false")}}]}}}


def navbutton(name, pos, label, target, active, tab):
    fill, fc = ("#F5F5F5", "#08090B") if active else (SEC, "#F5F5F5")
    return {"$schema": f"{SCH}/visualContainer/1.0.0/schema.json", "name": name,
            "position": {"x": pos[0], "y": pos[1], "z": tab, "width": pos[2], "height": pos[3], "tabOrder": tab},
            "visual": {"visualType": "actionButton", "query": {"queryState": {}},
                       "objects": {"icon": [{"properties": {"shapeType": lit("'blank'")}, "selector": {"id": "default"}}],
                                   "text": [{"properties": {"text": lit(f"'{label}'"), "fontColor": white(fc), "fontSize": lit("11D"), "bold": lit("true"),
                                                            "horizontalAlignment": lit("'Center'")}, "selector": {"id": "default"}}, {"properties": {"show": lit("true")}}],
                                   "fill": [{"properties": {"fillColor": white(fill), "transparency": lit("0D")}, "selector": {"id": "default"}}, {"properties": {"show": lit("true")}}],
                                   "outline": [{"properties": {"lineColor": white(EDGE), "weight": lit("1D")}, "selector": {"id": "default"}}, {"properties": {"show": lit("true")}}]},
                       "visualContainerObjects": {
                           "general": [{"properties": {"altText": lit(f"'Go to the {label} page'")}}],
                           "visualLink": [{"properties": {"show": lit("true"), "type": lit("'PageNavigation'"), "navigationSection": lit(f"'{target}'")}}]}}}


def visual(name, vtype, pos, fields, title, alt, tab, opts=None):
    """fields: role -> [(entity, prop, 'm'|'c')]; opts: objects (merged into visual.objects), filters, wrap"""
    opts = opts or {}
    qs = {role: {"projections": [proj(f[0], f[1], f[2], LABELS.get(f[1])) for f in fl]} for role, fl in fields.items()}
    v = {"$schema": f"{SCH}/visualContainer/1.0.0/schema.json", "name": name,
         "position": {"x": pos[0], "y": pos[1], "z": tab, "width": pos[2], "height": pos[3], "tabOrder": tab},
         "visual": {"visualType": vtype, "query": {"queryState": qs},
                    "objects": {}, "visualContainerObjects": {
                        "title": [{"properties": {"show": lit("true"), "text": lit(f"'{title}'"), "fontColor": white(GREY), "fontSize": lit("10D")}}],
                        "background": [{"properties": {"show": lit("true"), "color": white(CARD_BG), "transparency": lit("0D")}}],
                        "border": [{"properties": {"show": lit("true"), "color": white(EDGE), "radius": lit("10D")}}],
                        "general": [{"properties": {"altText": lit("'" + alt.replace("'", "''") + "'")}}]},
                    "drillFilterOtherVisuals": True}}
    o = v["visual"]["objects"]
    if opts.get("sort"):
        e, pr, kd = opts["sort"][:3]
        v["visual"]["query"]["sortDefinition"] = {"sort": [{"field": {("Measure" if kd == "m" else "Column"): {"Expression": {"SourceRef": {"Entity": e}}, "Property": pr}},
                                                            "direction": opts.get("dir", "Descending")}]}
    v["visual"]["visualContainerObjects"]["visualHeader"] = [{"properties": {"show": lit("false")}}]      # no hover toolbar covering content
    if opts.get("tile"):
        v["visual"]["visualContainerObjects"]["title"] = [{"properties": {"show": lit("true"), "text": lit(f"'{title}'"), "fontColor": white(GREY), "fontSize": lit("9D")}}]
    if opts.get("notitle"):
        v["visual"]["visualContainerObjects"]["title"] = [{"properties": {"show": lit("false")}}]
    if vtype == "tableEx":
        o["total"] = [{"properties": {"totals": lit("false")}}]
        if opts.get("widths"):
            o["columnWidth"] = [{"properties": {"value": lit(f"{w}D")}, "selector": {"metadata": f"{e}.{pr}"}} for (e, pr), w in opts["widths"].items()]
        o["grid"] = [{"properties": {"gridHorizontal": lit("true"), "gridVertical": lit("false"), "outlineColor": white(EDGE), "rowPadding": lit("3D")}}]
        o["columnHeaders"] = [{"properties": {"fontColor": white(), "backColor": white(SEC), "fontSize": lit(f"{opts.get('tfs', 10)}D"), "bold": lit("true")}}]
        o["values"] = [{"properties": {"fontColorPrimary": white(), "backColorPrimary": white(CARD_BG), "fontColorSecondary": white(),
                                       "backColorSecondary": white("#1B1D22"), "fontSize": lit(f"{opts.get('tfs', 10)}D"), "wordWrap": lit("true")}}]
    if vtype == "card":
        o["categoryLabels"] = [{"properties": {"show": lit("false")}}]
        o["labels"] = [{"properties": {"labelDisplayUnits": lit("1D"), "fontSize": lit(f"{opts.get('fs', 22)}D"), "color": white()}}]   # full INR figures, no K/M
    if vtype == "slicer":
        col = fields["Values"][0]
        o["items"] = [{"properties": {"fontColor": white(), "background": white(CARD_BG), "textSize": lit("11D")}}]
        o["numericInputStyle"] = [{"properties": {"fontColor": white(), "background": white(SEC)}}]
        o["slider"] = [{"properties": {"show": lit("true"), "color": white()}}]
        o["header"] = [{"properties": {"show": lit("false")}}]
        if opts.get("dropdown"):
            o["data"] = [{"properties": {"mode": lit("'Dropdown'")}}]
        if opts.get("default") or opts.get("between"):   # persisted slicer selection (what Desktop writes as objects.general.filter)
            ex = {"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": col[1]}}
            if opts.get("between"):
                cond = {"Between": {"Expression": ex, "LowerBound": {"Literal": {"Value": opts["between"][0]}}, "UpperBound": {"Literal": {"Value": opts["between"][1]}}}}
            else:
                cond = {"In": {"Expressions": [ex], "Values": [[{"Literal": {"Value": opts["default"]}}]]}}
            o["general"] = [{"properties": {"filter": {"filter": {"Version": 2, "From": [{"Name": "t", "Entity": col[0], "Type": 0}], "Where": [{"Condition": cond}]}}}}]
        if opts.get("single"):
            o["selection"] = [{"properties": {"singleSelect": lit("true"), "selectAllCheckboxEnabled": lit("false")}}]
        if col[2] == "c" and col[0].startswith("pbi_") and not opts.get("keep_blank"):      # hide the DirectQuery "(Blank)" member
            opts.setdefault("filters", []).append(flt("noblank_" + name, col[0], col[1], ["null"], negate=True))
    if vtype in ("clusteredBarChart", "clusteredColumnChart", "lineChart", "scatterChart", "donutChart"):
        o["legend"] = [{"properties": {"show": lit("true" if opts.get("legend", vtype in ("donutChart", "scatterChart")) else "false"),
                                       "position": lit("'Bottom'"), "labelColor": white(GREY)}}]
    if vtype in ("clusteredBarChart", "clusteredColumnChart", "lineChart", "scatterChart"):
        o["categoryAxis"] = [{"properties": {"labelColor": white(GREY), "showAxisTitle": lit("false")}}]
        o["valueAxis"] = [{"properties": {"labelColor": white(GREY), "gridlineColor": white("#2A2D33"), "showAxisTitle": lit("false")}}]
    if vtype in ("clusteredBarChart", "clusteredColumnChart"):
        o["labels"] = [{"properties": {"show": lit("true"), "color": white(), "fontSize": lit("9D")}}]
    if vtype == "donutChart":
        o["labels"] = [{"properties": {"show": lit("true"), "color": white(), "fontSize": lit("9D")}}]
    if opts.get("points"):
        o["dataPoint"] = opts["points"]
    if opts.get("objects"):
        o.update(opts["objects"])
    if opts.get("filters"):
        v["filterConfig"] = {"filters": opts["filters"]}
    return v


# ------------------------------------------------------------------ pages
K, M_ = "pbi_kpi", "m"
NS_, BL, VL, VM, FK, SL, IR, SH, CO, VF = ("pbi_node_state", "pbi_blast", "pbi_vendor_live", "pbi_vendor_mttr", "pbi_fact_kev", "pbi_sla",
                                          "pbi_ingest_runs", "pbi_source_health", "pbi_cf_options", "pbi_fact_incident")
DV = "pbi_dim_vendor"
ED = "Dependency Edges"
G = 12            # gutter


def kpis(items, y=68, h=80):
    w = (1232 - G * (len(items) - 1)) // len(items)
    return [("card", (24 + i * (w + G), y, w, h), {"Values": [(it[0], it[1], M_)]}, it[2], it[3], it[4] if len(it) > 4 else {}) for i, it in enumerate(items)]


PAGES = [
    ("command_center", "Executive Command Center", kpis([
        (K, "Clients Impacted Label", "Clients impacted", "Configured hypothetical client projects impacted out of total, live"),
        (K, "Services Impacted", "Services impacted", "Business services degraded or critical, live"),
        (K, "Active Incidents", "Open vendor incidents", "Open vendor incidents in the latest ingestion"),
        (K, "KEV Added 30d", "KEV CVEs added (30 d)", "KEV CVEs matching the stack added in the last 30 days"),
        (VL, "Vendors Not Healthy", "Vendors not healthy", "Vendors whose live state is not healthy or no-reported-issue")]) + [
        ("donutChart", (24, 160, 300, 262), {"Category": [(VF, "impact", "c")], "Y": [(VF, "Incidents", M_)]}, "Vendor incident severity (observed)",
         "Donut of all ingested incidents by vendor-reported impact", {"points": colour_points(VF, "impact", IMPACT_COL)}),
        ("clusteredBarChart", (336, 160, 420, 262), {"Category": [(DV, "vendor_name", "c")], "Y": [(VM, "Incidents 30d", M_)]}, "Vendor incidents, last 30 days (observed)",
         "Vendors ranked by incident count in the last 30 days", {"sort": (VM, "Incidents 30d", "m")}),
        ("tableEx", (768, 160, 488, 262), {"Values": [(NS_, "node_name", "c"), (NS_, "Node Badge", M_), (NS_, "root_causes", "c")]},
         "Business service status (current)", "Current state of each business service with root causes; a zero risk score is not the same as zero impacted services",
         {"filters": [flt("svc_only", NS_, "node_type", ["'service'"])], "widths": {(NS_, "node_name"): 120, (NS_, "Node Badge"): 170, (NS_, "root_causes"): 180}}),
        ("card", (24, 434, 620, 66), {"Values": [(BL, "Client Impact Message", M_)]}, "Configured client impact (hypothetical clients)", "Names impacted configured client projects, or states that none are impacted", {"fs": 12}),
        ("tableEx", (24, 512, 620, 196), {"Values": [(VL, "vendor_name", "c"), (VL, "Vendor Status Badge", M_), (VL, "open_incidents", "c")]},
         "Vendor live state (observed)", "Each vendor's current operational state and open incidents", {"widths": {(VL, "vendor_name"): 200, (VL, "Vendor Status Badge"): 190, (VL, "open_incidents"): 120}}),
        ("tableEx", (656, 434, 600, 274), {"Values": [("pbi_recommendations", "priority", "c"), ("pbi_recommendations", "text", "c")]},
         "Prioritised actions", "Preventive recommendations by priority", {"widths": {("pbi_recommendations", "priority"): 70, ("pbi_recommendations", "text"): 500}})]),
    ("cloud_vendor", "Live Cloud and Vendor Intelligence", [
        ("slicer", (24, 68, 300, 64), {"Values": [(DV, "vendor_name", "c")]}, "Vendor", "Vendor selector dropdown; filters the vendor cards and incident trend", {"dropdown": True, "id": "vsel"}),
        ("slicer", (336, 68, 190, 64), {"Values": [("Trend Window", "Trend Window", "c")]}, "Window (days)", "Choose a 7, 30 or 90 day incident window (default 30)", {"dropdown": True, "single": True, "keep_blank": True, "default": "30L"}),
        ("card", (538, 68, 250, 64), {"Values": [(VL, "Vendor Status Badge", M_)]}, "Live state (selected vendor)", "Live operational state of the selected vendor", {"fs": 13}),
        ("card", (800, 68, 220, 64), {"Values": [(VF, "Incidents in Window", M_)]}, "Incidents in window", "Incidents in the chosen window", {}),
        ("card", (1032, 68, 224, 64), {"Values": [(VM, "MTTR Card", M_)]}, "MTTR median, selected vendor", "Median hours to resolve for one selected vendor; not aggregated across vendors because a median of medians is not a true all-vendor median", {"fs": 14}),
        ("lineChart", (24, 144, 620, 276), {"Category": [("pbi_dim_date", "date_key", "c")], "Y": [(VF, "Incidents Trend (Window)", M_)]}, "Incident trend in the chosen window",
         "Daily incidents inside the 7, 30 or 90 day window for the selected vendor", {}),
        ("clusteredBarChart", (656, 144, 600, 276), {"Category": [(DV, "vendor_name", "c")], "Y": [(VF, "Incidents in Window", M_)]}, "Incident frequency - ALL vendors (chosen window)",
         "All vendors compared by incident count in the chosen window", {"ignore": ["vsel"], "sort": (VF, "Incidents in Window", "m"), "filters": [flt("vend_nn2", DV, "vendor_name", ["null"], negate=True)]}),
        ("clusteredBarChart", (24, 432, 380, 276), {"Category": [(DV, "vendor_name", "c")], "Y": [(VM, "MTTR Median (h)", M_), (VM, "MTTR p90 (h)", M_)]}, "MTTR by vendor - ALL vendors (hours)",
         "Median and p90 time to resolve per vendor", {"ignore": ["vsel"], "legend": True}),
        ("donutChart", (416, 432, 260, 276), {"Category": [(VF, "impact", "c")], "Y": [(VF, "Incidents", M_)]}, "Severity (selected vendor)",
         "Incident impact distribution", {"points": colour_points(VF, "impact", IMPACT_COL)}),
        ("tableEx", (688, 432, 568, 276), {"Values": [(DV, "vendor_name", "c"), (VM, "History Days", M_), (VM, "history_quality", "c"), (VM, "resolved_incidents", "c")]},
         "History coverage (0 incidents is not the same as no history)", "Per-vendor history length and quality", {"ignore": ["vsel"], "widths": {(DV, "vendor_name"): 125, (VM, "History Days"): 100, (VM, "history_quality"): 270, (VM, "resolved_incidents"): 80}})]),
    ("digital_twin", "Business Digital Twin and Cascade", [
        ("card", (24, 68, 200, 72), {"Values": [(NS_, "Nodes Affected", M_)]}, "Nodes affected (any layer)", "Nodes not healthy", {}),
        ("card", (236, 68, 200, 72), {"Values": [(NS_, "Services Not OK", M_)]}, "Services not OK", "Services not healthy", {}),
        ("card", (448, 68, 200, 72), {"Values": [(NS_, "Max Depth", M_)]}, "Active disruption depth", "Deepest level the current disruption has propagated to", {}),
        ("card", (660, 68, 200, 72), {"Values": [(BL, "Clients Exposed", M_)]}, "Client projects exposed", "Configured client projects exposed", {}),
        ("card", (872, 68, 384, 72), {"Values": [(NS_, "Disruption Status", M_)]}, "Disruption status", "Plain-language state of the modelled stack", {"fs": 12}),
        ("tableEx", (24, 152, 238, 400), {"Values": [(NS_, "node_name", "c"), (NS_, "Node Badge", M_)]}, "1 Vendor components", "Nodes of layer 1 Vendor components with their live state; click a node to filter the dependency tables",
         {"id": "L0", "ignore": ["L1", "L2", "L3"], "filters": [flt("lay0", NS_, "Layer", ["'1 Vendor components'"])], "tfs": 9, "widths": {(NS_, "node_name"): 100, (NS_, "Node Badge"): 112}}),
        ("tableEx", (272, 152, 238, 400), {"Values": [(NS_, "node_name", "c"), (NS_, "Node Badge", M_)]}, "2 Shared infrastructure", "Nodes of layer 2 Shared infrastructure with their live state; click a node to filter the dependency tables",
         {"id": "L1", "ignore": ["L0", "L2", "L3"], "filters": [flt("lay1", NS_, "Layer", ["'2 Shared infrastructure'"])], "tfs": 9, "widths": {(NS_, "node_name"): 100, (NS_, "Node Badge"): 112}}),
        ("tableEx", (520, 152, 238, 400), {"Values": [(NS_, "node_name", "c"), (NS_, "Node Badge", M_)]}, "3 Business services", "Nodes of layer 3 Business services with their live state; click a node to filter the dependency tables",
         {"id": "L2", "ignore": ["L0", "L1", "L3"], "filters": [flt("lay2", NS_, "Layer", ["'3 Business services'"])], "tfs": 9, "widths": {(NS_, "node_name"): 100, (NS_, "Node Badge"): 112}}),
        ("tableEx", (768, 152, 238, 400), {"Values": [(NS_, "node_name", "c"), (NS_, "Node Badge", M_)]}, "4 Configured client projects (hypothetical)", "Nodes of layer 4 Configured client projects with their live state; click a node to filter the dependency tables",
         {"id": "L3", "ignore": ["L0", "L1", "L2"], "filters": [flt("lay3", NS_, "Layer", ["'4 Configured client projects'"])], "tfs": 9, "widths": {(NS_, "node_name"): 100, (NS_, "Node Badge"): 112}}),
        ("clusteredBarChart", (1018, 152, 238, 196), {"Category": [(NS_, "Layer", "c")], "Y": [(NS_, "Node Count", M_)]}, "Modelled nodes per layer (structure)",
         "Number of modelled nodes in each of the four layers", {"sort": (NS_, "Layer", "c"), "dir": "Ascending"}),
        ("donutChart", (1018, 360, 238, 192), {"Category": [(NS_, "state", "c")], "Y": [(NS_, "Node Count", M_)]}, "Nodes by state",
         "Share of nodes by operational state", {"points": colour_points(NS_, "state", STATUS_COL)}),
        ("tableEx", (24, 564, 600, 144), {"Values": [(ED, "Node", "c"), (ED, "Logic", "c"), (ED, "Depends On", "c"), (ED, "Dependency State", M_)]},
         "Dependency paths from the configured stack (select a node above to filter)", "Each configured dependency edge with the live state of what the node depends on",
         {"widths": {(ED, "Node"): 190, (ED, "Logic"): 50, (ED, "Depends On"): 190, (ED, "Dependency State"): 170}}),
        ("tableEx", (636, 564, 620, 144), {"Values": [(NS_, "node_name", "c"), (NS_, "Node Badge", M_), (NS_, "classification", "c"), (NS_, "depth", "c"), (NS_, "root_causes", "c")]},
         "Affected paths and root causes (observed state)", "Selected nodes with state, confirmed or inferred classification, depth and root causes",
         {"widths": {(NS_, "node_name"): 160, (NS_, "Node Badge"): 160, (NS_, "classification"): 100, (NS_, "depth"): 70, (NS_, "root_causes"): 220}})]),
    ("cyber_risk", "Cyber Risk", kpis([
        (FK, "KEV Rows", "Potential KEV matches", "KEV CVEs matching configured vendor/product names; versions not verified"),
        (FK, "KEV Past CISA Due", "Past CISA due (US federal)", "KEV matches past the CISA due date (federal deadline)"),
        (FK, "KEV Due 14d", "Due within 14 days", "KEV matches due within 14 days"),
        (FK, "KEV Known Ransomware", "Known ransomware use", "KEV matches with known ransomware use"),
        (FK, "KEV CVSS Unknown", "CVSS unknown (not plotted)", "KEV matches whose CVSS is unknown; never plotted as zero")]) + [
        ("donutChart", (24, 160, 300, 262), {"Category": [(FK, "CVSS Band", "c")], "Y": [(FK, "KEV Rows", M_)]}, "CVSS severity distribution (0-10 score bands)",
         "KEV matches by CVSS severity band", {"points": colour_points(FK, "CVSS Band", SEV_COL)}),
        ("pivotTable", (336, 160, 480, 262), {"Rows": [(FK, "CVSS Band", "c")], "Columns": [(FK, "EPSS Band", "c")], "Values": [(FK, "KEV Rows", M_)]}, "Risk matrix: CVSS severity band x EPSS percentile band (count of potential matches)",
         "Counts of potential KEV matches by CVSS severity band and EPSS percentile band; EPSS percentile is a relative exploit-prediction rank, not a probability",
         {"objects": {"columnHeaders": [{"properties": {"fontSize": lit("12D"), "fontColor": white(), "backColor": white(SEC)}}],
                      "rowHeaders": [{"properties": {"fontSize": lit("12D"), "fontColor": white(), "backColor": white(CARD_BG)}}],
                      "values": [{"properties": {"fontSize": lit("14D"), "fontColor": white(), "backColorPrimary": white(CARD_BG), "backColorSecondary": white(CARD_BG)}}],
                      "grid": [{"properties": {"outlineColor": white(EDGE), "gridVertical": lit("true"), "gridHorizontal": lit("true"), "rowPadding": lit("4D")}}]}}),
        ("clusteredBarChart", (828, 160, 428, 262), {"Category": [(FK, "service_name", "c")], "Y": [(FK, "KEV Rows", M_)]}, "Potential matches by business service",
         "KEV matches per business service", {}),
        ("donutChart", (24, 434, 300, 274), {"Category": [(FK, "ransomware_use", "c")], "Y": [(FK, "KEV Rows", M_)]}, "Known ransomware campaign use (CISA field)",
         "KEV matches by known ransomware use", {"points": colour_points(FK, "ransomware_use", {"Known": "#EF4444", "Unknown": "#8A8F98"})}),
        ("tableEx", (336, 434, 920, 274), {"Values": [(FK, "cve_id", "c"), (FK, "service_id", "c"), (FK, "vendor_project", "c"), (FK, "product", "c"), (FK, "cvss_score", "c"), (FK, "epss_percentile", "c"),
                                                    (FK, "due_date", "c"), (FK, "days_left", "c"), (FK, "clock_status", "c"), (FK, "impact_score", "c")]},
         "Potential KEV matches by name - versions and patch status NOT verified; due date is the US federal deadline", "Matched KEV CVEs with CVSS, EPSS, due date, days left and impact score",
         {"sort": (FK, "impact_score", "c"), "widths": {(FK, "cve_id"): 135, (FK, "service_id"): 75, (FK, "vendor_project"): 85, (FK, "product"): 115, (FK, "cvss_score"): 90, (FK, "epss_percentile"): 100, (FK, "due_date"): 100, (FK, "days_left"): 70, (FK, "clock_status"): 90}})]),
    ("counterfactual", "Counterfactual Decision Engine", [
        ("slicer", (24, 68, 190, 92), {"Values": [("Hourly Exposure", "Hourly Exposure", "c")]}, "Hourly exposure (INR)", "What-if parameter: hourly exposure in INR", {"dropdown": True, "single": True, "keep_blank": True, "default": "250000L"}),
        ("card", (222, 68, 102, 92), {"Values": [(CO, "Exposure Setting", M_)]}, "Current value", "Current hourly exposure setting", {"fs": 13}),
        ("slicer", (24, 172, 190, 92), {"Values": [("Affected Fraction", "Affected Fraction", "c")]}, "Affected fraction", "What-if parameter: affected fraction", {"dropdown": True, "single": True, "keep_blank": True, "default": "0.8D"}),
        ("card", (222, 172, 102, 92), {"Values": [(CO, "Fraction Setting", M_)]}, "Current value", "Current affected fraction setting", {"fs": 13}),
        ("slicer", (24, 276, 190, 92), {"Values": [("Outage Hours", "Outage Hours", "c")]}, "Outage hours", "What-if parameter: expected remaining outage hours", {"dropdown": True, "single": True, "keep_blank": True, "default": "3D"}),
        ("card", (222, 276, 102, 92), {"Values": [(CO, "Outage Setting", M_)]}, "Current value", "Current expected outage hours setting", {"fs": 13}),
        ("slicer", (24, 380, 300, 92), {"Values": [("pbi_dim_node", "node_name", "c")]}, "Service (all six configured services)", "Select one business service; services without a configured mitigation model are shown as such",
         {"dropdown": True, "single": True, "keep_blank": True, "default": "'Payments'", "filters": [flt("svc_only2", "pbi_dim_node", "node_type", ["'service'"])]}),
        ("text", (24, 484, 300, 224), None, "Model coverage: all six configured business services are selectable. Mitigation options exist only where config/assumptions.yaml defines them (Payments, Auth, CI/CD). Services without a model show 'Not configured'; no options, approvals or costs are invented. Every figure is a scenario estimate and is never executed automatically.", "Scope note for the decision engine", {"size": 9, "color": GREY, "bold": False}),
        ("card", (336, 68, 200, 92), {"Values": [(CO, "Wait Cost Card", M_)]}, "Cost of waiting", "Estimated cost of waiting in INR", {}),
        ("card", (548, 68, 200, 92), {"Values": [(CO, "Best Cost Card", M_)]}, "Best mitigation cost", "Estimated total cost of the cheapest feasible, safe option", {"fs": 16}),
        ("card", (760, 68, 200, 92), {"Values": [(CO, "Saving Card", M_)]}, "Estimated saving vs waiting", "Saving of the best option compared with waiting; negative means waiting is cheaper", {"fs": 20}),
        ("card", (972, 68, 284, 92), {"Values": [(CO, "Break-even Card", M_)]}, "Break-even outage", "Outage length beyond which the best option is cheaper than waiting", {"fs": 20}),
        ("clusteredColumnChart", (336, 172, 560, 232), {"Category": [(CO, "name", "c")], "Y": [(CO, "Wait Cost Chart", M_), (CO, "Option Cost INR", M_)]}, "Wait vs option - total cost (INR, scenario estimate)",
         "Side by side cost of waiting and of each option", {"legend": True, "objects": {"labels": [{"properties": {"show": lit("true"), "color": white(), "fontSize": lit("9D"), "labelDisplayUnits": lit("1D")}}], "valueAxis": [{"properties": {"labelDisplayUnits": lit("1D"), "labelColor": white(GREY), "gridlineColor": white("#2A2D33"), "showAxisTitle": lit("false")}}]}}),
        ("clusteredBarChart", (908, 172, 348, 232), {"Category": [(CO, "name", "c")], "Y": [(CO, "Saving vs Wait INR", M_)]}, "Saving vs waiting (INR)",
         "Saving of each option compared with waiting", {"objects": {"labels": [{"properties": {"show": lit("true"), "color": white(), "fontSize": lit("9D"), "labelDisplayUnits": lit("1D")}}], "valueAxis": [{"properties": {"labelDisplayUnits": lit("1D"), "labelColor": white(GREY), "gridlineColor": white("#2A2D33"), "showAxisTitle": lit("false")}}]}}),
        ("card", (336, 412, 920, 50), {"Values": [(CO, "Decision Label 2", M_)]}, "Recommended decision (never executed)", "Whether a fallback beats waiting", {"fs": 14}),
        ("tableEx", (336, 470, 920, 122), {"Values": [(CO, "Decision Reason", M_)]}, "Reasoning and assumptions", "Transparent reasoning behind the recommendation", {"widths": {(CO, "Decision Reason"): 880}}),
        ("tableEx", (336, 604, 920, 104), {"Values": [(CO, "name", "c"), (CO, "Option Rank", M_), (CO, "Option Cost INR", M_), (CO, "Saving vs Wait INR", M_), (CO, "Break-even Hours", M_), (CO, "approval_role", "c")]},
         "Options ranked by estimated cost", "Fallback and partial-continuity options with rank, cost, saving vs wait, break-even and approver", {"widths": {(CO, "name"): 340, (CO, "Option Rank"): 55, (CO, "Option Cost INR"): 135, (CO, "Saving vs Wait INR"): 160, (CO, "Break-even Hours"): 110, (CO, "approval_role"): 120}})]),
    ("sla_recovery", "SLA Recovery Intelligence", kpis([
        (SL, "Credit Card", "Estimated credit (evaluated rows only)", "Sum of estimated SLA credits for rows with published terms and downtime data; unknown rows are not counted as zero", {"fs": 13}),
        (SL, "SLA Rows", "SLA rows", "Number of SLA rows"),
        (SL, "SLA OK Rows", "With published terms and data", "SLA rows evaluated"),
        (SL, "SLA Rows Unknown", "UNKNOWN (not counted as zero)", "SLA rows that are UNKNOWN: no published terms or no downtime data"),
        (SL, "Coverage Card", "Data coverage", "Share of SLA rows with published terms and downtime data; the rest stay UNKNOWN", {"fs": 13})]) + [
        ("donutChart", (24, 160, 300, 262), {"Category": [(SL, "status", "c")], "Y": [(SL, "SLA Rows", M_)]}, "SLA coverage (OK vs UNKNOWN)", "SLA rows by status",
         {"points": colour_points(SL, "status", {"OK": "#22C55E", "UNKNOWN": "#8A8A8A"})}),
        ("clusteredBarChart", (336, 160, 440, 262), {"Category": [(DV, "vendor_name", "c")], "Y": [(SL, "SLA OK Rows", M_), (SL, "SLA Rows Unknown", M_)]}, "Vendor SLA comparison (known vs unknown)",
         "Per vendor count of evaluated and unknown SLA rows", {"legend": True, "filters": [flt("vend_nn", DV, "vendor_name", ["null"], negate=True)]}),
        ("clusteredColumnChart", (788, 160, 468, 262), {"Category": [(SL, "claim_deadline", "c")], "Y": [(SL, "SLA Rows", M_)]}, "Potential claim deadlines (known deadlines only; not confirmed claims)",
         "Number of SLA rows by claim deadline date; rows without a deadline are excluded and counted in a card", {"filters": [flt("dl_nn", SL, "claim_deadline", ["null"], negate=True)]}),
        ("clusteredBarChart", (24, 434, 300, 274), {"Category": [(SL, "Eligibility Short", "c")], "Y": [(SL, "SLA Rows", M_)]}, "Eligibility (unknown stays unknown)", "SLA rows by eligibility",
         {"points": colour_points(SL, "Eligibility Short", {"Unknown": "#8A8F98", "Potentially eligible": "#F59E0B", "Not eligible": "#B8BDC7"})}),
        ("tableEx", (336, 434, 920, 274), {"Values": [(SL, "service", "c"), (SL, "month", "c"), (SL, "status", "c"), (SL, "uptime_pct", "c"), (SL, "credit_pct", "c"), (SL, "credit_inr", "c"),
                                                    (SL, "eligibility", "c"), (SL, "claim_deadline", "c")]},
         "SLA review (estimated credit only; the vendor's own measurement decides)", "SLA rows with uptime, tier, credit, eligibility and claim deadline",
         {"widths": {(SL, "service"): 230, (SL, "month"): 70, (SL, "status"): 90, (SL, "uptime_pct"): 80, (SL, "credit_pct"): 70, (SL, "credit_inr"): 140, (SL, "eligibility"): 170, (SL, "claim_deadline"): 110}})]),
    ("data_reliability", "Data Reliability Center", kpis([
        (K, "Sources Healthy Label", "Sources healthy", "Healthy sources out of total configured sources"),
        (K, "Sources Not OK", "Sources not OK", "Configured sources that are stale, degraded or failed"),
        (IR, "Runs 24h", "Ingestion runs (24 h)", "Ingestion runs in the last 24 hours"),
        (IR, "Runs Not OK 24h", "Runs not fully OK (24 h)", "Ingestion runs not ok in the last 24 hours"),
        (VF, "Quarantined Timings", "Quarantined timings", "Incidents whose source timestamps cannot give a duration")]) + [
        ("tableEx", (24, 160, 640, 276), {"Values": [(SH, "name", "c"), (SH, "kind", "c"), (SH, "Source Badge", M_), (SH, "last_success_at", "c"), (SH, "Minutes Since Success", M_), (SH, "last_rows", "c")]},
         "Source health matrix", "Per-source health, last success, minutes since success and rows", {"widths": {(SH, "name"): 200, (SH, "kind"): 80, (SH, "Source Badge"): 80, (SH, "last_success_at"): 130, (SH, "Minutes Since Success"): 65, (SH, "last_rows"): 55}}),
        ("clusteredBarChart", (676, 160, 580, 276), {"Category": [(SH, "name", "c")], "Y": [(SH, "Minutes Since Success", M_)]}, "Source freshness (minutes since last success)",
         "Minutes since the last successful fetch for each source", {"sort": (SH, "Minutes Since Success", "m")}),
        ("clusteredColumnChart", (24, 448, 400, 260), {"Category": [(IR, "run_date_key", "c")], "Y": [(IR, "Runs OK", M_), (IR, "Runs Failed", M_)]}, "Ingestion runs per day (ok vs not ok)",
         "Successful and unsuccessful ingestion runs per day", {"legend": True}),
        ("clusteredColumnChart", (436, 448, 400, 260), {"Category": [(IR, "started_at", "c")], "Y": [(IR, "Avg Run Seconds", M_)]}, "Ingestion duration per run (s); gaps = no run recorded", "Duration of each ingestion run; bars are not connected so overnight gaps stay visible", {}),
        ("card", (848, 448, 408, 62), {"Values": [(SH, "Error Status", M_)]}, "Current source errors", "Empty state or count of sources currently reporting an error", {"fs": 13}),
        ("tableEx", (848, 522, 408, 186), {"Values": [(IR, "started_at", "c"), (IR, "status", "c"), (IR, "sources_failed", "c"), (IR, "duration_s", "c")]},
         "Historical ingestion runs that were not fully OK (kept separate from current errors)", "Past ingestion runs whose status was not ok",
         {"filters": [flt("run_notok", IR, "status", ["'ok'"], negate=True)], "sort": (IR, "started_at", "c"),
          "widths": {(IR, "started_at"): 140, (IR, "status"): 70, (IR, "sources_failed"): 90, (IR, "duration_s"): 90}})]),
]


def header_specs(pkey, title):
    out = [("text", (MX, 2, 360, 58), None, "SENTINEL  |  " + dict(NAV)[pkey], "Page heading and product subtitle", {"size": 15, "color": TXT, "bold": True, "sub": "Enterprise Disruption Intelligence"})]
    tw = 159
    for i, (ttl, meas, fs) in enumerate(STRIP):
        out.append(("card", (MX + i * (tw + 8), 62, tw, 52), {"Values": [(K, meas, M_)]}, ttl, f"Live data status: {ttl}",
                    {"tile": True, "fs": fs, "id": f"strip{i}"}))
    for i, (k, lab) in enumerate(NAV):
        out.append(("nav", (482 + i * 124, 10, 118, 34), None, lab, f"Go to the {lab} page", {"target": k, "active": k == pkey}))
    return out


STRIP = [("Status", "Tile Status", 13), ("Last ingestion (IST)", "Tile Last Ingest", 12), ("Data freshness", "Tile Data Age", 13), ("Engine computed (IST)", "Tile Engine", 12),
         ("Dashboard queried", "Tile Queried", 13), ("Sources healthy", "Tile Sources", 13), ("Ingest / refresh every", "Tile Intervals", 12), ("Next ingestion", "Tile Next Ingest", 12)]


def build_report(root):
    r = root / "SENTINEL.Report"; d = r / "definition"; (d / "pages").mkdir(parents=True)
    (r / "definition.pbir").write_text(json.dumps({"version": "4.0", "datasetReference": {"byPath": {"path": "../SENTINEL.SemanticModel"}}}, indent=2), encoding="utf-8")
    (d / "version.json").write_text(json.dumps({"$schema": f"{SCH}/versionMetadata/1.0.0/schema.json", "version": "2.0.0"}, indent=2), encoding="utf-8")
    res = r / "StaticResources" / "RegisteredResources"; res.mkdir(parents=True)
    (res / "SentinelTheme.json").write_text(json.dumps({
        "name": "SENTINEL monochrome", "dataColors": ["#FFFFFF", "#B3B3B3", "#8A8A8A", "#666666", "#4D4D4D", "#D9D9D9", "#F59E0B", "#22C55E"],
        "background": "#08090B", "foreground": "#F5F5F5", "tableAccent": "#FFFFFF", "good": "#10B981", "neutral": "#F59E0B", "bad": "#EF4444",
        "textClasses": {"title": {"color": "#FFFFFF", "fontFace": "Segoe UI Semibold"}, "label": {"color": "#B3B3B3"}}}, indent=2), encoding="utf-8")
    (d / "report.json").write_text(json.dumps({"$schema": f"{SCH}/report/1.0.0/schema.json",
        "themeCollection": {"customTheme": {"name": "SentinelTheme.json", "reportVersionAtImport": "5.55", "type": "RegisteredResources"}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": "SentinelTheme.json", "path": "SentinelTheme.json", "type": "CustomTheme"}]}],
        "layoutOptimization": "None",
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True}}, indent=2), encoding="utf-8")
    order = []
    for pkey, title, visuals in PAGES:
        pd_ = d / "pages" / pkey; (pd_ / "visuals").mkdir(parents=True); order.append(pkey)
        (pd_ / "page.json").write_text(json.dumps({"$schema": f"{SCH}/page/1.0.0/schema.json", "name": pkey, "displayName": title,
            "displayOption": "FitToPage", "height": CH, "width": CW,
            "objects": {"background": [{"properties": {"color": {"solid": {"color": lit(f"'{CANVAS}'")}}, "transparency": lit("0D")}}],
                        "outspace": [{"properties": {"color": {"solid": {"color": lit(f"'{CANVAS}'")}}}}],
                        # automatic page refresh every minute (DirectQuery); format captured from Desktop save
                        "pageRefresh": [{"properties": {"show": lit("true"), "duration": lit("'PT1M'")}}]}}, indent=2), encoding="utf-8")
        # tab order: Desktop focuses the HIGHEST tabOrder first -> reading order gets descending values
        SX = (CW - 2 * DX) / 1232.0
        shift = lambda sp, dy: (sp[0], (round(DX + (sp[1][0] - 24) * SX), sp[1][1] + dy, round(sp[1][2] * SX), sp[1][3]), *sp[2:])
        hdr = [(*sp[:5], sp[5] if len(sp) > 5 else {}) for sp in header_specs(pkey, title)]
        body = [shift((*sp[:5], sp[5] if len(sp) > 5 else {}), DY) for sp in visuals]
        specs = hdr + body
        ordered = sorted(specs, key=lambda v: (v[1][1] // 40, v[1][0], v[1][1]))
        names, ids = {}, {}
        for i, s in enumerate(ordered):
            names[i] = f"{pkey}_{i:02d}"
            if s[5].get("id"):
                ids[s[5]["id"]] = names[i]
        inter = []
        for i, (vt, pos, fields, ttl, alt, opts) in enumerate(ordered):
            name = names[i]; tab = (len(ordered) - i) * 100
            (pd_ / "visuals" / name).mkdir()
            if vt == "text":
                vj = textbox(name, pos, ttl, opts["size"], opts["color"], opts["bold"], tab, opts.get("align"), opts.get("sub"))
            elif vt == "nav":
                vj = navbutton(name, pos, ttl, opts["target"], opts["active"], tab)
            else:
                vj = visual(name, vt, pos, fields, ttl, alt, tab, opts)
            for sid in opts.get("ignore", []):
                inter.append({"source": ids[sid], "target": name, "type": "NoFilter"})
            (pd_ / "visuals" / name / "visual.json").write_text(json.dumps(vj, indent=2), encoding="utf-8")
        if inter:
            pj = pd_ / "page.json"; pg = json.loads(pj.read_text(encoding="utf-8")); pg["visualInteractions"] = inter
            pj.write_text(json.dumps(pg, indent=2), encoding="utf-8")
    (d / "pages" / "pages.json").write_text(json.dumps({"$schema": f"{SCH}/pagesMetadata/1.0.0/schema.json", "pageOrder": order,
                                                       "activePageName": order[0]}, indent=2), encoding="utf-8")


def build():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    (OUT / "SENTINEL.pbip").write_text(json.dumps({"version": "1.0", "artifacts": [{"report": {"path": "SENTINEL.Report"}}],
                                                   "settings": {"enableAutoRecovery": True}}, indent=2), encoding="utf-8")
    (OUT / ".gitignore").write_text("**/.pbi/localSettings.json\n**/.pbi/cache.abf\n", encoding="utf-8")
    build_model(OUT); build_report(OUT)
    return OUT


if __name__ == "__main__":
    print("built", build())
